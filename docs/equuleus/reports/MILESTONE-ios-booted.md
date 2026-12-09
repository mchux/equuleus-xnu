# MILESTONE：iOS 16.5 在 Xiaomi Mi 8 UD (equuleus) 上完整运行

- 日期：2026-12-02 00:03（本地时间；镜像 yy1 于 2026-12-01 23:44 建成）
- 设备：Xiaomi Mi 8 UD / `equuleus` / serial `<DEVICE_SERIAL>`（SDM845，A-only，retrofit 动态分区）
- 结论：**iOS 16.5（Darwin 22.5.0 / xnu-8796.121.2）在真机上完整启动 —— 锁屏 + 主屏幕 + 触摸全部工作**
- 生效镜像：`work/runs/yy1-stage0-md0/boot-equuleus-yy1.img`，21,663,744 B，sha256 `1d438db89e17682ff399d411b70dabcdb46ed74b98588358e6888e4f9115c636`
- 证据原则：本文每个数字都可在仓库内复核；**凡不是本次 yy1 直接观测的，都注明出处轮次**（见 §5 开头的说明）
- 本文档为纯主机产物：**未执行任何 adb / fastboot**，未改代码、未改镜像（设备正在跑 iOS，不打断）

---

## 1. 成就

iOS 16.5 内核（Darwin 22.5.0 / xnu-8796.121.2）在 Xiaomi Mi 8 UD（`equuleus`，Qualcomm SDM845）上
**从 Android 的 `boot` 分区一路跑到 SpringBoard**：

| 能力 | 状态 | 观测方式 |
| --- | --- | --- |
| 锁屏界面（时间、日期） | ✅ 正常显示 | 用户实机目视确认 |
| 主屏幕（App 图标） | ✅ 正常 | 用户实机目视确认 |
| 显示（无花屏 / 无闪烁 / 无颜色异常） | ✅ 正常 | 用户实机目视确认 |
| 触摸 | ✅ 可用 | 用户实机操作确认 |
| Wi-Fi | ⚠️ 不可用 | 预期内，见 §6.1 |
| USB（对主机） | ⚠️ 不可用 | 已知限制，见 §6.2 |

这是本项目第一次越过「内核启动」进入「用户态 + 图形栈 + 输入栈」，即 **第一次得到可交互的 iOS**。
上一次里程碑（`MILESTONE-xnu-booted.md`）停在「内核日志输出到屏幕」；本次在它之后又修掉 3 个
用户态启动阻塞项（ramdisk 内容、stage0 挂载路径、APFS 双卷容器）并附带修掉一个 APFS 写入器的隐藏 bug。

---

## 2. 五个关键修复（按发现顺序）

### 修复 1：lld → GNU ld（UEFI 构建工具链）

```
症状：fastboot flash boot 成功，但卡小米 logo，USB 零枚举（lsusb 无任何 18d1 设备，6 次尝试全灭）
根因：为让 clang 22 编过 2022 年的 edk2，打了 2 处 BaseTools 补丁，其中 GenFw 跳过 r_info==0 的
      占位重定位。lld 在 GenFw 真正处理的 SHF_ALLOC relocation 里产生 40,872 个 r_info==0
      （GNU ld 是 0 个）→ FD 里 4 万个数据段引用未修正 → DXE 跳野指针 → USB 控制器初始化不了
修复：Docker + Ubuntu 20.04 + gcc 9 + GNU ld 2.34 构建，两处 BaseTools 补丁全部回滚
验证：GenFw-relevant（target=SHF_ALLOC）的 r_info==0 由 40,872 → 0，UEFI 随即启动
```

出处：`dd1-gcc5-build.md §5.1/§5.2`（`relocs=456510 r_info==0=40872` 对 `relocs=619914 r_info==0=0`），
补丁回滚记录 `basetools-patches-before-revert.diff`。

### 修复 2：XNUP payload 内嵌

```
症状：xnuloader 以 18d1:d00d 枚举成功，但 getvar / get_staged 全部 120 秒满额超时
根因：XNUP 容器只有 72 B 头 + "usb" 标记，无 payload
      → parse_payload() magic 校验通过（have_payload=1），但 pi.kernel == NULL
      → run_kernel() 打印 "no kernel in payload" 后返回
      → platform_dipper.no_log_write = 1 → 落入 "-- held --" 死循环
      → 永不启动 fastboot server（所以是满额超时，而不是拒绝）
修复：mkpayload.py 生成完整 payload（loader.efi + kernel + ramdisk + cmdline），XNUP 容器 26 MB
验证：loader 直接读内存中的 payload 并跳转内核（无 USB 交互）
```

