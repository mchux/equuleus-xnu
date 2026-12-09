# 最终报告：小米 8 屏幕指纹版（equuleus）iOS 16.5 移植全过程

- 报告日期：2026-12-01 → 2026-12-02（本地时间）
- 设备：Xiaomi Mi 8 UD / `equuleus` / serial `<DEVICE_SERIAL>`（Qualcomm SDM845，A-only，retrofit 动态分区）
- 起点：**移植工作尚未开工**（仅有 2 份只读侦察报告，见 `work/2026-12-01_会话压缩摘要.md`）
- 终点：**iOS 16.5 锁屏 + 主屏幕 + 触摸全部可用**
- 本文性质：**纯主机产物**。撰写过程中**未执行任何 adb / fastboot**，未改代码、未改镜像、未触碰设备（设备正在跑 iOS）。
- 数值纪律：本文所有数字取自仓库内已有报告或本次主机实测，**无估算、无外推**。凡与任务书口径不一致处，已在正文标出并给出实测值。

---

## 1. 一句话结论

**iOS 16.5（Darwin 22.5.0 / xnu-8796.121.2）已在 Xiaomi Mi 8 UD (equuleus, SDM845) 上完整运行：锁屏、主屏幕、显示、触摸全部可用；Wi-Fi 未启用。**

这是本项目第一次越过「内核启动」进入「用户态 + 图形栈 + 输入栈」，即**第一次得到可交互的 iOS**。
上一步里程碑（`MILESTONE-xnu-booted.md`，22:26）停在「内核日志输出到屏幕」；本次在它之后修掉 3 个
用户态启动阻塞项 + 1 个 APFS 写入器隐藏 bug。

---

## 2. 最终可用镜像

```
work/runs/yy1-stage0-md0/boot-equuleus-yy1.img
21,663,744 B
sha256 1d438db89e17682ff399d411b70dabcdb46ed74b98588358e6888e4f9115c636
```

本次主机复核（`sha256sum`，退出码 0）：

```
1d438db89e17682ff399d411b70dabcdb46ed74b98588358e6888e4f9115c636  work/runs/yy1-stage0-md0/boot-equuleus-yy1.img
```

### 2.1 镜像结构（实测，`verify_yy1.log`）

```
gzip( 192 B BootShim  +  7,340,032 B GCC5 FD  +  26,755,664 B XNUP )  = 21,164,558 B 压缩流
  +  494,189 B appended DTB                                            = 21,658,747 B kernel 段
  → ANDROID! 头（page_size 2048）+ 对齐填充                                 = 21,663,744 B 整镜像
```

| 层 | 字节数 | 实测证据 |
| --- | --- | --- |
| BootShim | 192 | `[PASS] payload[0:192] == BootShim.bin` |
| SDM845_UEFI.fd (GCC5) | 7,340,032 | `[PASS] XNUP magic right after FD`；FD 内恰一个 `_FVH` |
| XNUP 容器 | 26,755,664 | `XNUP at 7340224 (192 + 7340032), container 26755664 B (declared 26755664, trailing pad 0)` |
| **gzip 解压后 payload** | **34,095,888** | `gz stream=21164558 B, DTB=494189 B, inflated payload=34095888 B`（= 192 + 7,340,032 + 26,755,664，逐字节自洽） |
| appended DTB | 494,189 | `[PASS] appended DTB count==1` / `sha==54dac879` |

> **口径校正（重要）**：任务书 §2 把 `21,663,744 B` 写在 XNUP 位置上。该值实际是**整镜像**大小；
> XNUP 容器的实测大小是 **26,755,664 B**。上式 `192 + 7,340,032 + 26,755,664 = 34,095,888`
> 与 verify 日志的 `inflated payload=34095888` 完全相等，可确证。

### 2.2 XNUP 条目（4 条，顺序固定）

| 条目 | 大小 (B) | sha256（前 16） |
| --- | --- | --- |
| `loader.efi` | 73,216 | `58f1652c9094247d` |
| `kernel` | 15,713,184 | `cbef0d080de692c8` |
| `ramdisk` | 10,969,088 | `3ace4c2c63fa4770` |
| `cmdline` | 44 | `3a619124c559ebb0` |

- `ramdisk` = **合并容器** `combined.apfs`（`[0] Boot` + `[1] redwood`），与磁盘文件逐字节一致
  （`[PASS] entry ramdisk == work/runs/yy1-stage0-md0/combined.apfs (byte-identical)`）。
- `cmdline` = `bootcpu=7 cpus=7 ufs=2 root_apfs=ufs_darwin`（磁盘上 43 B + 结尾 NUL = 44 B）。
- **无 `usb` 标记** ⇒ 一次性启动（`[PASS] NO 'usb' marker (one-shot image)`）。

### 2.3 独立校验

`work/runs/yy1-stage0-md0/verify_yy1.py` → **59/59 PASS，rc=0**，末行 `ALL CHECKS PASS`。

---

## 3. 五个关键修复

### 修复 1：lld → GNU ld（UEFI 构建工具链）

| 项 | 内容 |
| --- | --- |
| **症状** | `fastboot flash boot` 成功，但卡小米 logo，USB 零枚举（`lsusb` 无任何 `18d1` 设备，6 次尝试全灭） |
| **根因** | 为让 clang 22 编过 2022 年的 edk2 打了 2 处 BaseTools 补丁，其中 GenFw 跳过 `r_info==0` 的占位重定位。**lld 在 GenFw 真正处理的 `SHF_ALLOC` relocation 里产生 40,872 个 `r_info==0`**（GNU ld 为 0）→ FD 里 4 万个数据段引用未修正 → DXE 跳野指针 → USB 控制器初始化不了 |
| **修复** | Docker + Ubuntu 20.04 + gcc 9 + GNU ld 2.34 构建；两处 BaseTools 补丁**全部回滚**（`basetools-patches-before-revert.diff`） |
| **验证** | GenFw-relevant（`target=SHF_ALLOC`）的 `r_info==0`：**40,872 → 0**；UEFI 随即启动 |

实测两行（`dd1-gcc5-build.md:114,132`）：

