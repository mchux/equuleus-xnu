# T1：第 4 次失败后恢复 boot 分区 —— 未执行（设备不可达）

任务目标：把 `boot`（`sde45`）从第 4 次失败的 UEFI 镜像（18 份 DTB / page 4096）恢复为
`work/8ud-baseline/boot-backup.img`。

**结论：BLOCKED —— 未做任何写操作。`<DEVICE_SERIAL>` 不在 adb 设备列表中（主机侧完全没有可见设备）。**

## 1. 设备确认（T-1）

主机：`<HOSTNAME>`，执行时间 2026-12-01 19:46–19:48 CST。

| 检查 | 命令 | 结果 |
|---|---|---|
| 设备列表 | `adb devices -l` | 空（无任何 serial，`<DEVICE_SERIAL>` 不存在） |
| 重启 adb server 后复测 | `adb kill-server; adb start-server; adb devices -l` | 仍为空 |
| 定向探测 | `adb -s <DEVICE_SERIAL> devices -l` | 空列表，exit 0 |
| fastboot 定向探测 | `fastboot -s <DEVICE_SERIAL> devices` | exit 124（20s 超时，无设备应答） |
| USB 层 | `lsusb` / `/sys/bus/usb/devices/1-5*` | 无 `2717:*` / `18d1:*` / `05c6:*` 等手机类 VID；1-5 下只剩 hub 本身（05e3:0608），无子设备 |

`id`（uid=0）/ `sde45` size 等 shell 检查**无法执行**，因为设备在 USB 层就不可见。

### USB 枚举抖动（有价值的线索）
19:42:33–19:46:11 CST，`journalctl -k` 显示 hub 端口 `1-5.3` 上一个 **high-speed** 设备
反复尝试枚举并全部失败，然后彻底消失：

```
19:43:28 usb 1-5.3: new high-speed USB device number 58 using xhci_hcd
19:43:34 usb 1-5.3: device descriptor read/64, error -110    (ETIMEDOUT)
19:44:23 usb 1-5.3: device not accepting address 60, error -62
19:44:34 usb 1-5-port3: unable to enumerate USB device
19:45:21 usb 1-5-port3: attempt power cycle
19:46:11 usb 1-5.3: device descriptor read/64, error -110
```
19:46:11 之后无任何 `1-5` 事件（50s `udevadm monitor` 静默 + 6×10s 轮询均为 0 事件）。

判读：有一个 high-speed USB 设备（时间上与"手机在 recovery"吻合）在主机侧连
device descriptor 都读不出来（-110/-62 属典型枚举失败），随后从总线上消失。这**不是**
adb 授权/驱动层问题，而是 USB 链路/设备枚举层问题，因此任何 `adb push`/`dd` 都不可能进行。

## 2. 三段 sha256 对照（T-2 / T-3）

| 阶段 | 期望 | 实测 |
|---|---|---|
| 本地备份 `work/8ud-baseline/boot-backup.img` | `0de4cd55…1225559`，67,108,864 B | ✅ 一致：`0de4cd55dd19680fb764cdbea0cefa528ccb5589901fa6cb4d69ea7cd1225559`，67,108,864 B |
| 推入 `/tmp/bb.img` 后 sha256 | `0de4cd55…1225559` | ⛔ 未执行（无设备） |
| 写前 `sde45` 首 4096B sha256 | 记录基线 | ⛔ 未执行 |
| 写入后 `dd` 全量 64 MiB 读回 sha256 | `0de4cd55…1225559` | ⛔ 未执行 |

`DD_EXIT`：**未产生**（未执行 dd）。恢复材料本身完好，可随时复用。

## 3. Android 验证（T-4）

未执行 `adb -s <DEVICE_SERIAL> reboot`（无从 rebase，且无设备）。
`boot_completed` / `release` / `sda21` / `sda22` / `df -h /data` / 读写测试全部 **未执行**。

## 4. 未触碰项（遵守禁止清单）

- 未执行任何不带 `-s <DEVICE_SERIAL>` 的 adb/fastboot
- 未写入任何分区（含 `sde45`）
- 未 `erase` / `-w` / `set_active` / `sgdisk` / 格式化
- 未覆盖 `boot-backup.img`（只读校验）
- 未刷任何 UEFI 镜像

## 5. 当前风险与下一步（需人介入）

- `boot`/`sde45` **仍然是第 4 次失败的 UEFI 镜像**（18 份 DTB / page 4096）。设备会持续落回
  recovery，直到恢复。
- 恢复动作本身在 f1 轮已实跑成功（写/读回双向一致），风险低；唯一阻塞是设备在 USB 上不可见。
- 建议真人动作（按代价从低到高）：
  1. 换 USB 数据线 / 换主机另一组控制器端口（避开经 hub 的 `1-5` 链路，直插后置 USB 口）；
  2. 确认设备确实在 recovery 界面静止（不是反复自重启），屏幕亮且无动画；
  3. 若设备在 self-reboot 循环，先让它稳定停在 recovery，再接 USB。
- 设备重新在 `adb devices -l` 出现后，重跑 T-1→T-4 即可；`boot-backup.img` 已校验完好，无需重新准备。