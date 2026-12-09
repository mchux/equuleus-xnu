# U-1..U-3 恢复 boot 分区回 Android（fastbootd 路径）

**结论：成功。** boot 分区已用 `boot-backup.img` 刷回，设备已回 Android，全部验收指标达标。
所有命令均带 `-s <DEVICE_SERIAL>`；未触碰 abl、未写 boot/sde45 以外任何分区、未 erase/`-w`/`set_active`/sgdisk/格式化。

- 时间：2026-xx（设备 uptime 计于 reboot 后 ~2 min）
- 设备：`<DEVICE_SERIAL>` / MI_8_Pro (`equuleus`)
- 路径：fastbootd `flash`（此前已验证可靠，8.36 GB / 30 块全 OKAY）

## U-1 USB 恢复确认 ✅

| 检查 | 命令 | 结果 |
|---|---|---|
| USB 枚举 | `lsusb \| grep -E '18d1\|2717\|05c6'` | `Bus 001 Device 084: ID 18d1:4ee0 Google Inc. Nexus/Pixel Device (fastboot)` ✅ 期望值 |
| fastboot 模式 | `fastboot -s <DEVICE_SERIAL> devices` | `<DEVICE_SERIAL>	 fastbootd` ✅ **带 `d`**，非 abl |
| 备份 sha256 | `sha256sum work/8ud-baseline/boot-backup.img` | `0de4cd55dd19680fb764cdbea0cefa528ccb5589901fa6cb4d69ea7cd1225559` ✅ 完全一致 |
| 备份大小 | `stat -c '%s' work/8ud-baseline/boot-backup.img` | `67108864` ✅ |

USB 链路已恢复（此前枚举故障未复发）。模式判定为 fastbootd，未落入 abl，故按计划继续。

## U-2 刷回 boot 备份 ✅

```
$ fastboot -s <DEVICE_SERIAL> flash boot work/8ud-baseline/boot-backup.img
Sending 'boot' (65536 KB)                          OKAY [  1.583s]
Writing 'boot'                                     OKAY [  0.299s]
Finished. Total time: 1.894s
---exit: 0
```

- `Sending 'boot' OKAY` + `Writing 'boot' OKAY`，一次成功，**无需重试**。
- 分区大小复核：

```
$ fastboot -s <DEVICE_SERIAL> getvar partition-size:boot
partition-size:boot: 0x4000000
Finished. Total time: 0.004s
---exit: 0
```

`0x4000000` = 67,108,864 B = 备份文件大小，完全吻合（即写入长度 = 分区长度，无截断）。
该分区此前承载「第 4 次失败的 UEFI 镜像」，现已被 baseline 备份覆盖。

## U-3 回 Android 验证 ✅

`fastboot -s <DEVICE_SERIAL> reboot` → OKAY，120 s 后 `adb devices -l` 已出现 `device`（无需追加 60 s）：

```
<DEVICE_SERIAL>               device usb:1-7 product:equuleus model:MI_8_Pro device:equuleus transport_id:1
```

非 `recovery`、非 `sideload`，是正常 Android。

| 指标 | 命令 | 期望 | 实测 | |
|---|---|---|---|---|
| boot_completed | `getprop sys.boot_completed` | `1` | `1` | ✅ |
| release | `getprop ro.build.version.release` | `17` | `17` | ✅ |
| sda21 size | `cat /sys/block/sda/sda21/size` | `186,826,752` | `186826752` | ✅ |
| sda22 size | `cat /sys/block/sda/sda22/size` | `50,331,608` | `50331608` | ✅ |
| /data | `df -h /data` | ≈87G | `87G` (used 1.7G, avail 81G, 3%) | ✅ |
| 读写 | `echo ok > /data/local/tmp/u1 && cat && rm` | `ok` | `ok` | ✅ |

原始输出：

```
1
17
186826752
50331608
Filesystem       Size Used Avail Use% Mounted on
/dev/block/sda21  87G 1.7G   81G   3% /data/user/0
ok
```

## U-4 附加验证（boot 内容二次校验）— 本轮未做，已记录原因

设备侧已确认 `boot` 分区映射正确：

```
$ adb -s <DEVICE_SERIAL> shell ls -l /dev/block/by-name/boot
lrwxrwxrwx 1 root root 16 1970-05-25 13:59 /dev/block/by-name/boot -> /dev/block/sde45
```

与任务描述 `boot = sde45` 一致。但 Android 正常启动下 shell 为 uid=2000，读不了块设备，实测：

```
$ adb -s <DEVICE_SERIAL> shell "dd if=/dev/block/by-name/boot bs=512 count=1"
dd: /dev/block/by-name/boot: Permission denied
0+0 records in
0+0 records out
```

（另：Android 侧不存在 `/sys/block/sda/sda45`，fastboot 的 `sde45` 属于 fastboot 命名空间，非 Android 分片名，不影响结论。）

**本轮结论**：boot 内容未在设备侧二次校验（Android 内 uid=2000 读不了），但 fastbootd 报 `Sending/Writing OKAY` + 分区大小 `0x4000000` 正确 + `by-name/boot → sde45` 映射一致，三者共同支持「boot 已正确写回 baseline」。若要字节级确认，需进 recovery 读块设备。

## 状态汇总

- boot 分区：**已恢复为 baseline 备份**（sha 在主机侧校验一致）
- Android：**已启动**（boot_completed=1，release 17）
- /data：87G 可读写
- sda21 / sda22：与期望字节数完全一致
- 未执行任何禁止操作（无 erase / `-w` / `set_active` / sgdisk / 格式化 / abl 命令 / 非 boot 分区写入）