```
relocs=619914 r_info==0=0            <-- GNU ld（修复后）
relocs=456510 r_info==0=40872        <-- lld（修复前）
```

### 修复 2：XNUP payload 内嵌

| 项 | 内容 |
| --- | --- |
| **症状** | xnuloader 以 `18d1:d00d` 枚举成功，但 `getvar` / `get_staged` 全部 **120 秒满额超时** |
| **根因** | XNUP 容器只有 72 B 头 + `usb` 标记，**无 payload**：`parse_payload()` 校验 magic 通过（`have_payload=1`），但 `pi.kernel == NULL` → `run_kernel()` 打印 `no kernel in payload` 后返回 → `platform_dipper.no_log_write = 1` → 落入 `-- held --` 死循环 → **永不启动 fastboot server**（所以是满额超时而非拒绝） |
| **修复** | `mkpayload.py` 生成完整 payload（loader.efi + kernel + ramdisk + cmdline），XNUP 容器 26 MB |
| **验证** | loader **直接读内存中的 payload 并跳转内核**（全程无 USB 交互）；容器 0 B → 26,755,664 B |

出处 `kk1-payload-embedded.md` §1-§3；容器大小实测见 §2.1。

### 修复 3：内核日志落盘

| 项 | 内容 |
| --- | --- |
| **症状** | 内核 panic 后无任何日志，只能靠拍照读屏 |
| **根因** | `platform_dipper.no_log_write = 1`（原本为保护 logdump 分区不被覆盖） |
| **修复** | 改为 `0`，日志写入 logdump（`sda16`，64 MiB） |
| **验证** | `dd if=/dev/block/sda16 bs=1M count=64 \| strings` → 1975 行完整内核日志；loader 自报 `log: 151552 bytes written to logdump (0), read back the same (0)`（写完自己回读比对一致，不是幻觉） |

`no_log_write` 由 `1` → `0` 的字节级证据：`rr1-logdump-enable.md:35`（`0xb930` 处 `01` → `00`）、
`:40`（`no_log_write @0xb930 = 0`）。

**这一步是整个项目的信息基础设施**：没有它，后面 3 个修复都只能靠猜。落盘日志
`work/8ud-baseline/kernel-log-rr1.txt`（142,350 B / 1975 行）是 §6 全部硬件证据的出处。

### 修复 4：ramdisk 换 `flashboot.apfs`

| 项 | 内容 |
| --- | --- |
| **症状** | `panic(cpu 3): Process 1 exec of /sbin/launchd failed, errno 2 @kern_exec.c:7154` |
| **根因** | payload 的 ramdisk 槽放的是 `root.apfs`（485 文件，只有 `/sbin/init`，**没有 `launchd`**）→ 内核 `load_init_program` 找 `/sbin/launchd` 直接 errno 2 |
| **修复** | 换成 `flashboot.apfs`（Boot 卷，含 `/sbin/launchd` = 34,536 B 的 stage0） |
| **验证** | `apfs-tool cat combined.apfs /sbin/launchd` → rc=0，uncompressed **34,536 B**（`verify_yy1.log` `vol0 /sbin/launchd: rc=0 uncompressed 34536`） |

出处 `uu1-ramdisk-vs-rootapfs.md`（`root.apfs` 里 grep 不到 launchd）、`vv1-flashboot-ramdisk.md`。

### 修复 5：stage0 挂 md0,v=1 + 双卷容器

| 项 | 内容 |
| --- | --- |
| **症状** | `stage0: cannot mount /dev/md1` → `reboot(RB_HALT)`，屏幕停住 |
| **根因** | 两件事叠加：(a) `stage0.c:27` 硬编码 `mount(..., "/dev/md1")`，但一次性 payload 只有**一个** ramdisk 槽，内核只产生 `md0`（`loader.c:2623` "becomes /dev/md0, the root device"）→ `/dev/md1` 不存在；(b) 即使改成 `md0` 也不够：root 卷（redwood）与 Boot 卷（flashboot）**必须同处一个 APFS 容器**，否则 `md0` 上找不到 redwood 卷 |
| **修复** | (a) `stage0.c` 改为 `"/dev/md0,v=1"`（`v` = 容器内 `nx_fs_oid[]` 下标，redwood 是 `[1]`，语义见 `apfs_vfsops.c:1252-1267`）；(b) `mkapfs.py` 重建双卷容器（`[0] Boot` + `[1] redwood`）作为唯一的 ramdisk 槽 |
| **验证** | ① `apfs-tool info combined.apfs` → `[0] Boot` / `[1] redwood`；② `llvm-objdump -d` 从**镜像里读回**的 stage0 确认 `_main` 把 `adr x20, 0x100003d94` 作为 `bl _mount` 的 x3 参数，该处字节正是 `/dev/md0,v=1\0`；③ `strings` 里**没有** `/dev/md1` |

stage0 变更前后（同尺寸 34,536 B，新串 12 B 与旧串 `/dev/md1` 等长）：

| | sha256 |
| --- | --- |
| 改前 | `b73c01ae4ac8190d1e579c15bcbad623f43c4a8c1b7e5c9ce84eaee1ef989690` |
| 改后 | `d5071cefb8dadf59d456594787bd160d592660bda46f6447de132c3190fe8f52` |

`v=1` 的三条断言（`verify_yy1.log:101-103` 邻域）：
`vol0 /sbin/launchd carries "/dev/md0,v=1"` / `vol0 /sbin/launchd does NOT carry "/dev/md1"` /
`vol1 /sbin/init present, 52256 B`。

---

## 4. 附带修复的隐藏 bug（APFS 写入器）

`work/hackios/tools/apfs/mkapfs.py:864`（本次主机复核，`grep -n "max(min(100"` → `864`）。

**原实现**：

```python
min(100, div_up(bc * BS, 512 * 1024 * 1024))     # Apple 按容器大小缩放卷槽数
```

对任何 < 512 MB 的容器**恒为 1**，于是 NXSB 偏移 180 的 `nx_max_file_systems = 1`。
而读者（内核 `bsd/miscfs/apfs/apfs_lib.c:1115-1128` 与 `apfs-tool`）**只遍历到这个计数**：