出处：`kk1-payload-embedded.md §1-§3`；本次 yy1 的容器 26,755,664 B（`payload.bin`，sha `e9fb5819…`），
条目实测：`loader.efi 73216` / `kernel 15713184` / `ramdisk 10969088` / `cmdline 44`。

### 修复 3：内核日志落盘

```
症状：内核 panic 后无任何日志，只能靠拍照读屏
根因：platform_dipper.no_log_write = 1（原本为保护 logdump 分区不被覆盖）
修复：改为 0，日志写入 logdump（sda16，64 MiB）
验证：dd if=/dev/block/sda16 bs=1M count=64 | strings 得到 1975 行完整内核日志
```

出处：`rr1-logdump-enable.md`（`no_log_write @0xb930 = 0`）、`ss1-logdump-capture.md`
（`log: 151552 bytes written to logdump (0), read back the same (0)`）。
本次落盘的日志：`work/8ud-baseline/kernel-log-rr1.txt`（142,350 B / 1975 行）。
**这一步是整个项目的信息基础设施**：没有它，后面 3 个修复都只能靠猜。

### 修复 4：ramdisk 内容错误

```
症状：panic(cpu 3): Process 1 exec of /sbin/launchd failed, errno 2 @kern_exec.c:7154
根因：payload 的 ramdisk 槽放的是 root.apfs（485 文件，只有 /sbin/init，没有 launchd）
      → 内核 load_init_program 找 /sbin/launchd 直接 errno 2
修复：换成 flashboot.apfs（Boot 卷，含 /sbin/launchd = 34,536 B 的 stage0）
验证：apfs-tool stat flashboot.apfs /sbin/launchd 命中
```

出处：`uu1-ramdisk-vs-rootapfs.md`（`root.apfs` 里 grep 不到 launchd）、
`vv1-flashboot-ramdisk.md`；本次 yy1 实测 `vol0 /sbin/launchd: rc=0 uncompressed 34536`。

### 修复 5：stage0 挂载路径 + 双卷容器

```
症状：stage0: cannot mount /dev/md1 → reboot(RB_HALT)，屏幕停住
根因：两件事叠加
      (a) stage0.c:27 硬编码 mount(..., "/dev/md1")，但一次性 payload 只有一个 ramdisk 槽，
          内核只产生 md0（loader.c:2623 "becomes /dev/md0, the root device"）→ /dev/md1 不存在
      (b) 即使改成 md0 也不够：root 卷（redwood）与 Boot 卷（flashboot）必须同处一个 APFS 容器，
          否则 md0 上找不到 redwood 卷
修复：(a) stage0.c 改为 "/dev/md0,v=1"（v = 容器内 nx_fs_oid[] 下标，redwood 是 [1]）
      (b) mkapfs.py 重建双卷容器（[0] Boot + [1] redwood），作为唯一的 ramdisk 槽
验证：llvm-objdump -d 从镜像里读回 stage0，确认 bl _mount 的 x3 参数指向 "/dev/md0,v=1\0"
```

出处：`yy1-stage0-md0.md §2-§4`（`v=N` 的语义来自 `apfs_vfsops.c:1252-1267`）。
本次 yy1 的复核：`apfs-tool info combined.apfs` → `[0] Boot` / `[1] redwood`，`nx_max_file_systems=2`；
`stage0-from-image` 里 strings 只有 `/dev/md0,v=1`，**没有** `/dev/md1`。

---

## 3. 附带修复的隐藏 bug（APFS 写入器）

`work/hackios/tools/apfs/mkapfs.py`（现 `:864`）原本是：

```python
min(100, div_up(bc * BS, 512 * 1024 * 1024))     # Apple 按容器大小缩放卷槽数
```

对任何 < 512 MB 的容器恒为 **1**，于是 NXSB 偏移 180 的 `nx_max_file_systems = 1`。
而读者（内核 `bsd/miscfs/apfs/apfs_lib.c:1115-1128` 与 `apfs-tool`）**只遍历到这个计数**：

