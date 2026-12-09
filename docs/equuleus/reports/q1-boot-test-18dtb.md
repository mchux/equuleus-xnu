# Q-1 18-DTB 新镜像写入 + 引导测试记录

- 执行时间：2026-12-01 19:35–19:37 CST（探测窗口 2 分钟）
- 执行主机：本机 uid=1000(<USER>)，组含 `wheel`，无 android udev 规则文件（`/etc/udev/rules.d/` 为空）
- **最终结论：Q-1 门禁未通过 —— 目标设备 `<DEVICE_SERIAL>` 在 adb / fastboot / lsusb 三个通道中均不存在。**
  **未推送任何文件、未执行任何 dd、未写任何分区、未 reboot。**

## 1. 设备区分记录

用户警告：其同时操作另一台设备，adb 上可能同时出现多台。全程每条命令均带 `-s <DEVICE_SERIAL>`；
本轮因目标根本不在列表中，**未对任何 serial 发出任何操作命令**（含未带 `-s` 的裸命令）。

| 通道 | 观测到的设备 | 说明 |
|---|---|---|
| `adb devices -l` | **空列表**（"List of devices attached" 后无任何条目） | 期间 `adb kill-server` + `start-server` 重启后再查仍为空 |
| `fastboot devices` | **空**（无输出，退出码 0） | |
| `lsusb` 手机类 VID/PID 过滤（`18d1`/`2717`/`05c6`/`2207`/`0fce`/`04e8`/`2d01`/`19d2`） | **NONE** | 8 次探测均无命中 |

第二台设备（用户所述的另一台）：**本轮未在 adb 列表中出现**，因此无可记录的第二台 serial。
若后续出现，仅记录 serial，不操作。

`lsusb` 全量（19:35 抓取，可见非手机设备，供区分参考）：

```
Bus 001 Device 001: ID 1d6b:0002 Linux Foundation 2.0 root hub
Bus 001 Device 002: ID 1462:7d25 Micro Star International MYSTIC LIGHT
Bus 001 Device 003: ID 05e3:0608 Genesys Logic, Inc. Hub
Bus 001 Device 004: ID 09da:2268 A4Tech Co., Ltd. Keyboard (FK11)
Bus 001 Device 005: ID 1d57:fa61 Xenta GM3323D
Bus 001 Device 006: ID 05e3:0608 Genesys Logic, Inc. Hub
Bus 001 Device 007: ID 8087:0026 Intel Corp. AX201 Bluetooth
Bus 001 Device 008: ID 320f:5088 Telink VGN V98 PRO 2.4G Dongle
Bus 001 Device 068: ID 1f85:6053 Freescale EVK_MX6SL      <-- 非安卓设备，不是目标
Bus 002 Device 001: ID 1d6b:0003 Linux Foundation 3.0 root hub
```

`ls -l /dev/bus/usb/001/` 最新一个节点为 `068`（Freescale EVK，入册时间 12月1日 19:34），
此外无 19:34 之后新增的 USB 设备节点 → 系统层面从未枚举到任何安卓/手机设备。

## 2. 镜像校验（主机侧，已完成）

| 文件 | 大小 | sha256 | 结论 |
|---|---|---|---|
| `work/runs/m1-dtb-format-fix/boot-equuleus-fmtfix.img` | 15,478,784 B | `06c21423dea3ed99bef420d4a4b8163d0a321b5cf4d99076265e36fe63874d31` | ✅ 与任务给定一致 |
| `work/8ud-baseline/boot-backup.img` | 67,108,864 B | `0de4cd55dd19680fb764cdbea0cefa528ccb5589901fa6cb4d69ea7cd1225559` | ✅ 与任务给定一致 |

两个镜像均未被修改、未被覆盖。

## 3. 写入三段 sha256 对照（未执行）

| 阶段 | 期望值 | 实测值 | 状态 |
|---|---|---|---|
| 设备侧 `/tmp/m1.img`（push 后） | `06c21423…874d31` | — | ⛔ 未执行（设备不可见） |
| 写前 `sde45` 头部 4 KiB | 变化证明 | — | ⛔ 未执行 |
| `DD_EXIT` | `0` | — | ⛔ 未执行 |
| 读回 `sde45` 15116×1024 B | `06c21423…874d31` | — | ⛔ 未执行 |

**boot 分区内容保持原状**：仍为上一轮失败的 UEFI 镜像（1 份 DTB），未被本次操作触碰。

## 4. 探测时间线（设备可见性）

| t | 时刻 | adb devices -l | fastboot devices | lsusb 手机 VID |
|---|---|---|---|---|
| 1 | 19:35:22 | 空 | 空 | NONE |
| 2 | 19:35:37 | 空 | 空 | NONE |
| 3 | 19:35:52 | 空 | 空 | NONE |
| 4 | 19:36:08 | 空 | 空 | NONE |
| 5 | 19:36:23 | 空 | 空 | NONE |
| 6 | 19:36:38 | 空 | 空 | NONE |
| 7 | 19:36:53 | 空 | 空 | NONE |
| 8 | 19:37:09 | 空 | 空 | NONE |

（探测前另有 19:35 前的一次 `adb devices -l` 及一次 `kill-server/start-server` 后的复查，同为空白。）

## 5. 分支结果

**分支 C（USB 全灭）**，且比 C 更早失败：连目标设备本身都未枚举。
- `xnuloader` 未出现 → `xnuloader_seen=false`
- 未执行任何 stage / `oem run`（无 fastboot 设备）
- 未 reboot（门禁未通过，且无通信通道）

## 6. 需要的用户动作

1. 确认 USB 数据线接在**本机**（当前 `lsusb` 无任何手机设备，连"非 recovery 状态"都没有出现，
   更像是线未插好 / 插在另一台机器 / 只有充电线 / USB 口失效）。
2. 重新按键进入 recovery，等屏幕显示 recovery 界面后再通知执行。
3. 就绪后重新下发本任务，脚本从 Q-1 重跑（全程 `-s <DEVICE_SERIAL>`）。

## 7. 回滚命令（**本次未写盘，无需回滚**；仅备分支 C 使用，勿自行执行）

```bash
# 用户需再次按键进 recovery，然后：
adb -s <DEVICE_SERIAL> push work/8ud-baseline/boot-backup.img /tmp/bb.img
adb -s <DEVICE_SERIAL> shell "dd if=/tmp/bb.img of=/dev/block/sde45 bs=1M; sync"
adb -s <DEVICE_SERIAL> shell "dd if=/dev/block/sde45 bs=1M count=64 2>/dev/null | sha256sum"
#   必须 = 0de4cd55dd19680fb764cdbea0cefa528ccb5589901fa6cb4d69ea7cd1225559
adb -s <DEVICE_SERIAL> reboot
```

## 8. 纪律自查

- ✅ 所有 adb/fastboot 命令均带 `-s <DEVICE_SERIAL>`（或为无参枚举命令 `adb devices -l` / `fastboot devices`，
  这两条为纯查询，不针对任何设备下发写指令）
- ✅ 未对任何其它 serial 发命令（列表中本无其它设备）
- ✅ 未写 `sde45` 以外的分区，未执行 `erase` / `-w` / `set_active` / `sgdisk` / 格式化
- ✅ 未覆盖 `boot-backup.img` / `boot-equuleus-fmtfix.img`
- ✅ 单步无 >2 分钟阻塞