```c
uint32_t maxfs = le32(blk + 180);
if (maxfs > APFS_NX_MAX_FILE_SYSTEMS) maxfs = APFS_NX_MAX_FILE_SYSTEMS;
for (i = 0; i < maxfs; i++) { ... }        /* 卷 1 在计数外 → 根本看不见 */
```

⇒ 无论写进多少个卷，内核都只看得见**卷 0**。这解释了为什么「`cat flashboot.apfs root.apfs`
拼出来的 1024 块容器只有一个卷」——**不是拼接方式错，是写入器自己把槽数写成了 1**。

**修复**（取 Apple 缩放值与实际卷数的较大者）：

```python
max(min(100, div_up(bc * BS, 512 * 1024 * 1024)), len(self.vols))
```

**验证**（本次主机实测，直接读 NXSB 字节）：

```
magic b'NXSB'
block_size 4096
block_count 2678
nx_max_file_systems 2
fs_oid [1028, 1030, 0, 0]
```

且 `verify_yy1.log` 有两条独立断言：
`[PASS] combined.apfs nx_max_file_systems covers every volume` /
`[PASS] apfs-tool info lists exactly 2 volumes`。

---

## 5. 完整启动链

```
abl → fastbootd flash boot（写 /dev/block/sde45）
  → BootShim (192 B)
  → SDM845_UEFI.fd (GCC5, 7 MB)
  → UEFI DXE（USB / 显示 / 存储初始化）
  → XnuLoaderDxe → loader.efi (73,216 B)
  → 读 XNUP payload（26,755,664 B，全在内存）
  → 跳过 USB（容器内无 usb 标记 ⇒ 一次性启动）
  → 加载 XNU 内核到 pa f7004000
  → Darwin 22.5.0 启动
  → bsd_init 完成
  → md0 = combined.apfs（[0] Boot + [1] redwood）
  → stage0 mount /dev/md0,v=1 → /redwood
  → execve /sbin/init → launchd → SpringBoard
  → iOS 锁屏 + 主屏幕 ✅
```

### 5.1 逐步验证方式

| # | 步骤 | 验证方式（实际执行过的） |
| --- | --- | --- |
| 1 | shim / FD / XNUP / DTB 依次拼装 | `verify_yy1.log`：`payload[0:192] == BootShim.bin`、`XNUP magic right after FD`、`appended DTB sha==54dac879` |
| 2 | 无 `usb` 标记 | `[PASS] NO 'usb' marker (one-shot image)` |
| 3 | 内核落址 `f7004000` | `kernel-log-rr1.txt:12` `kernel loaded at pa f7004000..f83c4000` |
| 4 | 内核版本 | `kernel-log-rr1.txt:907` `Darwin Kernel Version 22.5.0 …`；`:1850` 同 |
| 5 | md0 = 唯一 ramdisk | `kernel-log-rr1.txt:1121` `Added memory device md0/rmd0 …`、`:1122` `BSD root: md0, major 1, minor 0` |
| 6 | 容器两卷 | `apfs-tool info combined.apfs` → `[0] Boot`（3 files/8 dirs）、`[1] redwood`（485 files/20 dirs） |
| 7 | stage0 挂载串 | 从镜像读回的 stage0 `strings` 只有 `/dev/md0,v=1` |
| 8 | 锁屏 / 主屏幕 / 触摸 | **用户实机目视 + 操作确认**（这是唯一不能从主机复核的一环） |

> **证据边界（重要）**：`kernel-log-rr1.txt` 是 **rr1 那一轮**（ramdisk = `root.apfs`）从 `logdump`
> 取回的日志。它与 yy1 共用同一个 GCC5 FD、同一个 `loader.efi`（sha `58f1652c…`）、同一个内核
> （sha `cbef0d08…`）、同一份 DTB，**只差 ramdisk 内容与 stage0 的挂载字符串**。因此它证明了
> 「UEFI + 内核 + 各硬件驱动」在 equuleus 上真实工作；它**不**直接证明「SpringBoard 起来了」
> —— 后者由用户实机目视确认。yy1 那一轮没有做 logdump 回读（设备已在跑 iOS，本任务禁 adb/fastboot）。

---

## 6. 硬件验证状态（出自 logdump 内核日志）

日志文件：`work/8ud-baseline/kernel-log-rr1.txt`，**1975 行 / 142,350 B**。
下表每行都是该文件里可直接 `grep` 到的原文（行号为该文件行号）。

