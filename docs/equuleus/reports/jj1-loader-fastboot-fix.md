# JJ-1：loader.c 里 fastboot「枚举成功但一个字节都不响应」的定位与修复

日期：2026-12-01　范围：纯主机改代码 + 重编 loader.efi + 重打包 boot 镜像。**未刷设备。**
改动文件：`work/hackios/xnuloader/loader.c`（备份 `loader.c.bak-jj`）

---

## 1. 症状（已确诊，本轮不再验证）

```
xnuloader 稳定枚举：fastboot devices 一直可见，lsusb 18d1:d00d
但 fastboot getvar version / getvar product 全部 120.00s 满额超时（EXIT=124）
→ 设备在、USB 在、gadget 在，fastboot 协议一个字节都不响应
```

## 2. 问题定位（带行号）

三处关键代码，全部在 `xnuloader/loader.c`：

| 位置 | 作用 |
|---|---|
| `usb_command_loop()` **L4001–L4036** | fastboot 命令接收循环（`getvar` / `stage` / `oem *` 全从这里进 `fb_command()`） |
| `usb_wait(endpoint)` **L3652–L3684** | 唯一的事件泵：循环调 `USB->handle_event()` 直到 OUT/IN 传输完成 |
| `usb_poll_command()` **L3960** / 调用点 **L2436** | 内核运行期间的旁路轮询（只在 `run_kernel` 的观察循环里跑，本症状下未进入） |

### 回答任务里的四个问题

**1) fastboot 命令的接收循环在哪？**
`usb_command_loop()`（L4001）。它调 `usb_rx()` → `USB->send(EP_OUT)` + `usb_wait(EP_OUT)`，
拿到命令字符串后交给 `fb_command()`（L3825）。`getvar` 在 `fb_command()` 里由 `fb_reply()` →
`usb_tx()` → `usb_wait(EP_IN)` 回应。

**2) 事件轮询怎么被驱动的？**
**没有任何定时器。** 整个 loader 里 `create_event` 只出现在两处：`usb_start()` 的
`create_event_ex`（L3588，一次性信号，用来唤醒平台 USB 初始化）和 `block_io2_probe()` 的
probe 用事件（L2094–L2142）。没有 `set_timer`，没有 periodic timer，没有 FbPoll 之类的定时回调。
轮询完全靠 `usb_wait()` 的**裸自旋**：`for(;;) USB->handle_event(...)`。

**3) 哪里用了 `gBS->Stall` 忙等？**
全文只有一处：**L3946 `BS->stall(200000)`**，在 `reboot` 分支里回完 `OKAY` 之后、`reset_system`
之前——与本症状无关（那时命令已经应答完了）。所以本机**不是** Xiaomi Pad 8 Pro 那种
「`gBS->Stall` 忙等饿死 5ms FbPoll 定时器」的逐字同构，而是**同一类根因的另一种表现形式**（见下）。

**4) 症状对应：等待时 fastboot endpoint 有没有被 poll？**
`usb_wait()` 确实在 poll `USB->handle_event`，所以「完全没 poll」不成立。
真正断掉的是**固件侧的完成回调从未被执行**，以及**接收循环被一个一次性事件挡住**——见 §3。

## 3. 根因分析（两个，都在同一条链上）

### 根因 A：`usb_wait()` 纯自旋，从不派发固件事件 → 传输永远不完成