```c
uint32_t maxfs = le32(blk + 180);
if (maxfs > APFS_NX_MAX_FILE_SYSTEMS) maxfs = APFS_NX_MAX_FILE_SYSTEMS;
for (i = 0; i < maxfs; i++) { ... }        /* 卷 1 在计数外 → 根本看不见 */
```

⇒ 无论写进多少个卷，内核都只看得见卷 0。这解释了为什么「`cat flashboot.apfs root.apfs` 拼出来的
1024 块容器只有一个卷」——不是拼接方式错，是写入器自己把槽数写成了 1。

修复（取 Apple 缩放值与实际卷数的较大者）：

```python
max(min(100, div_up(bc * BS, 512 * 1024 * 1024)), len(self.vols))
```

验证：yy1 的 `verify_yy1.log` 里 `[PASS] combined.apfs nx_max_file_systems covers every volume`、
`[PASS] apfs-tool info lists exactly 2 volumes`。

---

## 4. 完整启动链（已端到端验证）

```
abl（fastbootd flash boot，写 /dev/block/sde45）
  → BootShim (192 B，sha 2f568306…)
  → SDM845_UEFI.fd (GCC5 编译，7,340,032 B，sha 5c58f5ee…)
  → UEFI DXE（USB / 显示 / 存储初始化）
  → XnuLoaderDxe → loader.efi (73,216 B，sha 58f1652c…)
  → 读 XNUP payload (26,755,664 B，全在内存中)
  → 跳过 USB（容器内无 "usb" 标记 ⇒ 一次性启动）
  → 加载 XNU 内核到 pa f7004000
  → Darwin Kernel Version 22.5.0 启动
  → bsd_init 全套完成
  → md0 = combined.apfs ([0] Boot + [1] redwood)
  → stage0 mount /dev/md0,v=1  → /redwood
  → execve /sbin/init → launchd → SpringBoard
  → iOS 锁屏 + 主屏幕 ✅
```

链上每一步的取证位置：

| 步骤 | 证据 |
| --- | --- |
| shim/FD/XNUP/DTB 依次拼装 | `verify_yy1.log`：`payload[0:192] == BootShim.bin`、`payload[192:192+FD] == rebuilt GCC5 FD`、`XNUP magic right after FD`、`appended DTB sha==54dac879` |
| 无 usb 标记 | `[PASS] NO 'usb' marker (one-shot image)` |
| 内核落址 f7004000 | `kernel-log-rr1.txt:12` `kernel loaded at pa f7004000..f83c4000` |
| 内核版本 | `kernel-log-rr1.txt:907` `Darwin Kernel Version 22.5.0 … xnu-8796.121.2/…/BCM2837` |
| md0 = 唯一 ramdisk | `kernel-log-rr1.txt:1121-1122` `Added memory device md0/rmd0 …` / `BSD root: md0, major 1, minor 0` |
| 容器两个卷 | `apfs-tool info combined.apfs`：`[0] Boot`（3 files）、`[1] redwood`（485 files） |

---

## 5. 已验证工作的硬件

> **出处说明（重要）**：`kernel-log-rr1.txt` 是 **rr1 那一轮**（ramdisk = root.apfs）从 `logdump` 取回的日志。
> 它与 yy1 共用同一个 GCC5 FD、同一个 `loader.efi`（sha `58f1652c…`）、同一个内核（sha `cbef0d08…`）、
> 同一份 DTB，**只差 ramdisk 内容与 stage0 的挂载字符串**。因此它证明了「UEFI + 内核 + 各硬件驱动」
> 在 equuleus 上真实工作；它**不**直接证明「SpringBoard 起来了」——后者由用户实机目视确认（锁屏 + 主屏幕 + 触摸）。
> yy1 那一轮没有做 logdump 回读（设备已在跑 iOS，本任务禁止 adb/fastboot）。

从 `logdump` 内核日志确认：

