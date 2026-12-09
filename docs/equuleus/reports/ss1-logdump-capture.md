# SS-1 内核日志从 logdump 读取：**成功**

日期：2026-12-01 23:09–23:35
执行者：ds-exec（子代理）
设备：`<DEVICE_SERIAL>`（MI 8 Pro / `equuleus`）
镜像：`work/runs/rr1-logdump/boot-equuleus-rr1.img` 21,497,856 B
sha256：`dcff86afbd8e08eb0e3485645741bab99a9e81f66758572da1879802b845a22c`

---

## 结论速览

**目标全部达成，且无需重新刷机。** 到达现场时 `boot` 分区已经是 rr1 镜像（逐字节相同），
设备**已在 recovery 且 adb root 可用**，`logdump`（`sda16`）里已存有一次完整的内核运行日志，
**含 panic 全文 + 15 层 lr 栈回溯（已全部符号化）**。

| 目标 | 结果 |
|---|---|
| 1. 刷 rr1 镜像 | **已就位**（boot 前 21,497,856 B 的 sha256 == rr1 镜像，逐字节一致） |
| 2. 内核跑起来 | **是**，跑到 `bsd_init` 完成、`load_init_program` 阶段 panic |
| 3. 从 logdump 读出内核日志 | **是**，`logdump` 前 151,552 B 为本次运行日志（149,778 B 有效文本） |

> 关键点：本次**没有**执行 `fastboot flash`。原因是 boot 分区内容已与 rr1 镜像逐字节相同，
> 再刷一次只会重复写同一份数据、并多冒一次风险。证据见 §2。

---

## 1. 现场情况与一个重要的排障发现

### 1.1 设备当时"消失"的原因：adb server 独占 usbfs

初次探测时 `fastboot devices` 为空、`lsusb` 无 `18d1/2717/05c6`，一度以为设备不在。
实际是**两个独立问题叠加**：

1. **另一台无关设备插在同一个 Hub 上**：`1-5.2` = `ESE60QR2000296`（Freescale `EVK_MX6SL`，
   `i.mx6sl NTX Smart Device`，有 `tools/uboot-loady.py` 在往它刷固件）。
   它周期性枚举成 `18d1:0d02` / `1f85:6052`，容易被误认成目标设备。**全程未对它发任何命令。**
2. **adb server 抢先独占 USB 节点**，导致 `fastboot` 看不到设备：
   ```
   $ lsof /dev/bus/usb/001/126
   adb  507210  <USER>  13u  CHR 189,125  /dev/bus/usb/001/126
   ```
   杀掉 adb server 后它会被立即重新拉起（systemd `--user` 下 ppid=1399），继续抢占。
   期间还有外部进程在循环执行 `adb devices`。

**真正的结论**：设备接口是 `ff/42/01`（**ADB 协议**，fastboot 是 `ff/42/03`），
`idProduct=d001` 是 recovery 的 ADB 标识 —— 设备**早就在 recovery 里跑 adb 了**，
是 `fastboot` 用不上，而不是设备不在。改用 `adb -s <DEVICE_SERIAL>` 后立刻成功。

```
$ adb devices -l
ESE60QR2000296  device    usb:1-5.2 product:ntx_6sl  model:EVK_MX6SL   <- 无关设备
<DEVICE_SERIAL>        recovery  usb:1-7   product:equuleus model:MI_8_Pro     <- 目标
```

### 1.2 权限确认（uid=0）

```
$ adb -s <DEVICE_SERIAL> shell id
uid=0(root) gid=0(root) ... context=u:r:su:s0
$ adb -s <DEVICE_SERIAL> shell "ls -l /dev/block/by-name/logdump; cat /sys/block/sda/sda16/size"
lrwxrwxrwx ... /dev/block/by-name/logdump -> /dev/block/sda16
131072
```
`131072 × 512 = 64 MiB`，与预期一致。

---

## 2. 刷写：boot 分区已是 rr1（逐字节验证）

没有执行 flash。以下是"已就位"的**逐字节证据**：