`USB->handle_event()` 只是**取**控制器已经产生的事件，它自己不推进状态机。推进状态机的是
`UsbDeviceDxe` / `UsbfnDwc3Dxe` 里注册的 UEFI 事件回调。反汇编
`work/edk2/Platform/EFI_Binaries/Drivers/sdm845/UsbDeviceDxe/UsbDeviceDxe.efi`（45056 B，PDB 路径
`d:\aku\...\QcomPkg\Drivers\UsbDeviceDxe\`）可见它确实用了整套事件机制：

```
0x23e0  ldr x10, [gBS, #0x50]   CreateEvent
0x22bc  ldr x8,  [gBS, #0x78]   CheckEvent
0x2898  ldr x10, [gBS, #0x68]   SignalEvent
0x15f8  ldr x4,  [gBS, #0xf8]   Stall
0x55ec  ldr ..,  [gBS, #0x18]   RaiseTpl
```
`UsbfnDwc3Dxe` 同样注册 `UsbfnEventHandler` / `UsbfnDwcEventHandler` / `UsbfnDwcCorePoll`
（见 `.../Ffs/94f8a6a7-.../94f8a6a7-...SEC2.pe32` 的字符串）。

DXE 语义（`work/edk2/Common/edk2/MdeModulePkg/Core/Dxe/Event/Tpl.c` `CoreRestoreTpl()`）：
notify 函数**只在 TPL 被降下来时**由 `CoreRestoreTpl()` 派发。原来的 `usb_wait()` 是一个
在 TPL_APPLICATION 上死转、只调 `handle_event` 的循环，从不 raise/restore TPL，因此
`TPL_CALLBACK` / `TPL_NOTIFY` 级别的控制器回调**永远排不上队**。结果：
`USB->send()` 提交的 OUT/IN 传输永远不会有 `UsbDeviceEventTransferNotification` 回来 →
`usb_wait()` 永不返回 → `getvar` 永远没有应答字节。**这正是「枚举成功（枚举由
`start_ex` 内部完成，不依赖这个循环）但协议层不响应」的直接原因。**

这与 Xiaomi Pad 8 Pro 的 `gBS->Stall` 案例同源：**等待循环不让固件的事件机制运转，
poll 定时器/回调被饿死**。区别只是本机没有那个 5 ms timer，饿死的是 DXE 的事件派发本身。

### 根因 B：`usb_command_loop()` 被一次性的 connect 事件挡住

L4005（原 L3945–L3948）：

```c
if (!usb_connected) {
        usb_wait(0xff); /* returns on the next cable state change */
        continue;
}
```

`usb_connected` 初值是 0，只有 `usb_wait()` / `usb_poll_command()` 看到
`UsbDeviceEventDeviceStateChange` 才会置 1。但**枚举在 `usb_start()` 里就完成了**
（`USB->start_ex()`，L3605），主机侧的 `lsusb` 此刻已经能看到 18d1:d00d。连接事件是一次性的
边沿事件：它要么在 `usb_start()` 期间就已经被产生并消费掉，要么根本不再重发。
于是这个循环会**永远等一个不会再来的事件**，`usb_rx()` 一次都不会被调用 —— 主机发什么
都没人接。即使根因 A 修好了，只要这个门没打开，仍然「枚举成功但不响应」。

## 4. 修复方案（最小改动，可回滚）

备份：`work/hackios/xnuloader/loader.c.bak-jj`
diff：`work/8ud-baseline/jj-loader-fastboot-fix.diff`（118 行，`diff -u` 于 .bak-jj vs loader.c）

三处改动，全部只碰 USB 命令通道，不碰任何平台常量：

### (a) 新增 `usb_dispatch_events()`（L3630–L3642）— 修根因 A

```c
static void usb_dispatch_events(void)
{
        efi_status (EFIAPI *raise_tpl)(uint64_t) = (efi_status (EFIAPI *)(uint64_t))BS->raise_tpl;
        void (EFIAPI *restore_tpl)(uint64_t) = (void (EFIAPI *)(uint64_t))BS->restore_tpl;
        uint64_t old;
        if (raise_tpl == NULL || restore_tpl == NULL) return;
        old = raise_tpl(8 /* TPL_CALLBACK */);
        restore_tpl(old);       /* CoreRestoreTpl 派发所有挂起的 CALLBACK/NOTIFY 事件 */
}
```

`raise_tpl` 升到 TPL_CALLBACK，`restore_tpl` 降回 —— `CoreRestoreTpl()` 的
`while (gEventPending != 0)` 循环会把所有挂起的 notify 跑一遍。这是 UEFI 里唯一
「立刻派发挂起事件」的公共手段（`WaitForEvent` 会阻塞，`CheckEvent` 只查单个事件）。

### (b) `usb_wait()` 每 16 圈派发一次（L3665–L3668）— 修根因 A

```c
if ((++spins & 15) == 0) {
        usb_dispatch_events();
}
USB->handle_event(&msg, &size, &data);
```
每 16 圈比每圈都 raise/restore 便宜得多，又远快于一次 USB 传输（µs 级 vs ms 级）。

### (c) 新增 `usb_pump(ticks)` + 改写 `usb_command_loop()` 的连接等待（L3694–L3721, L4005–L4022）— 修根因 B

```c
usb_pump(freq / 5);     /* 只等 200 ms，不再无限等一次性事件 */
if (!usb_connected && !EFI_ERROR(USB->send(USB_EP_OUT, 511, usb_rx_buf))) {
        usb_connected = 1;   /* 控制器肯收下 submit = 连接确实在（主机已枚举到） */
        usb_rx_queued = 1;
}
```
`usb_pump()` 是 `usb_wait()` 的「有界版」：同样的派发 + `handle_event`，但带 CNTVCT 超时。
超时后**主动试一次 `USB->send(EP_OUT)`**：成功就说明控制器已连接（这也正是 `usb_poll_command()`
L3960 一直以来的判断方式），于是进入正常接收路径；失败则继续保持 `usb_connected = 0` 并重试。
这样即使 connect 事件丢了，命令通道也能自愈，而且不会退化成忙等。

## 5. 为什么这样改能解决「枚举成功但不响应」

1. **枚举**由 `USB->start_ex()` 在 `usb_start()` 内部完成，走的是控制端点 + 固件自己的中断处理，
   不依赖 `usb_wait()` —— 所以枚举一直是好的，这解释了「lsusb 能看到」。
2. **bulk 传输的完成**（`getvar` 的 OUT 收命令、IN 发 `OKAY...`）必须由 `UsbDeviceDxe` /
   `UsbfnDwc3Dxe` 注册的 UEFI 回调推进。原代码在 TPL_APPLICATION 死转、从不降 TPL，
   `CoreRestoreTpl()` 永不运行，回调永不执行 → 传输永不完成 → **0 字节应答**。
   改动 (a)+(b) 让这些回调按周期跑起来，`handle_event` 才能真正看到
   `UsbDeviceEventTransferNotification`。
3. 改动 (c) 打开了 `usb_command_loop()` 的门：不再赌一个一次性边沿事件。

两者都修掉，「枚举成功」和「协议响应」才接得上。

## 6. 重编结果

```
$ REFERENCE_REPO=<WORKSPACE> BUILD_UEFI=0 bash build-equuleus-loader-uefi.sh
EXIT=0
-rwxr-xr-x 1 <USER> <USER> 73216 12月  1 22:39 loader.efi
loader.efi: 73216 bytes, PE32+ executable for EFI (application), ARM64, 4 sections
cd982fb99d113624739146376ee9e1a31bf8f1e59010e0ecfbef5cc75ffd26c3  loader.efi
```

| | 修改前 | 修改后 | Δ |
|---|---|---|---|
| 路径 | `work/hackios/xnuloader/loader.efi` | 同 | |
| 大小 | 72,704 B | **73,216 B** | **+512 B** |
| sha256 | `27a64a8e9de26db7…fe525c8e` | `cd982fb99d113624739146376ee9e1a31bf8f1e59010e0ecfbef5cc75ffd26c3` | |

预检全绿：`BLOCK_DARWIN_FIRST/LAST/TYPE/UNIQ`、`UFS_DARWIN_FIRST/BLOCKS` 六项常量 OK，
`PcdDeviceCodeName|"equuleus"` OK，fdf↔dsc 一致。

## 7. 重编 FD（GCC5，不是 CLANG38）

`work/packages/XnuLoaderPkg/Binary/loader.efi` 换成新 loader（sha `cd982fb9…`），
在 `edk2-sdm845-build:local` 容器里跑 `bash build.sh -d equuleus -t GCC5 --skip-rootfs-gen`：

```
BUILD_EXIT=0
Build done: <WORKSPACE>/work/edk2/boot-equuleus.img
```

```
work/edk2/workspace/Build/equuleus/RELEASE_GCC5/FV/SDM845_UEFI.fd
  7,340,032 B  sha256 dd8e5d56f10b9bce859cd354fe6c00168e74951c335181300b9beae9ef097692
  （修改前 331555d2d3f7e4361dd8d4a4ef07cce021251eaa1bc3f5f985019a2188e38d19）
```

新 loader 确实进了 FD（解开 LZMA 后的 inner FVMAIN 里，PE32 段 sha256 == `cd982fb9…`，
偏移 31464356）；旧 72,704 B loader 已不在镜像里。

**BaseTools 已恢复上游干净状态**（`git status --short` 空）：build 脚本会临时应用两个补丁，
跑完已 `git checkout -- BaseTools/Scripts/GccBase.lds BaseTools/Source/C/GenFw/Elf64Convert.c` 回滚。

## 8. 新镜像

`work/runs/jj1-loader-fix/boot-equuleus-jj1.img`
（构建脚本 `build.sh` = `runs/dd1-gcc5/build.sh` 的路径替换版，校验 `verify_jj1.py`）

| | 值 |
|---|---|
| 大小 | 6,676,480 B |
| sha256 | `bd45c013788712d73a6c7c2b58207a2df82012af1495fb5273eec43bcb7b6c37` |
| payload | BootShim 192 B + **GCC5 FD 7,340,032 B** + XNUP 72 B = 7,340,296 B |
| header | 与官方 `boot-equuleus.img` **逐字段一致**（除 content-derived 的 `kernel_size` / `id`） |
| header 越界差异字节 | `[]`（0 处） |
| DTB | 1 份，494,189 B，sha256 `54dac87914edea4d29377da9e3295425028f5b9bbdbfe24f58f8bf18f70fc47f` ✅ |
| loader.efi in image | sha256 `cd982fb99d113624739146376ee9e1a31bf8f1e59010e0ecfbef5cc75ffd26c3` ✅（新版） |
| FD `_FVH` 计数 | 1 ✅ |
| `verify_jj1.py` | **RESULT: PASS**（20 项断言全过） |

## 9. 未做 / 风险

- **未刷设备**（按任务要求）。`can_flash = true`，但修复是否真的让 `getvar` 应答，只能上机验证：
  期望 `fastboot getvar version` 从 120 s 超时变成 `OKAY [0.0xx s]`。
- 若上机仍超时，下一个怀疑点是 `usb_wait()` 里 `endpoint_index == endpoint` 的匹配
  （`EFIUsbDevice.h` 写明 `EndpointIndex` 是**端点描述符里的序号**，不是地址 `0x01/0x81`；
  这份 loader 一直用 0x01/0x81）。本轮**没有**改它，因为它是既有行为、改动面更大，
  且根因 A/B 已足以解释「0 字节应答」。
- `BS->stall(200000)`（L3946）保留原样：在 `reboot` 应答之后，不影响任何命令。