| 子系统 | 证据（`kernel-log-rr1.txt` 行号） |
| --- | --- |
| GPU（Adreno 630） | `:320` `fw/a630_gmu.bin: 32768 bytes, first words 00043f80 00000009 f3804805 48058808`；`:347` `the firmware is in the GMU's memory (word sum 0xe19e48be): 0 of 8192 words read back wrong`；`:408` `tables at 0xfc638000 (level 1), 13 pages mapped`；`:444` `0 of 13 pages translated wrong`；`:349-364` PDC 映射 0xb280000 并逐项回读一致；`:878` `THE GPU STAYS ON for the system to draw with` |
| 触摸（ST FTS） | `:230` `pin 31 (touch interrupt)`；`:232` `pin 32 (touch reset)`；`:330-331` 运行时重配为 input/output（与实测引脚一致）；`:210-220` SE14 (QUPV3_WRAP1_S6) 时钟与引擎寄存器读到 |
| 电池 | `:338` / `:1269` `soc 0xff 0xff -> 99%, voltage 0x8b7a -> 4358 mV, … temperature 0x04b6 -> 28.5 C` |
| 蓝牙 | `:323` / `:1252` `bt: loopback SAME; engine status 0x41000, …` |
| 按键 | `:315` `the PM8998's power-on block says type 0x1, subtype 0x4`；`:345` `raw PON status 0000` |
| 音频 | `:1965` `audio: final count-only snapshot=stable … volume_sample_us=22963532`（跑到采样阶段） |
| UFS | `:14-25` 6 个 LUN（unit 0..5）全部识别；`:15` `GPT header crc right (70f31a81), table of 32 entries crc right (324d3cc1)` —— 与 G4a 后一致 |
| 显示 | `:3` `display 1080 x 2248 at 9d400000`；`:1119` `MiniIOMobileFramebuffer: fb_native=2 … 1125 x 2436 stride 4608` |
| CPU 频率表 | `:837-876` cpufreq 40 行 LUT（row 0..39，825 → 2803 MHz）由 RPMh 读出 |

---

## 6. 已知限制

### 6.1 Wi-Fi 不可用

- 现象：`net: en0 attached on the phone's radio (ath11k) (a radio), link down`（`kernel-log-rr1.txt:881`）
  —— 接口挂上了，但链路从未起来。
- 直接原因：**cmdline 里没有 `wifi=1`**。`redwood_wifi_init()`（`bsd/dev/redwood_wifi.c:4270`）在
  `wifi` / `wifi_step` 都未给出时直接 `return`，整条 radio 启动流程不执行。
  yy1 的 cmdline 实际内容是 `bootcpu=7 cpus=7 ufs=2 root_apfs=ufs_darwin`（`cmdline.txt` 磁盘上 43 B，
  payload 条目 44 B = 含结尾 NUL），既没有 `wifi=1`，也没有 `--wifi` 打包器会写的 `wifi_mac=`。
- 修复方向（两步，缺一不可）：
  1. payload 加 `--wifi`（`tools/build/build-payload.py`）：会写入 `wifi_mac=<本地管理单播>` 并带上
     `firmware-5.bin` 的 sha 记录。**`firmware-5.bin` 已有**：`work/hackios/fw-wifi/firmware-5.bin`，
     60 B，sha256 `fef6539e0127579536bc977be57a90d018b83f2931fedc3a8870fbe38d6c4127`（已复核，与打包器硬闸一致）。
  2. **还缺 WCN3990 的 DSP 镜像**：`redwood_wifi.c:4290` 在 `wifi=1` 且 `last_step==0` 时先
     `image_file("wpss.mdt", &size)`，取不到就打印
     `wifi: wifi=1, but the radio's firmware is not in the small image …: no Wi-Fi` 然后返回。
     本机 `work/hackios/fw-wifi/` 里**只有** `firmware-5.bin`，全仓库 `find -name 'wpss*'` 只命中
     `rom/…/vendor/rfs/…/wpss`（目录，不是固件镜像）。
     ⇒ 只加 `--wifi` 会得到上面那句打印，仍然没有 Wi-Fi；需要从设备的
     `/vendor/firmware_mnt/image/wpss.mdt` + `wpss.b02..b07` 取回放进 `work/hackios/fw-wifi/`。
     这与 §6.1 的「已知限制」一致：**Wi-Fi 是数据缺口，不只是开关缺口**。
     （已就绪的其他前置件：`work/hackios/fw-bt/crbtfw21.tlv` + `crnv21.bin` 已有，`local/wifi-mac`
     已有 18 B 的 MAC 文本，所以 `--wifi` 的蓝牙/ MAC 硬闸都能过；卡的只有 `wpss.*`。）