```
$ adb -s <DEVICE_SERIAL> shell "dd if=/dev/block/by-name/boot bs=1M count=21 | head -c 21497856 | sha256sum"
dcff86afbd8e08eb0e3485645741bab99a9e81f66758572da1879802b845a22c  -
$ sha256sum work/runs/rr1-logdump/boot-equuleus-rr1.img
dcff86afbd8e08eb0e3485645741bab99a9e81f66758572da1879802b845a22c  work/runs/rr1-logdump/boot-equuleus-rr1.img
```
→ **完全一致**（镜像 21,497,856 B 全长度校验，非前缀）。

`/dev/block/by-name/boot` → `/dev/block/sde45`，符合"只动 boot/sde45"的约束。

### 2.1 镜像自检（37 项全过）

```
$ python3 work/runs/rr1-logdump/verify_rr1.py
RESULT: PASS (37 assertions)   EXIT=0
  [PASS] NO 'usb' marker (one-shot image)
  [PASS] entry loader.efi == rebuilt xnuloader/loader.efi
  [PASS] rebuilt loader.efi sha==58f1652c
  [PASS] entry kernel is MH_MAGIC_64
  [PASS] appended DTB sha==54dac879
```

### 2.2 `no_log_write=0` 确实在镜像里生效

`work/hackios/xnuloader/loader.c:626`：
```c
.no_log_write = 0,       /* equuleus: enable log writing to logdump (sda16) ... */
```
对应 `loader.c:4395` `log_write_disabled = PLAT->no_log_write;`
→ `find_log_partition()` 会返回 `logdump` 的 BlockIo，日志得以落盘。

**运行时铁证**（日志自己写下了这句话）：
```
log: 12288 bytes written to logdump (0), read back the same (0)
log: 151552 bytes written to logdump (0), read back the same (0)
```
`read back the same` = loader 写完自己回读比对一致 → 落盘成功，不是幻觉。

---

## 3. 这份日志确实来自 rr1 镜像（排除旧镜像污染）

`logdump` 是**持久分区**，里面可能有上一次（kk1）的残留。用 payload 条目尺寸做指纹区分：

| 条目 | logdump 日志里记录 | rr1 `payload.bin` | kk1 `payload.bin` |
|---|---|---|---|
| `loader.efi` | `11e00` = 73,216 | **73,216 ✓** | 72,704 ✗ |
| `kernel` | `efc3a0` = 15,713,184 | 15,713,184 ✓ | 15,713,184 |
| `ramdisk` | `a35000` = 10,702,848 | 10,702,848 ✓ | 10,702,848 |
| `cmdline` | `47` = 71 | 71 ✓ | 71 |

**`loader.efi` 尺寸是唯一的判别位**：日志里是 `0x11e00`(73216)，只与 rr1 相符，
kk1 是 `0x11c00`(72704)。且 rr1 的 `payload.bin` **恰好 4 个条目、无 `usb` 标记**，
与日志打印的 4 个条目完全吻合。→ **日志来自 rr1 运行，确凿。**

---

## 4. logdump 读取结果

| 项目 | 值 |
|---|---|
| 分区 | `/dev/block/sda16`（`by-name/logdump`），64 MiB |
| 分区总大小 | 67,108,864 B |
| 日志有效区 | **前 151,552 B**（loader 自报写入长度），有效文本 149,778 B（到 `== END OF LOG ==`） |
| `strings` 抽取 | 705,979 B / 21,928 行 |
| 之后 | 全 0，直到偏移 23,748,639 才出现 Android 原厂残留（`/apex/com.android.*`） |
| 拉回原始数据 | `work/runs/rr1-logdump/capture/logdump-before.bin`（64 MiB，`bd1a3209…cc6ab70`） |

> **不自动恢复 Android，未对 logdump 做任何写操作** —— 全程只读 `dd if=`。

日志头（证明是本次运行、且 one-shot 模式）：
```
== XNULOADER v3 ==
CurrentEL=1 MIDR=517f803c MMFR0=101122 CNTFRQ=19200000 image=a1000000
display 1080 x 2248 at 9d400000
platform dipper
payload entry 'loader.efi' size 11e00
payload entry 'kernel' size efc3a0
payload entry 'ramdisk' size a35000
payload entry 'cmdline' size 47
```

---

## 5. 关键日志摘录

### 5.1 panic 全文（核心）

