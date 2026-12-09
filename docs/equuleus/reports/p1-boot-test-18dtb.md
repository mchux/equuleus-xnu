# P1 刷写引导测试 —— 18 份 DTB 新镜像（等宽写实报告）

- 时间：2026-12-01 19:22 → 19:32（本机时区）
- 设备：serial `<DEVICE_SERIAL>`（Xiaomi equuleus / sdm845）
- 候选镜像：`work/runs/m1-dtb-format-fix/boot-equuleus-fmtfix.img`，15,478,784 B，
  sha256 `06c21423dea3ed99bef420d4a4b8163d0a321b5cf4d99076265e36fe63874d31`（本轮实测复核一致）
- `boot` 分区 = `/dev/block/sde45`（64 MiB）
- **本轮结论：未向 boot 分区写入任何字节。候选镜像从未离开主机。设备在各种尝试后从 USB 消失。最后状态 blocked。**

---

## 1. 模式判定（只读）

```
$ fastboot devices
<DEVICE_SERIAL>	 fastboot                                      ← 无 "d" 后缀

$ adb devices -l
List of devices attached                                ← 全空

$ lsusb | grep -E '18d1|2717|05c6'
Bus 001 Device 044: ID 18d1:d00d Google Inc. Xiaomi Mi/Redmi 2 (fastboot)
```

判定：**abl 米兔 fastboot**（`18d1:d00d`）。→ **路线 B**。

依据（历史实测，非推测，来自 `work/8ud-baseline/d1-flash.log`）：
```
Warning: skip copying darwin image avb footer (darwin partition size: 0, darwin image size: 8365539328).
Invalid sparse file format at header magic
Sending sparse 'darwin' 1/30 (260763 KB)           FAILED (Write to device failed (No such device))
```
即 abl 的 USB download 通道在传数据时会断（`fastboot boot` 传 6 MB 也失败、`getvar` 挂死）。

## 2. 路线 B 第一阶段：等用户按键进 recovery（19:22–19:26）

后台轮询 `work/8ud-baseline/p1-probe/adb-poll.log`，每 60 s 一次，共 5 轮：

| 时间 | adb devices | fastboot devices | lsusb |
|---|---|---|---|
| 19:22:15 | 空 | `<DEVICE_SERIAL> fastboot` | `18d1:d00d` |
| 19:23:16 | 空 | `<DEVICE_SERIAL> fastboot` | `18d1:d00d` |
| 19:24:16 | 空 | `<DEVICE_SERIAL> fastboot` | `18d1:d00d` |
| 19:25:16 | 空 | `<DEVICE_SERIAL> fastboot` | `18d1:d00d` |
| 19:26:16 | 空 | `<DEVICE_SERIAL> fastboot` | `18d1:d00d` |

用户报告按不进 recovery（按成「音量下 + 电源」又回到米兔界面）。轮询期间设备状态**没有任何变化**。

## 3. 路线 B 第二阶段：用 reboot 类命令让 abl 自己跳（19:26:40 起）

只发 reboot 类命令，**未发任何 `flash` / `boot` / `getvar`**。

### 尝试 1（唯一发出的一条）
```
$ fastboot -s <DEVICE_SERIAL> reboot recovery
Rebooting into recovery                            FAILED (Write to device failed (No such file or directory))
fastboot: error: Command failed
exit=1
```

45 s 后（19:27:25）复查：
```
$ fastboot devices      → 空
$ adb devices -l        → List of devices attached（空）
$ lsusb | grep -E '18d1|2717|05c6'  → 无输出
```

**设备在发完这条命令后从 USB 消失。** 按任务纪律「设备从 USB 消失 → 立即停止，不要重试」，
尝试 2（`oem reboot-recovery`）与尝试 3（`reboot-recovery`）**均未发出**。

## 4. 消失后的有界观察（19:27:29 → 19:32:04，约 4.5 分钟）

`work/8ud-baseline/p1-probe/after-reboot-watch.log`，8 个采样点 + 结尾一次确认：

| 时间 | fastboot | adb | 匹配 `18d1/2717/05c6` 的 USB 设备数 |
|---|---|---|---|
| 19:27:29 | 空 | 空 | 0 |
| 19:27:49 | 空 | 空 | 0 |
| 19:28:09 | 空 | 空 | 0 |
| 19:28:35 | 空 | 空 | 0 |
| 19:29:00 | 空 | 空 | 0 |
| 19:29:25 | 空 | 空 | 0 |
| 19:29:50 | 空 | 空 | 0 |
| 19:30:15 | 空 | 空 | 0 |
| 19:30:40 | 空 | 空 | 0 |
| 19:31:05 | 空 | 空 | 0 |
| 19:31:31 | 空 | 空 | 0 |
| **19:32:04（最终）** | 空 | 空 | 0 |

完整 `lsusb` 在观察期只列出主机固有设备（键盘 `09da:2268`、鼠标 `1d57:fa61`、蓝牙 `8087:0026`、
`320f:5088` 接收器、两个 hub），**没有任何手机相关的 VID/PID**——即不是枚举成了别的模式，而是设备整个下线。

`dmesg`：本会话无权限读取（`dmesg` 与 `sudo -n dmesg` 均返回空），**无主机 USB 内核日志**。这是
本轮证据的缺口，`dmesg` 时间线无法提供。

## 5. 分支判定

- **不是 A**：没有 `xnuloader`，因此没有执行 `getvar product` / `oem ramdisk` / `stage` / `oem run`。
  `stage_run_ok = false`（未尝试）。