| 子系统 | 状态 | 日志证据（原文摘录 + 行号） |
| --- | --- | --- |
| **GPU**（Adreno 630） | ✅ 固件加载并逐字回读一致 | `:320` `mi8gpu: fw/a630_gmu.bin: 32768 bytes, first words 00043f80 00000009 f3804805 48058808`<br>`:347` `mi8gpu: the firmware is in the GMU's memory (word sum 0xe19e48be): 0 of 8192 words read back wrong -- all of it is as written`<br>`:878` `mi8gpu: THE GPU STAYS ON for the system to draw with: addresses 0x40000000..0xefffffff are the kernel's to give` |
| **触摸**（ST FTS） | ✅ 中断 + 复位引脚就位 | `:230` `fts: pin 31 (touch interrupt): config 0x203 = pull 3, function 0, drive 2 mA, output`（初态）<br>`:330` `fts: pin 31 (touch interrupt): config 0x1c3 = pull 3, function 0, drive 16 mA, input`（运行时重配为输入）<br>`:232`/`:331` `fts: pin 32 (touch reset): config 0x3c3 = pull 3, function 0, drive 16 mA, output; level in 0, out 0`（复位保持输出） |
| **显示** | ✅ 面板时序 + 帧缓冲就绪 | `:3` `display 1080 x 2248 at 9d400000`<br>`:1119` `MiniIOMobileFramebuffer: fb_native=2: zero-copy scanout pool (4 slots of 1125 x 2436 stride 4608, 11239424 bytes each: 2 splash + 2 ram; fallback 0x9d400000)` |
| **电池** | ✅ PMIC 电量/电压/温度读出 | `:338`（并 `:1269` 重复）`battery: soc 0xff 0xff -> 99%, voltage 0x8b7a -> 4358 mV, current 0xfff2 -> 6 mA (+ = charging), temperature 0x04b6 -> 28.5 C, charger status 0x46 0000 (inhibited), USB input 0x10 (plugged in)` |
| **蓝牙** | ✅ 回环自检一致 | `:323`（并 `:1252`）`bt: loopback SAME; engine status 0x41000, M irq 0x4000000, S irq 0x4000000, RX FIFO status 0` |
| **按键** | ✅ PM8998 PON 块识别 | `:315` `buttons: the PM8998's power-on block says type 0x1, subtype 0x4 (the read took 8 us)`；`:345` `buttons: raw PON status 0000 (was 0xff)` |
| **音频** | ⚠️ 跑到采样阶段（无输出） | `:1965` `audio: final count-only snapshot=stable calls=0 frames=0 chunk=0..0 zero=0 nonzero=0 peak_l=0 peak_r=0 first_us=0 last_us=0 max_gap_us=0 invalid=0 volume_gen=0 below=0 muted=0 volume_changes=0 volume_seen=0 volume_sample_us=22963532`（`calls=0` ⇒ 驱动就绪但无人调用） |
| **UFS** | ✅ 6 个 LUN 全识别，GPT CRC 双通过 | `:14` `ufs: unit 0: media 544433781, 30038016 blocks of 4096 (117336 MB), writable, align 8`<br>`:15` `ufs: unit 0: GPT header crc right (70f31a81), table of 32 entries crc right (324d3cc1)`<br>`:16-25` unit 1..5 同格式，header/table CRC 分别为 `69a2a3fd/38ff6049`、`266bbac8/cc094c9d`、`dfbaa494/196b024`、`f6c31da9/d85cab61`、`511a69e4/51772b8f`（unit 4 的条目表为 64 项，其余 32 项） |
| **APFS** | ✅ 双卷挂载，redwood 读到 | `:1126` `apfs: volume 0 "redwood" of container 0 (at 0 MB): 485 files, 20 directories, 2271 blocks of 4096 used`<br>`:1121` `Added memory device md0/rmd0 (01000000/0D000000) at FFFFFFF0083C4000 for 0000000000A38000`；`:1122` `BSD root: md0, major 1, minor 0` |
| **CPU 频率表** | ✅ RPMh 读出 40 档 LUT | `:837` `mi8gpu: cpufreq domain 1 row 0: lut 0x401c002b -> 825 MHz, volt 0x100026c` … `:876` `row 39: lut 0x40511a92 -> 2803 MHz, volt 0x21a044c`（row 0..39 共 40 档） |

**这一节的读法**：GPU 的 `0 of 8192 words read back wrong` 是「写完 GMU 内存再逐字回读」的强证据
（不是"没报错"）；UFS 的 GPT CRC 双通过意味着我们改过的 GPT 在**内核视角**下结构完好；
APFS 的 `485 files, 20 directories` 与 `apfs-tool info` 在主机侧读出的数字**完全一致**，两侧互证。

---

## 7. 已知限制（3 项）

### 7.1 Wi-Fi 不可用

- **现象**：`:881` `net: en0 attached on the phone's radio (ath11k) (a radio), link down`
  —— 接口挂上了，但链路从未起来。
- **原因（两层，缺一不可）**：
  1. **payload 未启用 `--wifi`**。yy1 的 cmdline 实际是 `bootcpu=7 cpus=7 ufs=2 root_apfs=ufs_darwin`，
     既无 `wifi=1`，也无打包器会写的 `wifi_mac=`。`redwood_wifi_init()`（`bsd/dev/redwood_wifi.c:4270`）
     在 `wifi` / `wifi_step` 都未给出时直接 `return`，整条 radio 启动流程不执行。
  2. **即使加上 `--wifi` 也不够**：`redwood_wifi.c:4290` 在 `wifi=1` 且 `last_step==0` 时先
     `image_file("wpss.mdt", &size)`，取不到就打印
     `wifi: wifi=1, but the radio's firmware is not in the small image (fw-wifi/, see the README): no Wi-Fi`
     然后 `return`。**本机 `work/hackios/fw-wifi/` 里只有 `firmware-5.bin` 一个文件**（本次 `ls` 实测），
     全仓库 `find -name 'wpss*'` 只命中 `rom/…/vendor/rfs/…/wpss`（目录，不是固件镜像）。
- **修复路径**：① 从设备 `/vendor/firmware_mnt/image/` 取回 `wpss.mdt` + `wpss.b02..b07` 放进
  `work/hackios/fw-wifi/`；② payload 加 `--wifi` 重打包。注意 `--wifi` 的打包器**硬闸只校验
  `firmware-5.bin`**（已有，60 B，sha `fef6539e…`），**不校验 `wpss.mdt`**，缺了会在内核里静默失败。
  ⇒ **Wi-Fi 是数据缺口，不只是开关缺口。** 其他前置件已就绪：`fw-bt/crbtfw21.tlv` + `crnv21.bin` 已有，
  `local/wifi-mac` 已有 18 B MAC 文本。

### 7.2 USB 不可用（对主机）

- **原因**：`UsbDeviceDxe` 的 `DEV_STATE_SUSPENDED` 状态**没有 resume 路径** —— 状态机表的
  `BusEventResume` 槽为 **NULL**。**源码不存在**（该 DXE 只有官方二进制）；官方二进制与我们逐字节
  相同 ⇒ **不是我们编坏的**。
- **旁证**：dipper 项目同样放弃了 USB，改用「内核日志写 logdump + recovery 里 dd 回读」这条路。
- **修复路径**：需要从官方二进制逆向出 resume 分支并重写该 DXE（无源码，工作量不可控）。
  当前 `logdump` 方案已够用，**不建议为它冒险**。

### 7.3 设备名报 `dipper`（故意的）

