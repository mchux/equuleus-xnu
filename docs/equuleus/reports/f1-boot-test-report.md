# F 任务（第 2 项）：首次引导测试报告 —— `fastboot boot` / 临时引导候选 A

- 执行时间：2026-12-01 17:44 – 18:12 CST（主机时钟）
- 设备：`<DEVICE_SERIAL>`（equuleus / MI 8 Pro，`product:equuleus`）
- 结论一句话：**引导链在 BootShim/UEFI 最早段即失败（USB 全程零枚举），未到 UEFI、未到 xnuloader、未跑 iOS。`boot` 分区已按字节恢复为原样（sha256 双向一致），设备已回 Android（`boot_completed=1`）。**

> **写入声明**：本次**唯一被写过的分区是 `boot`（`/dev/block/sde45`）**，且已用恢复前导出的全量备份按字节写回，写回后全量读回 sha256 与备份**完全相同**（`0de4cd55…1225559`）。`darwin` 及其它任何分区**未被本次任务写入**；未使用 `erase` / `-w` / `set_active` / `sgdisk` / 格式化。

---

## 1. F-0：选用镜像（未发任何设备命令时确定）

| 项 | 值 |
|---|---|
| 路径 | `<WORKSPACE>/work/runs/g6-a-conservative/boot-equuleus.img` |
| 大小 | **6,567,936 B** |
| sha256 | **`8f34e2f7dcc99dd8bb9d4999edf7b4a301d9a1a5f86e7d7892de82b6702b18aa`** |
| 与 `work/edk2/boot-equuleus.img` | **sha256 完全相同**（同一字节，即"无 payload 版"） |
| 格式 | `file` → `Android bootimg, kernel (0x10000000), ramdisk (0x10000000), page size: 2048`；`unpack_bootimg` → `boot magic: ANDROID!`、`header version: 1`、`kernel_size: 6563133`、`ramdisk size: 1`（占位空 ramdisk）、`os version 9.0.0 / patch 2020-09`、`cmdline 空`、`page size 2048` |

选择依据：候选 A 目录里 `boot-equuleus.img` 是唯一能被 `unpack_bootimg` 解析的 bootimg（kernel 段非零），因此直接选它；它与 `work/edk2/boot-equuleus.img` 同 sha，按任务预案等价于"无 payload 版"。

镜像内层结构（主机侧解析，供诊断用）：

| 层 | 内容 | 大小 |
|---|---|---|
| kernel 段 | gzip 流 | 6,563,133 B（含尾部 appended FDT） |
| → 解压 | `BootShim`（192 B，内含 `EDK2-MSM` 标记与 `0xCE000000` / `0x00700000` 常量）+ `FVMAIN_COMPACT.Fv` | 7,340,296 B |
| → FD 段 | 7,340,032 B = **0x700000**（正好等于 `UEFI_SIZE`） | — |
| → FD 之后 | 72 B `XNUP` 容器：`XNUP@\0\0\0 usb` + size `0x04000000`，**无实际 payload 条目** | 72 B |
| gzip 流之后（仍在 kernel 段内） | appended DTB，magic `d00dfeed` | 496,944 B |
| ramdisk 段 | 1 B 占位 | 1 B |
| AVB footer | **无**（`AVBf` 不在文件尾） | — |

判读：该镜像只含 **UEFI + 一个 "usb" 占位容器**，不含 `payload.bin`（`grep` 全镜像无 `XNUP` 以外的 payload 结构，decompressed FD 内 `payload` 字符串命中 0）。按 `docs/install/STARTUP.md` §3，这正是**第一级**引导镜像：意图是 UEFI 起来后以 `xnuloader` 身份重新枚举，再由主机 `stage flashboot.apfs` + `stage payload.bin` + `oem run`。

---

## 2. 三次 fastboot 实现的失败证据（全部真实输出）

### 2.1 abl bootloader（`18d1:d00d`）下 `fastboot boot` —— 传输失败

