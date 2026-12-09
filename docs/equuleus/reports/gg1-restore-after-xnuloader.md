# GG-1 恢复 Android（覆盖 GCC5 版 UEFI boot 镜像）

设备 `<DEVICE_SERIAL>` (MI_8_Pro/equuleus)，所有命令均带 `-s <DEVICE_SERIAL>`。

## 起始状态
- `adb devices -l` → `<DEVICE_SERIAL> recovery`；另一台 `ESE60QR2000296` 未触碰
- `id` → `uid=0(root)`；`/sys/block/sde/sde45/size` → `131072` (64 MiB)
- boot 原为 GCC5 版 UEFI 镜像（到 xnuloader，fastboot 不响应）
- 源镜像 `boot-backup.img` size `67108864`，sha256 `0de4cd55…1225559`（本地复核一致）

## 步骤与结果
1. push → `/tmp/bb.img`：67108864 bytes, EXIT=0；设备端 sha256/size 校验一致
2. `dd if=/tmp/bb.img of=/dev/block/sde45 bs=1M; sync`：64+0 records, 67108864 bytes, `DD_EXIT=0`
3. 读回：`dd if=/dev/block/sde45 bs=1M count=64 | sha256sum` = `0de4cd55dd19680fb764cdbea0cefa528ccb5589901fa6cb4d69ea7cd1225559` → 与源一致（门禁通过后才 reboot）
4. `reboot` → 等待 120s → 设备回到 `device`

## GG-4 重启后验证
| 项 | 实测 | 期望 |
|---|---|---|
| `sys.boot_completed` | 1 | 1 |
| `ro.build.version.release` | 17 | 17 |
| `sda21` size | 186826752 | 186826752 |
| `sda22` size | 50331608 | 50331608 |
| `df -h /data` | `sda21 87G 1.7G 81G 3%` | 87G |

Android 正常启动，boot 已恢复为原始 8ud baseline。

## 约束遵守
仅写 `/dev/block/sde45`；`boot-backup.img` 只读，未被覆盖；全部命令带 `-s <DEVICE_SERIAL>`。