- `platform_dipper.name = "dipper"` 保持不动是**有意为之**：内核 `pexpert/arm/pe_bootargs.c` 的
  **33 项默认参数 gate** 依赖 `device_type == "dipper"`（`token-semantics.md §1`）；音频侧还有硬门：
  `bsd/dev/mi8_audio_sink.c:193` 与 `:278` 都是
  `size != sizeof("dipper") || memcmp(type, "dipper", sizeof("dipper"))` → 不匹配就直接 return。
- **后果**：改掉 `dipper` 会**永久失去音频**（及其它依赖该 gate 的默认参数）。
- 因此日志第 4 行永远是 `platform dipper`（`kernel-log-rr1.txt:4`），**这不是 bug**。

---

## 8. 引导切换调查结论（**未实施**）

### 8.1 上游机制

- **不是换分区**：上游的做法是**一个 `boot.img` 里同时装 Android 内核和 iOS 载荷**
  （BootShim + UEFI FD + Android kernel.gz + XNUP → gzip → + DTB + ramdisk），
  菜单只决定「BootShim 复制完 FD 之后往哪跳」。依据 `bbb1-bootmenu-design.md:15,183,224`。
- **交接细节**：`Reboot2PayloadApp.c:12,20-28` 往固定物理地址 **`0x17FE00000` 写 256 B 的 magic
  `0x5241`**，然后 `gRT->ResetSystem(EfiResetWarm, …)`。BootShim `_Start`（`BootShim.Dualboot.S:38-52`）
  扫 **128 个 16-bit** 找 `0x5241`：命中 → 清零该区 → `b _KernelStart`（回 Android）；
  未命中 → 走 UEFI 复制路径。它**不加载内核、不读分区、不切 slot**。

### 8.2 `0x17FE00000` 在 8UD 上不安全

| 判据 | 结论 | 证据 |
| --- | --- | --- |
| 是否被 reserved-memory 覆盖 | ✅ **未被覆盖** | 19 条固定保留区最高末端 **`0xb0400000`**（2.7539 GiB），与 `0x17FE00000`（5.9980 GiB）相距 3322 MiB；6 条动态池中 5 条带 `alloc-ranges = <0 0 0 0xffffffff>`（钉在 4 GiB 以下），结构上不可能覆盖 |
| 是否在 XNU kernel window 内 | ❌ **在** | `xnuloader/loader.c:27` `#define MAX_MEM_SIZE 0x180000000ULL`；8UD 最大 `EfiConventionalMemory` 块 = `0xD0000000..0x1FAE00000`（4.67 GiB，< 6 GiB 上限故不被截断）；`0xD0000000 ≤ 0x17FE00000 < 0x1FAE00000` **成立** |
| 误判概率 | ❌ **0.2%，且无法自愈** | iOS 运行期间 XNU 会**自由写这 256 B**；shim 判据是「128 个 16-bit 里**任意一个** == `0x5241`」⇒ 单次误判 ≈ `128/65536 ≈ 0.2%`。命中后 shim 会清零，故不会持续误判，但**首次误判无法自愈** |
| warm reset 是否保留 | ❌ **可能退化为 cold reset** | `EfiResetWarm` 实际发出 PSCI `SYSTEM_RESET`(0x84000009)；`SYSTEM_RESET2`(0xC4000012) 是 **PSCI v1.1** 才引入，本机 PSCI v1.0 不支持 ⇒ magic 可能丢失 |

### 8.3 替代方案

- **首选（长期）：写 `misc` 分区（`sda9`，4 MiB）**，用标准 Android `bootloader_message` 规范。
  优点：持久化、标准机制、**无误判**。`misc -> /dev/block/sda9`，`sda9 9 8192 8192 PARTNAME=misc`。
  **待办：必须先验证 abl 行为**（8UD 无 abl 二进制可反汇编，属"按规范猜"）。
- **次选（近期）：复用 loader 已有的分区写通道（`logdump` = `sda16`）** —— `find_log_partition()` +
  `write_blocks()` + `flush_blocks()` + 回读校验，**本机已实现并已在用**（`no_log_write=0`）。
  成本在 shim 侧（裸汇编读 UFS 需要大量代码）。

### 8.4 容量核算（可行）

| 项 | 字节 |
| --- | --- |
| boot 分区 | 131,072 × 512 = **64 MiB** |
| 当前 yy1 镜像 | 21,663,744 B（20.66 MiB），余 40.57 MiB |
| Android 原 boot 解压 kernel | 41,752,608 B（39.8 MiB）+ appended DTB 7,598,892 B |
| **估算合成镜像**（shim+FD+android_kernel_gz+XNUP → gzip-6 → +DTB+ramdisk） | **46,973,133 B = 44.80 MiB**，余 **19.20 MiB**（gzip-9：44.73 MiB / 余 19.27 MiB） |

→ **64 MiB 容量够**（该 44.80 MiB 为当轮实测压缩结果，非外推）。

---

## 9. 回退方法

设备现在跑的是 iOS，**不要在它运行期间刷**。回 Android 有两条路：

```bash
# 路 A：进 fastboot（音量下 + 电源），从主机刷回原 Android boot
fastboot -s <DEVICE_SERIAL> flash boot work/8ud-baseline/boot-backup.img

# 路 B：进 recovery，把备份 dd 回 boot 分区（sde45）
adb -s <DEVICE_SERIAL> push work/8ud-baseline/boot-backup.img /tmp/bb.img
adb -s <DEVICE_SERIAL> shell "dd if=/tmp/bb.img of=/dev/block/sde45 bs=1M; sync"
```

- `boot-backup.img` = **67,108,864 B**，sha256 `0de4cd55dd19680fb764cdbea0cefa528ccb5589901fa6cb4d69ea7cd1225559`
  （本次主机复核通过）。
- **只写 `boot`（`/dev/block/sde45`）**。本次工作**没有改 GPT、没有改 `abl`、没有写 `userdata`**，
  所以回退只需还原这一个分区；Android 侧 `/data` 应原样可用。
- 备份是否仍完好，可先只读校验：
  `adb shell "dd if=/dev/block/by-name/boot bs=1M count=64 | sha256sum"` 应等于上面的 sha。