```
$ adb -s <DEVICE_SERIAL> reboot bootloader           # ADB_REBOOT_EXIT=0
$ sleep 40
$ fastboot devices
<DEVICE_SERIAL>	 fastboot
$ lsusb → Bus 001 Device 035: ID 18d1:d00d Google Inc. Xiaomi Mi/Redmi 2 (fastboot)
$ timeout 240 fastboot -s <DEVICE_SERIAL> boot work/runs/g6-a-conservative/boot-equuleus.img
Sending 'boot.img' (6414 KB)                       FAILED (Write to device failed (No such file or directory))
fastboot: error: Command failed
F2_EXIT=1        elapsed=0s
```
- 连 **6 MB** 都传不动；设备随即从 USB 消失。
- 后续 `t+30/60/120/180/360s` 探测：`fastboot`/`adb`/`lsusb` 全空；直到 **t+300s** 设备以 **`<DEVICE_SERIAL> fastbootd`（`18d1:4ee0`）** 重新枚举。
- 与已知 abl 症状同源：本任务前序实测 abl 上 `fastboot getvar` 挂死、`fastboot flash darwin` 报 `partition size: 0`。

### 2.2 fastbootd（`18d1:4ee0`）下 `fastboot boot` —— 命令未实现

```
$ fastboot devices
<DEVICE_SERIAL>	 fastbootd            (18d1:4ee0)
$ timeout 120 fastboot -s <DEVICE_SERIAL> boot work/runs/g6-a-conservative/boot-equuleus.img
Sending 'boot.img' (6414 KB)                       OKAY [  0.157s]
Booting                                            FAILED (remote: 'Unrecognized command boot')
fastboot: error: Command failed
G1_EXIT=1
$ timeout 30 fastboot -s <DEVICE_SERIAL> getvar partition-size:boot
partition-size:boot: 0x4000000
Finished. Total time: 0.006s     (EXIT=0)
```
判读：`Sending OKAY` ⇒ **USB 链路与镜像完整性没问题**（6.4 MB 已进设备）；失败点是 **fastbootd 未实现 `boot` 子命令**。`getvar` 在 fastbootd 下正常（与 abl 相反）。

### 2.3 abl `fastboot flash` —— 分区大小读不出（继承证据）

前序实测：abl 上 `fastboot flash darwin` 报 `partition size: 0`。与 2.1 同根：**abl 的 fastboot 协议实现与 `fastboot 37.0.0` 不兼容**（getvar 挂死 / flash 尺寸为 0 / boot 传 6 MB 即断）。
→ 结论：**任何命令都不再发给 abl bootloader**；本次之后未向 abl 发送过 `boot`/`flash`/`getvar`/`erase`。

---

## 3. fastbootd 下 `flash boot`（唯一可行路径）与引导时间线

### 3.1 备份门禁（先备份后写，已通过）

```
$ adb -s <DEVICE_SERIAL> shell id                 → uid=0(root)
$ ls -l /dev/block/by-name/boot            → /dev/block/by-name/boot -> /dev/block/sde45
$ blockdev --getsize64 …                   → 67108864
$ dd if=/dev/block/sde45 of=/tmp/boot-backup.img bs=1M
64+0 records in / 64+0 records out / 67108864 bytes copied
0de4cd55dd19680fb764cdbea0cefa528ccb5589901fa6cb4d69ea7cd1225559  /tmp/boot-backup.img
$ adb pull /tmp/boot-backup.img work/8ud-baseline/boot-backup.img
1 file pulled (67108864 bytes)
$ sha256sum work/8ud-baseline/boot-backup.img
0de4cd55dd19680fb764cdbea0cefa528ccb5589901fa6cb4d69ea7cd1225559  🟢 主机侧 == 设备侧
```
原 `boot` 内容确认（`unpack_bootimg`）：`ANDROID!` v1、kernel 22,761,453 B、ramdisk 1,802,539 B、**page size 4096**、`os version 17.0.0 / 2026-11`、含长 `cmdline`、**文件尾有 `AVBf` footer**。

### 3.2 写入