```
--- panic buffer ---
panic(cpu 3 caller 0xfffffff00781aa68): Process 1 exec of /sbin/launchd failed, errno 2 @kern_exec.c:7154
Debugger message: panic
Device: D22
Hardware Model: iPhone10,3
ECID: 0000052445730001
Kernel version: Darwin Kernel Version 22.5.0: 2026
 16:01:54 CST; <USER>:xnu-8796.121.2/BUILD/obj/DEVELOPMENT_ARM64_BCM2837
Kernel UUID: 432A78BB-3B34-3056-9A86-D8A9758EAF1C
Kernel text base:  0xfffffff007004000
roots installed: 0
Paniclog version: 14
Panicked task 0xfffffff4a8d3f9b0: 1 pages, 1 threads: pid 1: init
Panicked thread: 0xfffffff3c2d75ee0, backtrace: 0xfffffffb7f68f640, tid: 200
CORE 3 is the one that panicked.
```

**panic 原因：`errno 2`（ENOENT）—— root 里没有 `/sbin/launchd`。**
`/sbin` 目录存在，但 `launchd` 可执行文件不在 root.apfs 里（`strings` 全表无 `launchd` 二进制条目，
只有 `LaunchDaemons`/`com.apple.nanoregistrylaunchd.plist` 等 plist 名字）。
→ 这**不是**内核/驱动 bug，是 **userland 打包缺失**。内核本身已完整启动到 `bsd_init` 结束。

### 5.2 Darwin Kernel Version

```
Darwin Kernel Version 22.5.0: 2026
 16:01:54 CST; <USER>:xnu-8796.121.2/BUILD/obj/DEVELOPMENT_ARM64_BCM2837
```

### 5.3 最后成功的子系统

panic 前最后走完的完整链路（时间戳 `22.97x`，即启动后约 22.97 s）：
```
[22.911736] BSD root: md0, major 1, minor 0
[22.911743] bsd_init: vfs_mountroot
[22.912266] bsd_init: calling VFS_ROOT
[22.912284] bsd_init: calling devfs_kernel_mount
[22.973686] bsd_init: calling siginit
[22.973690] bsd_init: calling bsd_utaskbootstrap
[22.973888] bsd_init: calling mountroot_post_hook
[22.973893] bsd_init: done
[22.973912] load_init_program: attempting to load /usr/appleinternal/sbin/launchd.development
[22.974237] load_init_program: attempting to load /sbin/launchd
```

**`bsd_init: done` 是最后成功的子系统边界。** 即：root 挂载（md0/APFS）、devfs、
siginit、utaskbootstrap、mountroot_post_hook **全部成功**，卡在**用户态第一个程序 exec**。

### 5.4 audio 子系统（任务关心项）

```
[22.972045] mi8rp: audio=5: resident session
[22.973673] audio: ring sink installed (bounded session)
audio: final count-only snapshot=stable calls=0 frames=0 chunk=0..0 zero=0 nonzero=0
       peak_l=0 peak_r=0 first_us=0 last_us=0 max_gap_us=0 invalid=0 volume_gen=0
       below=0 muted=0 volume_changes=0 volume_seen=0 volume_sample_us=22963532
audio: LIVE HAL_max_gap_us=0 source_clipped_samples=0
```
audio 初始化**成功**（`ring sink installed`、`resident session`），但**无实际音频流量**
（`calls=0 frames=0`）—— 因为 launchd 没起来，没人去播。**audio 不是 panic 原因。**

### 5.5 GPU / 其它已通子系统

```
[22.967547] mi8gpu: THE GPU STAYS ON for the system to draw with: addresses 0x40000000..0xefffffff are the kernel's to give
[22.972032] mi8rp: mss steps up to 6
```
`mi8gpu` 频率表（domain 1 共 40 行）、GMU 时钟、`mi8rp` MSS 均已跑通。

### 5.6 那 15 层 lr 栈回溯 —— **已全部符号化**

> 任务描述里说的是「13 层 lr 回溯」，实测 logdump 里是 **15 层**（`grep -c 'lr: 0x'` = 15）。
> 差异应是此前用别的手段（屏幕/部分日志）数出来的；以本次落盘日志为准：**15 层，全部已符号化**。