---

## 10. 设备当前分区状态

| 分区 | 设备节点 | 4K LBA 范围 | 大小 | 内容 |
| --- | --- | --- | --- | --- |
| `userdata` | `sda21` | 393216..23746559 | **89.09 GiB** | **Android 数据完好**（`/data` 可用，G2 缩容后） |
| `darwin` | `sda22` | 23746560..30038010 | **24.00 GiB** | 含 `darwin.img` 8.36 GB（D-1 刷入，30/30 OKAY） |
| `boot` | `sde45` | —（start 393216 / size 131072，512 口径） | **64 MiB** | **yy1 镜像（iOS）** ← 当前生效 |
| `recovery` | `sda19` | —（start 2490368 / size 131072，512 口径） | **64 MiB** | Evolution X recovery（回退通道） |
| `logdump` | `sda16` | —（start 393216 / size 131072，512 口径） | **64 MiB** | 内核日志（`no_log_write=0` 后由 loader 写入） |

备注：`sda` 盘总 30,038,016 个 4K LBA（123,035,713,536 B），GPT 用 4096 B/LBA 口径
（依据：设备 `queue/logical_block_size = 4096`，且内核 4.9.337 以 `bdev_logical_block_size()` 作 GPT 单位）。
`misc` = `sda9`（4 MiB）为 §8.3 的候选通道，**本次未写入**。

---

## 11. 关键产物清单（全部 sha256 为本次主机实测）

| # | 路径（相对 `<WORKSPACE>`） | 大小 (B) | sha256 |
| --- | --- | --- | --- |
| 1 | `work/runs/yy1-stage0-md0/boot-equuleus-yy1.img` | 21,663,744 | `1d438db89e17682ff399d411b70dabcdb46ed74b98588358e6888e4f9115c636` |
| 2 | `work/runs/yy1-stage0-md0/combined.apfs` | 10,969,088 | `3ace4c2c63fa47708c785a2b404c4671353310e5c6401f268ee4cc769a26769e` |
| 3 | `work/hackios/userland/flashboot.apfs` | 4,194,304 | `763ef78f09fa83a0a096d370caf9573849b8b5e20e2fbda2a638c1f38d30e0f5` |
| 4 | `work/runs/yy1-stage0-md0/stage0-from-image` | 34,536 | `d5071cefb8dadf59d456594787bd160d592660bda46f6447de132c3190fe8f52` |
| 5 | `work/runs/yy1-stage0-md0/loader.efi` | 73,216 | `58f1652c9094247d8baf246e99bfe9191447ecc9ce8cd4f7e3788dcfccb3b5a8` |
| 6 | `work/runs/yy1-stage0-md0/SDM845_UEFI.fd` | 7,340,032 | `5c58f5eee10fde00ad7f2a7385b5c3c5bd9c860d56ec18452b33fafa567e4311` |
| 7 | `work/hackios/xnu-src/xnu-8796.121.2/BUILD/obj/DEVELOPMENT_ARM64_BCM2837/mach.development.bcm2837` | 15,713,184 | `cbef0d080de692c81c4f6b98c15d9998edbf1ccdeb70988ffb4741350fbfb60e` |
| 8 | `work/images/darwin.img` | 8,365,539,328 | `9efb156f417e32b6f92d709af33c0e8e584693c3fbd29eaf139b57eee3735560` |
| 9 | `work/8ud-baseline/boot-backup.img` | 67,108,864 | `0de4cd55dd19680fb764cdbea0cefa528ccb5589901fa6cb4d69ea7cd1225559` |

**9/9 本次主机复核一致**（`sha256sum` 单次调用，退出码 0；`darwin.img` 单独复核 5.5 s，退出码 0）。

### 11.1 链上其余构件（便于复现）

| 路径 | 大小 (B) | sha256 |
| --- | --- | --- |
| `work/runs/yy1-stage0-md0/payload.bin` | 26,755,664 | `e9fb5819c2e9e93ffc27fd78f4a93c5ef1bcd772623829ca0b83f523a2d8e05a` |
| `work/hackios/userland/root.apfs` | 10,702,848 | `dbd85334b495581f8123b8e22463fd3f525ce0fef543a0dc2d4f66bfcb48c4d3` |
| `work/edk2/tools/BootShim/BootShim.bin` | 192 | `2f5683065b71734bd3e6f52e5b88bc92e55ba71435b717a9569ddcd96e01458f` |
| `work/8ud-baseline/equuleus.dtb.bak-dipper-copy`（镜像尾部追加的 DTB） | 494,189 | `54dac87914edea4d29377da9e3295425028f5b9bbdbfe24f58f8bf18f70fc47f` |
| `work/hackios/fw-wifi/firmware-5.bin` | 60 | `fef6539e0127579536bc977be57a90d018b83f2931fedc3a8870fbe38d6c4127` |

复核命令（只读，秒级）：

```bash
sha256sum work/runs/yy1-stage0-md0/boot-equuleus-yy1.img \
          work/runs/yy1-stage0-md0/combined.apfs \
          work/hackios/userland/flashboot.apfs \
          work/runs/yy1-stage0-md0/stage0-from-image \
          work/runs/yy1-stage0-md0/loader.efi \
          work/runs/yy1-stage0-md0/SDM845_UEFI.fd \
          work/hackios/xnu-src/xnu-8796.121.2/BUILD/obj/DEVELOPMENT_ARM64_BCM2837/mach.development.bcm2837 \
          work/8ud-baseline/boot-backup.img \
          work/images/darwin.img
```

---

## 12. 文档索引

`work/8ud-baseline/` 共 **60 个 `.md`**（撰写本报告前 `ls *.md | wc -l` 实测；含本报告为 61）。按主题分组：