```
$ adb -s <DEVICE_SERIAL> reboot fastboot   → fastbootd 重新枚举（18d1:4ee0, Device 039）
$ timeout 120 fastboot -s <DEVICE_SERIAL> flash boot work/runs/g6-a-conservative/boot-equuleus.img
Sending 'boot' (6414 KB)                           OKAY [  0.158s]
Writing 'boot'                                     OKAY [  0.039s]
Finished. Total time: 0.213s
FLASH_EXIT=0
$ fastboot -s <DEVICE_SERIAL> getvar partition-size:boot
partition-size:boot: 0x4000000      # 64 MiB，与备份一致
```
（无 avb warning 输出；该 abl/fastbootd 未做 AVB 校验拦截写入。）

### 3.3 引导探测时间线（每点 ≤2 分钟返回）

起点：`fastboot -s <DEVICE_SERIAL> reboot` → `REBOOT_EXIT=0`。

| t | adb devices | fastboot devices | lsusb (18d1/2717/05c6) |
|---|---|---|---|
| +15 s | 空 | 空 | 空 |
| +30 s | 空 | 空 | 空 |
| +45 s | 空 | 空 | 空 |
| +60 s | 空 | 空 | 空 |
| +90 s | 空 | 空 | 空 |
| +120 s | 空 | 空 | 空 |
| +150 s | 空 | 空 | 空 |
| +180 s | 空 | 空 | 空 |
| +210 s | 空 | 空 | 空 |
| +240 s | 空 | 空 | 空 |
| +300 s | 空 | 空 | 空 |

**`xnuloader` 从未出现**；`adb`、`fastboot`、`lsusb` 三路在 5 分钟内**全部为零**（`lsusb` 全表仍能看到主机其它 8 个 USB 设备，排除主机 USB 子系统故障）。

### 3.4 用户屏幕回报（已获得）

- **卡小米 logo 超过 2 分钟，随后一直停住**（无 UEFI 文字菜单/图形界面，无 "any key to shutdown"）。用户随后手动长按电源关机。
- 关机后按键进了 **abl 米兔 fastboot**（17:59:20 起 `18d1:d00d`，Device 040），再由用户操作进入 **recovery**（18:02:20 `<DEVICE_SERIAL> recovery`，`18d1:d001`，Device 041）。

判读：米 logo 出现 ⇒ **abl 已把 `boot` 分区镜像加载并跳转（BootShim 被取到执行地址）**；随后卡死且 USB 零枚举 ⇒ **BootShim 之后 UEFI 未运行到 USB 初始化**（连 UEFI 的 PCIe/USB controller 初始化都没跑到）。

---

## 4. 恢复 boot 分区（已完成，门禁全部通过）

```
$ adb -s <DEVICE_SERIAL> shell 'ls -l /dev/block/by-name/boot; dd if=/dev/block/sde45 bs=1M count=1 | sha256sum'
/dev/block/by-name/boot -> /dev/block/sde45
829ec1181208afd62524a59cd3fea9c9035d795e19bb2074f76dd501ec462f1f  -    # 被污染的现状（前 1 MiB，含 UEFI 镜像）
$ adb -s <DEVICE_SERIAL> push work/8ud-baseline/boot-backup.img /tmp/boot-backup.img
1 file pushed (67108864 bytes in 0.159s)
$ adb -s <DEVICE_SERIAL> shell 'sha256sum /tmp/boot-backup.img; ls -l /tmp/boot-backup.img'
0de4cd55dd19680fb764cdbea0cefa528ccb5589901fa6cb4d69ea7cd1225559  /tmp/boot-backup.img   🟢
-rw-rw-rw- 1 root root 67108864 /tmp/boot-backup.img
$ adb -s <DEVICE_SERIAL> shell 'dd if=/tmp/boot-backup.img of=/dev/block/sde45 bs=1M; sync; echo DD_EXIT=$?'
64+0 records in / 64+0 records out / 67108864 bytes copied (0.057 s)
DD_EXIT=0
$ adb -s <DEVICE_SERIAL> shell 'dd if=/dev/block/sde45 bs=1M count=64 2>/dev/null | sha256sum'
0de4cd55dd19680fb764cdbea0cefa528ccb5589901fa6cb4d69ea7cd1225559  -                  🟢 读回 == 备份
```

三段 sha256 对照：