### 6.2 USB 不可用（对主机）

- `UsbDeviceDxe` 的 `DEV_STATE_SUSPENDED` 状态**没有 resume 路径**：状态机表的 `BusEventResume` 槽为 NULL。
- 源码不存在（该 DXE 只有官方二进制）；官方二进制与我们逐字节相同 ⇒ 不是我们编坏的。
- dipper 项目同样放弃了 USB，改用「内核日志写 logdump 分区 + recovery 里 dd 回读」这条路（§2 修复 3）。
- 影响：不能 adb / fastboot / 不能从主机实时看日志；调试必须靠 logdump 落盘 + 重启到 recovery。

### 6.3 设备名报 `dipper`（故意的）

- `platform_dipper.name = "dipper"` 保持不动是有意的：内核 `pexpert/arm/pe_bootargs.c` 的
  **33 项默认参数 gate** 依赖 `device_type == "dipper"`（`token-semantics.md §1`），
  音频侧也有硬门：`bsd/dev/mi8_audio_sink.c:193` 与 `:278` 都是
  `size != sizeof("dipper") || memcmp(type, "dipper", sizeof("dipper"))` → 不匹配就直接 return。
- 后果：改掉 `dipper` 会**永久失去音频**（及其它依赖该 gate 的默认参数）。
- 因此日志第 4 行永远是 `platform dipper`（`kernel-log-rr1.txt:4`），这不是 bug。

---

## 7. 关键产物清单（sha256 均为本次主机实测）

| # | 路径（相对 `<WORKSPACE>`） | 大小 (B) | sha256 | 说明 |
| --- | --- | --- | --- | --- |
| 1 | `work/runs/yy1-stage0-md0/boot-equuleus-yy1.img` | 21,663,744 | `1d438db89e17682ff399d411b70dabcdb46ed74b98588358e6888e4f9115c636` | **生效镜像**（已刷入 boot） |
| 2 | `work/runs/yy1-stage0-md0/combined.apfs` | 10,969,088 | `3ace4c2c63fa47708c785a2b404c4671353310e5c6401f268ee4cc769a26769e` | 双卷容器 `[0] Boot` + `[1] redwood` |
| 3 | `work/hackios/userland/flashboot.apfs` | 4,194,304 | `763ef78f09fa83a0a096d370caf9573849b8b5e20e2fbda2a638c1f38d30e0f5` | 已用新 stage0 重建的 Boot 卷源 |
| 4 | `work/runs/yy1-stage0-md0/stage0-from-image`（= 容器内 `/sbin/launchd`） | 34,536 | `d5071cefb8dadf59d456594787bd160d592660bda46f6447de132c3190fe8f52` | 从镜像里读回的 stage0（含 `/dev/md0,v=1`） |
| 5 | `work/runs/yy1-stage0-md0/loader.efi` | 73,216 | `58f1652c9094247d8baf246e99bfe9191447ecc9ce8cd4f7e3788dcfccb3b5a8` | XNU loader（`no_log_write=0`） |
| 6 | `work/runs/yy1-stage0-md0/SDM845_UEFI.fd` | 7,340,032 | `5c58f5eee10fde00ad7f2a7385b5c3c5bd9c860d56ec18452b33fafa567e4311` | GCC5 + GNU ld 构建 |
| 7 | `work/hackios/xnu-src/xnu-8796.121.2/BUILD/obj/DEVELOPMENT_ARM64_BCM2837/mach.development.bcm2837` | 15,713,184 | `cbef0d080de692c81c4f6b98c15d9998edbf1ccdeb70988ffb4741350fbfb60e` | XNU 内核 |
| 8 | `work/images/darwin.img` | 8,365,539,328 | `9efb156f417e32b6f92d709af33c0e8e584693c3fbd29eaf139b57eee3735560` | darwin 分区镜像（未写入设备） |
| 9 | `work/8ud-baseline/boot-backup.img` | 67,108,864 | `0de4cd55dd19680fb764cdbea0cefa528ccb5589901fa6cb4d69ea7cd1225559` | **原 Android boot 备份（回退用）** |

附（链上其余构件，便于复现）：