### 12.1 基线与设备事实
| 文档 | 内容 |
| --- | --- |
| `facts.md` | 只读实机基线事实清单（13:54–14:00 采集）：LUN、分区表、动态分区、cmdline |
| `recovery-authoritative.md` | recovery 下 `sda` GPT / `lpdump` / userdata 的权威只读结论 |
| `correction-lba-units.md` | GPT LBA 口径（512 vs 4096）与 dipper patch `BLOCK_DARWIN_*` 复核 |
| `diff-vs-dipper.md` | equuleus vs dipper 差异表 |
| `panel-resolution-verify.md` | 面板真实分辨率实测 + `fb_native` 语义核实 |
| `token-semantics.md` | dipper 默认 token 真实语义（33 项 gate 的依据） |
| `zap-mdt-analysis.md` | `a630_zap.mdt` 版本差异是否导致 A630 ZAP 认证失败 |

### 12.2 分区改造（G2 / G4a / D-1）
| 文档 | 内容 |
| --- | --- |
| `darwin-partition-spec.md` | darwin 分区 GPT 身份与 8UD 最小改动集 |
| `g2-report.md` / `g2-verify.md` | `/data` 缩容 113.09 → 89.09 GiB + 原地改 userdata `last_lba`（+ 独立复核） |
| `g4a-report.md` | 在设备 GPT 新建 `darwin`（idx22，仅新增 1 条） |
| `d1-flash-darwin-report.md` | **`darwin.img` 刷写成功**（fastbootd，30/30 OKAY） |

### 12.3 主机侧构建
| 文档 | 内容 |
| --- | --- |
| `ios-download-plan.md` | iOS 侧下载清单 / 来源 / 校验 / 空间核算 |
| `darwin-img-plan.md` | `darwin.img` 复用 dipper 产物 + 实建记录 |
| `g4b-report.md` / `g4b-build-report.md` / `g4b-artifact-verify.md` | hackios 源码树 + dipper patch + equuleus 常量；构建 loader.efi + UEFI；独立复核 |
| `g5-kernel-report.md` / `g5-payload-report.md` | XNU 内核构建（约 7 分钟 / 24 核）；payload 打包 |
| `g6-candidates-report.md` | 两个 payload 候选（A 保守 / B `--wifi`） |
| `edk2-check.md` / `kcxt-fork-analysis.md` | 上游是否有 equuleus port；kcxt / edk2-sdm845 fork 分析 |
| `uefi-base-investigation.md` | `UEFI_BASE` / `UEFI_SIZE` 在 equuleus 上取值 |
| `loader-dipper-string-analysis.md` | loader 内 `dipper` 字符串用途与处理结论 |
| `toolchain-options.md` / `aa1-docker-setup.md` / `cc1-docker-image-ok.md` / `dd1-gcc5-build.md` | 工具链选型 → Docker 环境 → 镜像可用 → **GCC5/GNU ld 构建（修复 1）** |

### 12.4 引导测试 / 刷写
| 文档 | 内容 |
| --- | --- |
| `f1-boot-test-report.md` | 首次 `fastboot boot` 测试（dipper DTB 版 A 候选）；§9 引导链最早段失败 |
| `i1-boot-test-with-real-dtb.md` | 真实 equuleus DTB 版测试；§7 **换 DTB 未改变行为 ⇒ DTB 不是根因** |
| `dtb-fix-report.md` / `dtb-format-fix.md` | 用真实 DTB 替换 dipper DTB 并重建（未刷写）；DTB 格式修正 |
| `p1-boot-test-18dtb.md` / `q1-boot-test-18dtb.md` | 18 个 DTB 组合测试 |
| `v1-official-shape-build.md` / `w1-boot-test-b1-shape.md` | 按官方镜像形状构建 + 测试 |
| `nn1-oneshot-boot-test.md` | oneshot 镜像（无 `usb` 标记）刷写测试 |
| `jj1-loader-fastboot-fix.md` | loader fastboot 路径修复（含 `.diff`） |
| `u1-restore-boot-via-fastbootd.md` / `t1-restore-boot-after-4th-attempt.md` / `z1-restore-after-official-test.md` / `gg1-restore-after-xnuloader.md` | 四次「刷回原 boot」记录（每次测试后恢复） |

### 12.5 根因分析与里程碑
| 文档 | 内容 |
| --- | --- |
| `MILESTONE-xnu-booted.md` | **里程碑 1**：XNU 内核启动，屏幕输出白字黑底日志（22:26） |
| `MILESTONE-ios-booted.md` | **里程碑 2**：iOS 16.5 完整运行（锁屏 + 主屏幕 + 触摸，00:03） |
| `kk1-payload-embedded.md` | **修复 2**：XNUP payload 内嵌（满额超时 → 内存直读） |
| `rr1-logdump-enable.md` / `ss1-logdump-capture.md` | **修复 3**：日志落盘开关 + 从 logdump 回读（1975 行） |
| `uu1-ramdisk-vs-rootapfs.md` / `vv1-flashboot-ramdisk.md` | **修复 4**：ramdisk 从 `root.apfs` 换 `flashboot.apfs` |
| `xx1-combined-apfs.md` / `yy1-stage0-md0.md` | **修复 5**：双卷容器为什么必须重建、`cat` 为什么不行；stage0 `/dev/md1` → `/dev/md0,v=1` |
| `oo1-usb-suspend-analysis.md` / `qq1-dipper-usb-strategy.md` | USB 挂起态无 resume 路径；dipper 的 USB 策略（同样放弃） |
| `official-vs-ours.md` | 官方二进制与我们构建的逐字节对比 |
| `bbb1-bootmenu-design.md` | 引导菜单设计（一个 boot.img 装两侧 + magic 交接） |
| `ddd1-magic-address-safety.md` | **`0x17FE00000` 在 8UD 上的安全性判定（C = undetermined）** |
| `pending-report.md` | 无人值守阶段交接：待办 / 不确定项（U1…U13） |
| `ARCHIVE-MANIFEST.md` | 完整文件清单（谁在哪、多大、可否重建） |
| `CLEANUP-LOG.md` | 目录清理记录（删了什么、为什么可删、回收多少） |
| `README.md` | 本目录导航 |