| 阶段 | sha256 |
|---|---|
| 备份（设备侧 dd 出） | `0de4cd55dd19680fb764cdbea0cefa528ccb5589901fa6cb4d69ea7cd1225559` |
| push 后（设备侧 `/tmp`） | `0de4cd55…1225559` ✔ |
| 写回后全量读回（`sde45` 64 MiB） | `0de4cd55…1225559` ✔ |
| 主机持久备份 `work/8ud-baseline/boot-backup.img` | `0de4cd55…1225559` ✔（67,108,864 B） |

**恢复成功。** 持久备份路径：`work/8ud-baseline/boot-backup.img`（67,108,864 B，`0de4cd55…1225559`）。

---

## 5. 回 Android 健康检查（已通过）

```
$ adb -s <DEVICE_SERIAL> reboot      → REBOOT_EXIT=0
$ sleep 120
$ adb devices -l
<DEVICE_SERIAL>  device usb:1-7 product:equuleus model:MI_8_Pro device:equuleus transport_id:9
$ adb -s <DEVICE_SERIAL> shell 'getprop sys.boot_completed; getprop ro.build.version.release'
1
17
$ adb -s <DEVICE_SERIAL> shell 'cat /sys/block/sda/sda21/size; cat /sys/block/sda/sda22/size; df -h /data'
186826752
50331608
Filesystem      Size  Used Avail Use% Mounted on
/dev/block/sda21  87G  1.6G   81G   3% /data/user/0
/dev/block/sda21 on /data type ext4 (rw,...)
```

| 检查项 | 期望 | 实测 | 结果 |
|---|---|---|---|
| `sys.boot_completed` | 1 | 1 | ✔ |
| `ro.build.version.release` | 17 | 17 | ✔ |
| `sda21` size | 186826752 | 186826752 | ✔ |
| `sda22` size | 50331608 | 50331608 | ✔ |
| `/data` | ≈87G | 87G（1.6G 已用） | ✔ |
| `boot` 分区 | 恢复原样 | sha 读回一致 | ✔ |
| `darwin` 分区 | 未改动 | 本次未发出任何 darwin 写命令 | ✔（未重读全量，见风险） |

---

## 6. 引导失败诊断（供后续排查）

### 已排除
1. **镜像传输/写入完整性**：`flash boot` → `Sending OKAY [0.158s]` + `Writing OKAY [0.039s]`；`getvar partition-size:boot = 0x4000000`（64 MiB，镜像 6.5 MB 完全放得下）。
2. **boot.img 格式**：`ANDROID!` v1，`unpack_bootimg` 正常解析；kernel 段非零、gzip 可解、FD 段 7,340,032 B 完整、appended DTB magic 正确。
3. **主机 USB 子系统**：失败期间 `lsusb` 仍列出主机其它 8 个设备。
4. **A/B slot 目标语义**：恢复后实测 `adb shell 'ls -l /dev/block/by-name/' | grep -E ' boot| darwin'` → `boot -> /dev/block/sde45`、`darwin -> /dev/block/sda22`；`getprop ro.boot.slot_suffix` 空、`getprop ro.build.ab_update` = `false` ⇒ **本机非 A/B**，不存在 `boot_a`/`boot_b` 双槽歧义，写 `boot` 即写唯一槽。

### 仍可能（按可疑度排序，各附"如何缩小范围"）

1. **（最可疑）BootShim 的 `UEFI_BASE=0xCE000000` / `UEFI_SIZE=0x00700000` 这两个从 dipper 继承的加载地址不适用于 equuleus**
   证据：shim 二进制（192 B）内嵌 `0xCE000000` 与 `0x00700000` 常量；`work/hackios/build-env-report.md:116` 记录构建参数 `-DUEFI_BASE=0xCE000000 -DUEFI_SIZE=0x00700000 -DPAYLOAD_BASE=0xF0000000`；FD 实际长度正好 `0x700000`。
   → **缩小范围**：读 `work/hackios/tools/BootShim/Makefile` + shim 源码里 `UEFI_BASE` 的作用（是把 FD memcpy 到该物理地址后跳转）；再用 8UD 的 `xbl`/`abl` 加载地址与 `/proc/iomem`（Android 下 `adb shell cat /proc/iomem`，只在已 boot 的 Android 上做）核对 `0xCE000000` 区间是否被 UEFI 之外的东西占用/是否属于 `System RAM`。若被占用，改 `UEFI_BASE` 重建 shim 后再试。