用内核 Mach-O 的 `LC_SYMTAB`（53,447 个符号）自行实现符号解析（无 `atos`/`llvm-atos` 可用）：

| # | lr | 符号 |
|---|---|---|
| 1 | `0xfffffff0072d7c1c` | `_handle_debugger_trap+0x44c` |
| 2 | `0xfffffff007473a80` | `_kdp_trap+0x20` |
| 3 | `0xfffffff007463e14` | `_handle_uncategorized+0x170` |
| 4 | `0xfffffff007462e48` | `_sleh_synchronous+0x268` |
| 5 | `0xfffffff0074625a4` | `_fleh_synchronous+0x28` |
| 6 | `0xfffffff0072d7258` | `_DebuggerTrapWithState+0x48` |
| 7 | `0xfffffff0072d83b0` | `_panic_trap_to_debugger+0x2dc` |
| 8 | `0xfffffff007ade2e0` | `_Assert+0x0` |
| 9 | `0xfffffff00781aa68` | **`_load_init_program+0x1cc`** ← caller，panic 点 |
| 10 | `0xfffffff0077ee2e0` | `_bsdinit_task+0x7c` |
| 11 | `0xfffffff00783b340` | `_bsd_ast+0x330` |
| 12 | `0xfffffff0072cb89c` | `_ast_taken_user+0xf8` |
| 13 | `0xfffffff0074629c0` | `user_take_ast+0xc` |
| 14 | `0xfffffff0074627fc` | `_thread_bootstrap_return+0x4` |
| 15 | `0xfffffff0074685c0` | `_Call_continuation+0x40` |

**栈回溯语义**：`_Call_continuation` → `_thread_bootstrap_return` → `user_take_ast`
→ `_bsd_ast` → **`_bsdinit_task`** → **`_load_init_program`（errno 2，exec 失败）**
→ `Assert` → `panic_trap_to_debugger` → … → `_handle_debugger_trap`（栈顶，自陷处理）。

与 `caller 0xfffffff00781aa68` = `_load_init_program+0x1cc` **完全自洽**。
栈回溯里**没有任何驱动/UFS/GPU/audio 帧** —— 进一步确认 panic 是 userland 缺文件，而非硬件驱动问题。

---

## 6. 落盘文件

| 路径 | 说明 |
|---|---|
| `work/runs/rr1-logdump/capture/logdump-before.bin` | logdump 全 64 MiB 原始镜像，`bd1a3209…cc6ab70` |
| `work/runs/rr1-logdump/capture/logdump-before.txt` | `strings` 全量抽取，705,979 B / 21,928 行 |
| `work/runs/rr1-logdump/capture/logdump-log-only.bin` | 仅日志有效区 151,552 B（干净、无 Android 残留） |

> 命名用 `before` 是因为这是**读取动作发生时的现状快照**（未刷机、未改动分区）。

---

## 7. 未做的事 / 风险

- **没有执行 `fastboot flash`**：boot 已与 rr1 逐字节相同（§2），重复刷写无收益、只增加变砖窗口。
  如需强制重刷以复现，命令是：
  `fastboot -s <DEVICE_SERIAL> flash boot work/runs/rr1-logdump/boot-equuleus-rr1.img`
- **没有恢复 Android**（按任务要求）；备份 `work/8ud-baseline/boot-backup.img`
  （67,108,864 B，`0de4cd55…1225559`）与 rr1 镜像均**未被修改**。
- **没有对 abl 做任何操作**；除 `boot`(sde45) 外未写任何分区；`sda16` 只读。
- 全程每条 fastboot/adb 命令均带 `-s <DEVICE_SERIAL>`；对无关设备 `ESE60QR2000296` 未发任何命令。
- **下一步建议（需人类决策）**：panic 根因是 root.apfs 缺 `/sbin/launchd`。
  要往下走应补 userland（把 launchd 打进 `root.apfs`），而不是继续调内核/驱动。

---

## 8. 恢复指引

设备当前在 **recovery**（adb root 可用）。要回 Android：
```
adb -s <DEVICE_SERIAL> reboot            # 或长按电源 10-15 s
```
若要回到出厂 boot：
```
fastboot -s <DEVICE_SERIAL> flash boot work/8ud-baseline/boot-backup.img
```
