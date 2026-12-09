# W-1..W-4：第 5 次引导测试（b1 = 官方形状 header + dipper DTB）

**结论：BRANCH C —— 刷写成功，但设备重启后 USB 层完全无枚举（247 s 观察期 0 事件）。
`xnuloader` 未出现，随即恢复 boot 备份前需用户手动把设备带回 recovery/fastbootd。**

- 时间：2026-12-01 20:01:16 – 20:07:xx CST
- 主机：`<HOSTNAME>`（Linux），端口 `usb 1-7`（全程未动线缆）
- 设备：`<DEVICE_SERIAL>` / MI_8_Pro (`equuleus`)，测试前在 Android 17
- 合规：所有 adb/fastboot 均带 `-s <DEVICE_SERIAL>`（分支 A 未触发，故无 `-s xnuloader` 命令）
  ；未触碰 abl、未写 `boot`/`sde45` 以外分区、未 `erase`/`-w`/`set_active`/`sgdisk`/格式化

## W-0 前置校验 ✅

| 检查 | 命令 | 期望 | 实测 |
|---|---|---|---|
| 设备在线 | `adb -s <DEVICE_SERIAL> devices -l` | `<DEVICE_SERIAL> device` | `<DEVICE_SERIAL> device usb:1-7 product:equuleus model:MI_8_Pro device:equuleus transport_id:1` ✅ |
| Android 状态 | `getprop sys.boot_completed` | `1` | `1` ✅ |
| release | `getprop ro.build.version.release` | `17` | `17` ✅ |
| /data | `df -h /data` | ≈87G | `/dev/block/sda21 87G 1.7G 81G 3%` ✅ |
| 分区表 | `grep sda21/sda22 /proc/partitions` | — | `sda21 93413376`(KiB)=87GiB / `sda22 25165804`=24GiB ✅ |
| boot 分区 | `/proc/partitions` sde45 / by-name | 64 MiB | `sde45 65536` KiB = **67,108,864 B = 0x4000000** ✅ |
| 新镜像 sha256 | `sha256sum …/boot-equuleus-shape.img` | `569c927f…` | `569c927fd636b33a599e0763c72e68b57a027da1453d2e14d88943c0270c7339` ✅ 与 `SHA256SUMS` 一致 |
| 新镜像大小 | `ls -l` | 6,567,936 B | `6567936` ✅ |
| 备份 sha256 | `sha256sum work/8ud-baseline/boot-backup.img` | `0de4cd55…1225559` | `0de4cd55dd19680fb764cdbea0cefa528ccb5589901fa6cb4d69ea7cd1225559` ✅ |
| 备份大小 | `ls -l` | 67,108,864 B | `67108864` ✅ |

## W-1 进 fastbootd ✅（使用 Android 侧 `adb reboot fastboot`，未碰 abl）

```
$ adb -s <DEVICE_SERIAL> reboot fastboot          # exit 0, 20:01:16
$ sleep 40
$ fastboot -s <DEVICE_SERIAL> devices
<DEVICE_SERIAL>	 fastbootd                        # ✅ 带 d = fastbootd，非 abl
$ lsusb | grep -E '18d1|2717|05c6'
Bus 001 Device 118: ID 18d1:4ee0 Google Inc. Nexus/Pixel Device (fastboot)   # ✅ 期望值
```

内核侧同端口佐证（`journalctl -k`）：
```
20:01:19 usb 1-7: USB disconnect, device number 93
20:01:32 usb 1-7: new high-speed USB device number 118 using xhci_hcd
20:01:32 usb 1-7: New USB device found, idVendor=18d1, idProduct=4ee0, bcdDevice= 4.09
20:01:32 usb 1-7: Product: MI 8 Pro / Manufacturer: Xiaomi / SerialNumber: <DEVICE_SERIAL>
```

## W-2 刷写 ✅ 一次成功（无重试）

```
$ fastboot -s <DEVICE_SERIAL> getvar partition-size:boot
partition-size:boot: 0x4000000
Finished. Total time: 0.010s

$ fastboot -s <DEVICE_SERIAL> flash boot work/runs/b1-official-shape/boot-equuleus-shape.img
Sending 'boot' (6414 KB)                           OKAY [  0.157s]
Writing 'boot'                                     OKAY [  0.039s]
Finished. Total time: 0.206s
---exit: 0
```

- `Sending 6414 KB` = 6,567,936 B ✅（与镜像大小吻合，无截断）
- 写前再次 `sha256sum` 校验镜像 = `569c927f…` ✅（避免刷到旧文件）

## W-3 引导探测 —— 分支 C（USB 全灭）

`fastboot -s <DEVICE_SERIAL> reboot` → `Rebooting OKAY [0.000s]`，20:02:17。
探测器（`work/8ud-baseline/probe-b1.sh`，2 s 轮询抢跑 `xnuloader` + 定点快照）全程未触发分支 A。

