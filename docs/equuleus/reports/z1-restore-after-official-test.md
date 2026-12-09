# Z-1 恢复记录：官方 boot 测试后刷回 boot-backup.img

设备 <DEVICE_SERIAL> / equuleus / MI 8 Pro　结论：**成功**，Android 已正常启动，data 完好。

## 起因
`boot`(sde45) 被写入官方 `boot-equuleus.img`，只能到 WoA logo、卡 shell，Android 起不来。用户按键进 recovery，本次刷回自建 `boot-backup.img`。

## 素材校验（主机侧）
`work/8ud-baseline/boot-backup.img`，67108864 B，sha256 `0de4cd55dd19680fb764cdbea0cefa528ccb5589901fa6cb4d69ea7cd1225559` ✅ 与记录一致。

## 步骤与实测
| 步骤 | 命令要点 | 结果 |
|---|---|---|
| Z-1 | `adb devices -l` | `<DEVICE_SERIAL> recovery`，product=equuleus |
| Z-1 | `shell id` | `uid=0(root)`，su context |
| Z-1 | `cat /sys/block/sde/sde45/size` | `131072` (=64 MiB) ✅ |
| Z-2 | `push boot-backup.img /tmp/bb.img` | 67108864 B, 384.9 MB/s |
| Z-2 | `sha256sum` + `stat -c%s` | `0de4cd55…1225559` / `67108864` ✅ |
| Z-3 | 写前读回 sde45 | `900e60d6…6e8f05cf`（=官方镜像，非备份）|
| Z-3 | `dd if=/tmp/bb.img of=/dev/block/sde45 bs=1M; sync` | 64+0 in/out，`DD_EXIT=0` |
| Z-3 | 读回 `dd … count=64 \| sha256sum` | `0de4cd55…1225559` ✅ 逐字节一致 |
| Z-4 | `adb -s <DEVICE_SERIAL> reboot` → 120 s | 回到 `device` |
| Z-4 | boot_completed / release / sda21 / sda22 / df | `1 / 17 / 186826752 / 50331608 / 87G` ✅ |

## 设备最终状态
`sys.boot_completed=1`，`ro.build.version.release=17`，`sda21=186826752`，`sda22=50331608`，
`/data` 已挂载为 `/dev/block/sda21 87G 已用 1.7G 可用 81G 3%`（用户数据未丢失）。

## 观察
- Android 侧无 `su`（`su: inaccessible or not found`），开机后无法 root 读回 sde45 二次确认；以**重启前**读回哈希为准，已逐字节一致。
- 仅写 `sde45`；未 erase / -w / set_active / sgdisk / 格式化，未触碰其它分区。
- `boot-backup.img` 只读使用，未被覆盖（事后复查 sha256 仍一致）。

## 后续
`boot` 现为自建镜像。若再次测试官方 boot，须先另行备份当前 sde45。