| 路径 | 大小 (B) | sha256 |
| --- | --- | --- |
| `work/runs/yy1-stage0-md0/payload.bin` | 26,755,664 | `e9fb5819c2e9e93ffc27fd78f4a93c5ef1bcd772623829ca0b83f523a2d8e05a` |
| `work/hackios/userland/root.apfs` | 10,702,848 | `dbd85334b495581f8123b8e22463fd3f525ce0fef543a0dc2d4f66bfcb48c4d3` |
| `work/edk2/tools/BootShim/BootShim.bin` | 192 | `2f5683065b71734bd3e6f52e5b88bc92e55ba71435b717a9569ddcd96e01458f` |
| `work/8ud-baseline/equuleus.dtb.bak-dipper-copy`（镜像尾部追加的 DTB） | 494,189 | `54dac87914edea4d29377da9e3295425028f5b9bbdbfe24f58f8bf18f70fc47f` |

复核命令（只读，秒级）：

```bash
sha256sum work/runs/yy1-stage0-md0/boot-equuleus-yy1.img \
          work/runs/yy1-stage0-md0/combined.apfs \
          work/hackios/userland/flashboot.apfs \
          work/runs/yy1-stage0-md0/stage0-from-image
```

---

## 8. 回退方法

设备现在跑的是 iOS，**不要在它运行期间刷**。回 Android 有两条路：

```bash
# 路 A：进 fastboot（音量下 + 电源），从主机刷回原 Android boot
fastboot -s <DEVICE_SERIAL> flash boot work/8ud-baseline/boot-backup.img

# 路 B：进 recovery，把备份 dd 回 boot 分区（sde45）
adb shell "dd if=/tmp/bb.img of=/dev/block/sde45 bs=1M; sync"
#   （/tmp/bb.img 需先把 boot-backup.img push 上去）
```

- `boot-backup.img` = 67,108,864 B，sha256 `0de4cd55dd19680fb764cdbea0cefa528ccb5589901fa6cb4d69ea7cd1225559`。
- **只写 `boot`（`/dev/block/sde45`）**。本次工作没有改 GPT、没有改 `abl`、没有写 `userdata`，
  所以回退只需还原这一个分区；Android 侧 `/data` 应原样可用。
- 备份是否仍完好可先只读校验：
  `adb shell "dd if=/dev/block/by-name/boot bs=1M count=64 | sha256sum"` 应等于上面的 sha。

---

## 9. 下一步（可选，按性价比排序）

1. **启用 Wi-Fi**（数据 + 开关两件事，见 §6.1）：取回 `wpss.mdt` + `wpss.b02..b07` 放进
   `work/hackios/fw-wifi/`，payload 加 `--wifi` 重打包。注意 `--wifi` 的打包器硬闸只校验
   `firmware-5.bin`，**不校验 `wpss.mdt`**，缺了会在内核里打印一句然后静默没有 Wi-Fi。
2. **持久化 `/private/var`**：`--persist`（`build-payload.py` 会写
   `ufs_write=1 var_store=1 var_save_ms=120000`，且要求 `--seconds >= 180`）。
   注意它会**写设备存储**（darwin 分区 blocks ≥ 2042368），跑之前先确认 `darwin` 分区状态。
3. **修 USB**（低优先级）：`UsbDeviceDxe` 的 `BusEventResume` 槽为 NULL 且无源码，dipper 也放弃了。
   当前 `logdump` 方案已够用，不建议为它冒险。

---

## 附：本轮工作记录（同批产物）

| 文件 | 内容 |
| --- | --- |
| `yy1-stage0-md0.md` | stage0 挂载路径修复（`/dev/md1` → `/dev/md0,v=1`）的完整分析 |
| `xx1-combined-apfs.md` | 双卷容器为什么必须重建、`cat` 为什么不行 |
| `vv1-flashboot-ramdisk.md` | ramdisk 从 `root.apfs` 换成 `flashboot.apfs` |
| `uu1-ramdisk-vs-rootapfs.md` | `launchd` 缺失导致 panic 的取证 |
| `rr1-logdump-enable.md` / `ss1-logdump-capture.md` | 日志落盘开关 + 从 logdump 回读 |
| `kernel-log-rr1.txt` | 1975 行完整内核日志（§5 全部数字的出处） |
| `oo1-usb-suspend-analysis.md` | USB 挂起态无 resume 路径的只读分析 |