- **不是 B（部分进展）**：USB 上没有出现任何新 VID/PID，连 9008 EDL、MTK 之类的备选枚举都没有。
- **判定为 C（仍旧全灭）→ 收尾 blocked。**

### 关于 `reboot recovery` 的那条 FAILED —— 两种可能，无法区分

1. **命令未生效，设备掉线/挂死**：`Write to device failed (No such file or directory)` 说明命令
   根本没被 abl 收全，设备随后掉线。这是与 d1 实验一致的已知失效模式。
2. **命令实际生效，设备正在进 stock recovery**：厂商 stock recovery **没有 adb daemon**，
   对主机而言同样是「USB 上什么都没有」。这种情形下设备和可能 1 在现场表现完全一致。

因此**不能断言 reboot 失败**，也**不能断言设备已进 recovery**。要区分，只能靠用户看屏幕。

### 重要：boot 分区本轮未被修改

只发了 reboot 类命令，没有 dd、没有 flash。**`/dev/block/sde45` 内容与本轮开始前完全相同**，
18 份 DTB 的候选镜像一次都没有写进设备。固件层风险为零；本轮唯一的副作用是设备当前处于
不可观测状态（掉电或 stock recovery）。

## 6. 下一步建议（需要用户/上级决定，本轮不执行）

- **若用户屏幕上是米兔 fastboot 界面**：设备没掉线，只是 USB 枚举丢了 → 拔插数据线，
  再 `lsusb` 看是否恢复 `18d1:d00d`。
- **若是黑屏/关机**：长按电源 10–15 s 强制断电 → **按住「音量上 + 电源」**（是**音量上**，
  不是音量下）→ 出现 Mi 图标松手 → 进 recovery。
- **若已是 stock Mi recovery 界面**：⚠️ 该 recovery **没有 adb**，任务单的路线 C
  （`adb push` + `dd` 直写 sde45）**在该模式下不可行**。此时应选「重启到系统」回到 Android：
  Android 侧有 root，历史上就是这条路写成功的（`work/8ud-baseline/dtb-fix-report.md:125`）：
  ```
  adb -s <DEVICE_SERIAL> push work/runs/m1-dtb-format-fix/boot-equuleus-fmtfix.img /data/local/tmp/m1.img
  adb -s <DEVICE_SERIAL> shell 'su -c "sha256sum /data/local/tmp/m1.img"'
  adb -s <DEVICE_SERIAL> shell 'su -c "dd if=/data/local/tmp/m1.img of=/dev/block/sde45 bs=1M; sync"'
  adb -s <DEVICE_SERIAL> shell 'su -c "dd if=/dev/block/sde45 bs=1024 count=15116 2>/dev/null | sha256sum"'
  # 回读必须 = 06c21423dea3ed99bef420d4a4b8163d0a321b5cf4d99076265e36fe63874d31
  adb -s <DEVICE_SERIAL> reboot
  ```
  （`15116 × 1024 = 15,478,784` 精确等于镜像大小；不能用 `count=15`，会多读 249,856 B 旧数据）
- **若设备能回到 fastbootd（`18d1:4ee0`）**：那是最稳的路线 A，`fastboot flash boot` 直写，
  d1 已验证 8.36 GB 传输成功。

## 7. 恢复命令（给用户，本轮未执行；本轮也无需执行——boot 未改）

设备启动分区当前仍是本轮开始前的原样，**无需回滚**。若后续任何一步真的写坏了 boot，
回滚用：
```
adb -s <DEVICE_SERIAL> push work/8ud-baseline/boot-backup.img /tmp/bb.img
adb -s <DEVICE_SERIAL> shell "dd if=/tmp/bb.img of=/dev/block/sde45 bs=1M; sync"
adb -s <DEVICE_SERIAL> shell "dd if=/dev/block/sde45 bs=1M count=64 2>/dev/null | sha256sum"
# 必须 = 0de4cd55dd19680fb764cdbea0cefa528ccb5589901fa6cb4d69ea7cd1225559
adb -s <DEVICE_SERIAL> reboot
```
`boot-backup.img` 本轮复核：67,108,864 B，sha256
`0de4cd55dd19680fb764cdbea0cefa528ccb5589901fa6cb4d69ea7cd1225559`（未修改）。

## 8. 纪律核对

| 禁止项 | 执行情况 |
|---|---|
| abl 上发 `flash` | ✅ 未发 |
| abl 上发 `boot` | ✅ 未发 |
| abl 上发 `getvar` | ✅ 未发 |
| `erase` / `-w` / `set_active` / `sgdisk` | ✅ 未发 |
| 写 `sde45` 以外分区 | ✅ 未写任何分区 |
| 覆盖 `boot-backup.img` | ✅ 未改（sha 复核一致） |
| 三条 reboot 类命令，每条最多一次、不循环重试 | ✅ 只发 1 条（第 1 条后设备消失即停） |
| 设备 USB 消失即停 | ✅ 停止并转入只读观察 |

## 9. 证据文件

- `work/8ud-baseline/p1-probe/adb-poll.log` —— 19:22–19:26 按键等待期轮询（5 轮）
- `work/8ud-baseline/p1-probe/reboot-attempts.log` —— `reboot recovery` 原文 + exit code + 45 s 后复查 + 3 次观察
- `work/8ud-baseline/p1-probe/after-reboot-watch.log` —— 消失后 8 个采样点，含完整 `lsusb` 计数