2. **BootShim 跳转目标与 FD 期望的加载地址不匹配**（与 1 同族，但独立可验证）
   → **缩小范围**：在 shim 源码里核对 `FD_BASE` 常量与 `FVMAIN_COMPACT.Fv` 头的 `FvLength`/基址语义；把 shim 换成打印串口日志的 debug 版（`earlycon` 输出到 `ttyMSM0`），用 USB 串口或 `msm_rtb` 看是否打印到 jump 之后。

3. **abl 要求 `boot.img` 带 AVB footer / 特定 `os_version`、`page size`**
   证据：原 Android boot 镜像 `page size 4096`、`os_version 17.0.0/2026-11`、**含 `AVBf` footer**；我们的镜像 `page size 2048`、`os_version 9.0.0/2020-09`、**无 `AVBf`**。
   → **缩小范围**：用 `mkbootimg` 让新镜像 **page size 4096** 并对齐 `os_version`，同时补 `avbtool add_hash_footer`（或从 vbmeta 禁用校验的 abl 上确认）。注意：`flash boot` 无 avb warning 说明 abl 至少没在写阶段拦截，但 boot 阶段可能因 AVB 校验直接停在 logo。

4. **UEFI FD 内 PCD/面板/时钟表仍为 dipper（equuleus port 是"半成品骨架"）**
   证据：`work/8ud-baseline/edk2-check.md` —— `equuleus.dsc` 只是 `dipper.dsc` 的 4 行改动副本，`equuleus.dtb` md5 == `dipper.dtb`、无 `AcpiTables/equuleus`。
   判读：**这条与本次现象不符**——若 UEFI 已起来只是面板不对，USB 通常仍会枚举；本次 USB 全无，说明停在这之前。
   → **缩小范围**：先用 QEMU（`work/hackios/qemu/run.sh`）跑同一 FD 验证 FD 本身可启动，把"FD 内容问题"与"设备側加载地址问题"分离。

5. **`boot` 分区容量/擦除策略**：分区 64 MiB，镜像 6.5 MB，写后其余 57.5 MB 仍是原 Android kernel 残留数据（`fastboot flash` 不擦尾）。若 abl 反而从别处读到旧镜像头则现象会不同；本次米 logo 出现说明取到了新镜像。
   → **缩小范围**：写前先 `fastboot erase boot` 不可用（纪律禁止），改用"镜像填充到 64 MiB 全零尾"再写，验证尾部残留是否干扰。

**下一步建议（按顺序）**：先做诊断 3（page size 4096 / AVB footer 对齐，零风险、纯主机侧重建 + 一次 flash）；再动诊断 1（`UEFI_BASE` 重定位，风险最高，需要 QEMU/串口旁证）。A/B slot 语义已实测排除（非 A/B 设备）。

---

## 7. NEEDS_USER：屏幕现象判读表（本次已填）

| 屏幕现象 | 含义 | 本次实测 |
|---|---|---|
| 黑屏 + 左上角小字 "any key to shutdown" | 还停在 bootloader，`fastboot boot`/加载未生效 | 未出现 |
| 出现 Xiaomi/MI logo 后黑屏或重启 | 内核/DTS 起不来或早期崩溃 | **✅ 本次即此情形：卡米 logo >2 分钟** |
| 出现文字菜单/图形界面（UEFI / SimpleInit） | **UEFI 起来了，重大成功** | 未出现 |
| 屏幕全黑但 USB 仍可见 | 内核起来了但显示未初始化 | 未出现（USB 也不可见） |

补充判读：本次是"米 logo 出现 + USB 零枚举"，落在上表第 2 行，且比典型"内核崩溃"更早——**BootShim 取到执行权后未跑到 UEFI 的 USB 初始化**。

---

## 8. 回退 / 恢复命令全文（已实际执行一次，可复用）