| t | 时刻 | `fastboot devices` | `adb devices -l` | lsusb 计数 | 手机类 VID 匹配 |
|---|---|---|---|---|---|
| 基线 | 20:01:59 | `<DEVICE_SERIAL> fastbootd` | 空 | **11** | `18d1:4ee0` |
| t+16s | 20:02:31 | 空 | 空 | 10 | **无** |
| t+30s | 20:02:45 | 空 | 空 | 9 | **无** |
| t+45s | 20:03:00 | 空 | 空 | 9 | **无** |
| t+60s | 20:03:15 | 空 | 空 | 9 | **无** |
| t+90s | 20:03:45 | 空 | 空 | 9 | **无** |
| t+120s | 20:04:15 | 空 | 空 | 9 | **无** |
| t+181s | 20:05:16 | 空 | 空 | 9 | **无** |
| t+243s | 20:06:18 | 空 | 空 | 9 | **无** |
| t+247s | 20:06:22 | 空 | 空 | 9 | **无** |

**`xnuloader_seen=false`；没有出现任何新 VID/PID。**

### USB 全表对比（消除计数噪声）

lsusb 计数 11→10→9 波动**与手机无关**，是主机上另一台 Freescale `EVK_MX6SL`
（`1f85:6053`，端口 `1-5.2`，非手机端口 `1-7`）在抖动重枚举导致的：

| 条目 | 测试前（11） | 探测期（9–10） |
|---|---|---|
| `1d6b:0002` root hub 2.0 | ✅ | ✅ |
| `1462:7d25` MSI MYSTIC LIGHT | ✅ | ✅ |
| `05e3:0608` Genesys Hub ×2 | ✅ | ✅ |
| `09da:2268` A4Tech Keyboard | ✅ | ✅ |
| `1d57:fa61` Xenta GM3323D | ✅ | ✅ |
| `8087:0026` Intel AX201 BT | ✅ | ✅ |
| `320f:5088` Telink VGN V98 PRO | ✅ | ✅ |
| `1f85:6053` Freescale EVK_MX6SL | ✅ (dev 127) | 间歇→dev 034 回归 |
| `18d1:4ee0` **MI 8 Pro (fastbootd)** | ✅ (dev 118) | **❌ 消失且永不回归** |
| `1d6b:0003` root hub 3.0 | ✅ | ✅ |

### 内核日志（决定性证据）：端口 `1-7` 重启后 0 事件

```
$ journalctl -k --since "20:01:00" | grep 'usb 1-7'
20:01:19 usb 1-7: USB disconnect, device number 93
20:01:32 usb 1-7: new high-speed USB device number 118 ... idVendor=18d1, idProduct=4ee0
20:02:17 usb 1-7: USB disconnect, device number 118      ← 本次 reboot
（此后至今：无任何 1-7 事件）
```

判读：`reboot` 后约 4 分钟内，设备**连 USB 设备描述符都没发过**（不是"枚举失败/error -110"，
而是完全没有 `new high-speed USB device` 行）。这与 P-1（第 3 次）/Q-1（第 4 次）"设备在 USB 层彻底
不可见"的现象**完全同型**，说明官方形状 header + dipper DTB 的镜像在极早期（USB PHY 初始化
之前）就停住，未进入任何可交互阶段。

> 注：20:06:23–24 出现过 `idVendor=18d1, idProduct=0001`（"no configurations" / error -22），
> 但**发生在 `1-5.2` 端口**，且随后该端口枚举为 `1f85:6053 EVK_MX6SL`。是主机上那台
> Freescale 板的畸形枚举，**不是本机手机**（手机全程在 `1-7`）。已排除误判。

## W-4 恢复 —— 待执行（等设备被手动带回）

分支 C 的恢复条件（设备重新在 `adb`/`fastboot` 可见）当前**未满足**。恢复材料已校验完好，
一旦设备出现立即按以下优先级执行（**不写 boot/sde45 以外分区**）：

1. 若为 **fastbootd**（`18d1:4ee0` + `fastboot devices` 显示 `… fastbootd`，优先，最快）：
   ```
   fastboot -s <DEVICE_SERIAL> flash boot work/8ud-baseline/boot-backup.img
   fastboot -s <DEVICE_SERIAL> reboot
   ```
2. 若为 **recovery**（`adb devices` 可见 `recovery`）：
   ```
   adb -s <DEVICE_SERIAL> push work/8ud-baseline/boot-backup.img /tmp/bb.img
   adb -s <DEVICE_SERIAL> shell "dd if=/tmp/bb.img of=/dev/block/sde45 bs=1M; sync"
   adb -s <DEVICE_SERIAL> reboot
   ```
3. 若落到 **abl fastboot**（`18d1:d00d`，`fastboot devices` 显示无 `d`）：**不执行任何
   flash/getvar**，不 `reboot-bootloader`，等用户再操作回 fastbootd/recovery。

恢复后验证项：`boot_completed=1`、`release=17`、`sda21 size=186826752`、
`sda22 size=50331608`、`/data≈87G`。

## 附：产物清单

- `work/8ud-baseline/probe-b1.sh` —— 探测器（2 s 轮询 + 定点快照 + 分支 A 抢跑链）
- `work/8ud-baseline/probe-b1.log` —— 10 个快照点的完整 `fastboot/adb/lsusb` 输出（172 行）
- `work/8ud-baseline/probe-b1-keypoints.txt` —— 单行时间线摘要
- `work/8ud-baseline/tmp/lsusb-pre-b1.txt` —— 刷写前 lsusb 全表基线（11 条）
- 未生成 `probe-b1.branch` → 分支 A 未触发（脚本仅在该文件缺失时才跑 A 链）