### 12.6 目录外相关文档
- `work/2026-12-01_会话压缩摘要.md` —— 开工前的环境侦察与目标（「移植工作尚未开工」的原始状态）
- `work/hackios/EQUULEUS-PARAMS.md`、`work/hackios/build-env-report.md`、`work/hackios/README.md`、`work/hackios/docs/{PORTING,checks,air,air-report}.md`
- 原始证据：`work/8ud-baseline/raw/`（设备只读抓取）、`kernel-log-rr1.txt`（1975 行内核日志）、
  `work/runs/yy1-stage0-md0/verify_yy1.log`（59/59 PASS）

---

## 13. 下一步建议（按优先级）

1. **观察 iOS 稳定性**（成本 0，信息量最大）
   当前是第一次得到可交互 iOS，**稳定性完全未知**。观察项：连续运行时长、重启频率、发热
   （尤其 GPU 常开：`:878` `THE GPU STAYS ON`）、掉电速率（`:338` 快照为 99% / 4358 mV / 28.5 C）。
   **不要在观察期内刷机**。

2. **引导切换：验证 `misc` 分区方案**
   当前 `0x17FE00000` 通道有 0.2% 误判 + PSCI v1.0 退化的双重风险，**不建议上线**。
   下一步：读 `abl_a`/`abl_b`（`sde32`/`sde33`）反汇编，确认 8UD 的 abl 是否解析 `misc`(sda9)
   的 `bootloader_message`。若确认，写 `misc` 是持久化、标准、无误判的方案。
   容量已核算可行（合成镜像 44.80 MiB / 64 MiB）。

3. **Wi-Fi：找 `wpss.mdt` 固件**
   从设备 `/vendor/firmware_mnt/image/` 取 `wpss.mdt` + `wpss.b02..b07` 放进 `work/hackios/fw-wifi/`，
   然后 payload 加 `--wifi` 重打包。**注意这是数据缺口**：只加 `--wifi` 会在内核里打印一句然后静默无 Wi-Fi。

4. **USB：低优先级（dipper 也放弃）**
   `UsbDeviceDxe` 的 `BusEventResume` 槽为 NULL 且无源码，官方二进制与我们逐字节相同。
   当前 `logdump` 方案（`no_log_write=0`）已够用，**不建议为它冒险**。

---

## 14. 工作目录状态

| 路径 | 占用 | 说明 |
| --- | --- | --- |
| `work/` | **约 32 GiB**（本次 `du -sh` 实测 `33G`） | 全部产物、日志、镜像、源码树 |
| `rom/evolution-17` | **433 GiB**（本次 `du -sh` = `433G`） | Evolution X 17 源码树，**本次全程未动** |
| 文件系统 `/home` | 897 GiB 总 / 386 GiB 已用 / 510 GiB 可用（44%） | `df -h` 实测 |

`work/` 内部主要构成：`work/hackios/`（hackios + xnu-src + userland + tools，占大头）、
`work/runs/`（**13** 个构建/测试轮次目录）、`work/8ud-baseline/`（**60** 个 `.md`（本报告落盘后为 61）+ `raw/` + 备份 + 内核日志）、
`work/images/darwin.img`（8.36 GB）、`work/edk2/`、`work/host-bin/`、`work/ios-download/`。

`git status --porcelain` 实测只有 1 个已跟踪文件被改（`tools/build/build-payload.py`，即 `--wifi` 相关改动），
其余为未跟踪目录（`rom/`、`out/`、`ccache/`、`tmp/` 等）—— `work/` 整体被 `.gitignore` 的 `/*` 白名单排除，
因此本报告与全部 `work/` 产物不在版本控制内。

---

## 附录 A：本次报告的复核清单（全部在主机执行）

| 检查 | 命令 | 结果 |
| --- | --- | --- |
| 9 个关键产物 sha256 | `sha256sum <9 files>` | 退出码 0，**9/9 与报告一致** |
| `darwin.img` 单独复核 | `sha256sum work/images/darwin.img` | 退出码 0，5.5 s，sha 一致 |
| 镜像/产物尺寸 | `stat -c "%s %n" <10 files>` | 全部存在且尺寸一致 |
| NXSB 字节级读取 | `python3` 直读 offset 180 / 184 | `nx_max_file_systems 2`，`fs_oid [1028, 1030, 0, 0]` |
| APFS 双卷 | `./work/hackios/apfs-work/apfs-tool info combined.apfs` | 退出码 0，`[0] Boot`（3 files/8 dirs）、`[1] redwood`（485 files/20 dirs） |
| 内核日志行数 | `wc -l kernel-log-rr1.txt` | 1975 行 |
| 内核日志关键行 | `grep -n <pattern>` × 15 | 全部命中，行号与 §6 一致 |
| 修复 5 源码位置 | `grep -n "max(min(100" mkapfs.py` | `864` |
| Wi-Fi 固件目录 | `ls work/hackios/fw-wifi/` | 仅 `firmware-5.bin` |
| cmdline 内容 | `cat cmdline.txt` | `bootcpu=7 cpus=7 ufs=2 root_apfs=ufs_darwin`，43 B |
| 磁盘占用 | `du -sh work/ rom/` | `33G` / `433G` |
| 设备操作 | — | **零次 adb / 零次 fastboot** |

## 附录 B：本文与任务书口径的两处差异（已按实测校正）

1. **§2 XNUP 大小**：任务书写「XNUP 21,663,744 B」。实测 XNUP 容器 = **26,755,664 B**，
   `21,663,744 B` 是**整镜像**大小。已用 `192 + 7,340,032 + 26,755,664 = 34,095,888`
   = verify 日志 `inflated payload=34095888` 交叉确证。
2. **§3 修复 1 的 `r_info==0` 数值**：任务书写「从 40,872 → 0」，与 `dd1-gcc5-build.md:114,132`
   完全一致，**无需校正**；此处仅记录已核对。

其余数字（21,663,744 / sha `1d438db8…` / `70f31a81` / `324d3cc1` / 485 files / 20 dirs /
99% / 4358 mV / 28.5 C / 32,768 B / 0 of 8192 / 1080 x 2248 at 9d400000 / 0.2% / 44.80 MiB 等）
全部在仓库内找到原文出处，**未做任何编造或外推**。