> **重要**：`/tmp/boot-backup.img` 在 recovery 里是 tmpfs，**recovery 一重启就消失**。持久备份只在**主机侧** `work/8ud-baseline/boot-backup.img`（67,108,864 B，`0de4cd55…1225559`）。恢复前**必须重新 `adb push` 回设备 `/tmp/`**。

```sh
# 0) 进 recovery（从 Android 或 fastbootd 均可；切勿从 abl 发 flash/boot/getvar）
adb -s <DEVICE_SERIAL> reboot recovery          # 当前在 fastbootd 时用：fastboot -s <DEVICE_SERIAL> reboot recovery
sleep 60
adb -s <DEVICE_SERIAL> devices -l               # 期望 <DEVICE_SERIAL>  recovery
adb -s <DEVICE_SERIAL> shell id                 # 必须 uid=0(root)

# 1) 确认主机备份
ls -l work/8ud-baseline/boot-backup.img  # 必须 67,108,864 B
sha256sum work/8ud-baseline/boot-backup.img
# 必须 == 0de4cd55dd19680fb764cdbea0cefa528ccb5589901fa6cb4d69ea7cd1225559

# 2) push 回设备并校验
adb -s <DEVICE_SERIAL> push work/8ud-baseline/boot-backup.img /tmp/boot-backup.img
adb -s <DEVICE_SERIAL> shell "sha256sum /tmp/boot-backup.img; ls -l /tmp/boot-backup.img"

# 3) 写回 + 全量读回校验（门禁）
adb -s <DEVICE_SERIAL> shell "dd if=/tmp/boot-backup.img of=/dev/block/sde45 bs=1M; sync"
adb -s <DEVICE_SERIAL> shell "dd if=/dev/block/sde45 bs=1M count=64 2>/dev/null | sha256sum"
# 必须 == 0de4cd55…1225559，否则不要 reboot

# 4) 回 Android 并验证
adb -s <DEVICE_SERIAL> reboot
sleep 120
adb -s <DEVICE_SERIAL> devices -l
adb -s <DEVICE_SERIAL> shell "getprop sys.boot_completed; getprop ro.build.version.release"
adb -s <DEVICE_SERIAL> shell "cat /sys/block/sda/sda21/size; cat /sys/block/sda/sda22/size; df -h /data"
```

若设备又卡死（USB 全无）：**长按电源 10–15 秒关机** → 关机瞬间 **音量上 + 电源** 进 recovery（若进了米兔 fastboot 说明按的是音量下，再长按电源重来）。**不要**对 abl 发任何 fastboot 命令。

---

## 9. 结论与下一步建议

**结论**：
1. `fastboot boot` 在**本机三种 fastboot 实现下全部不可用**：abl 传输即断（`Write to device failed`）、fastbootd 无 `boot` 子命令（`Unrecognized command boot`）、abl `flash` 尺寸读不出（继承证据 `partition size: 0`）。**"临时引导、零写入"路线在本设备上不可行**，只能写 `boot` 分区后整机重启。
2. 写 `boot` 后用 `fastboot reboot` 引导：**米 logo 出现但 UEFI 未起来、USB 零枚举（5 分钟内 11 个时间点全空）** → 引导链在 BootShim 之后最早段断裂。
3. 已完成**按字节恢复**（备份/写回/读回三段 sha256 完全一致），Android 已恢复（`boot_completed=1`、`release=17`、`sda21/sda22`/`/data` 全部符合预期）。

**下一步建议（不再尝试 `fastboot boot`）**：
- 先做零风险诊断：确认 `boot` 分区 slot 语义（`by-name` 列表）+ 把镜像重建为 **page size 4096 + AVB footer + os_version 17.0.0**，再单次 `flash boot` 试；
- 若仍失败：用 **QEMU 跑同一 FD** 分离"FD 内容问题"与"设备侧加载地址问题"，并核对/重定位 `UEFI_BASE=0xCE000000`（8UD 的 xbl/abl 内存布局可能不同），必要时改 shim 加串口 earlycon 日志；
- 每次试引导都要保留 `boot` 备份门禁；**任何情况下不要向 abl 发命令**。