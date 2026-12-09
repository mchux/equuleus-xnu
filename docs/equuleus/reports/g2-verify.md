# G2 独立复核（只读）— equuleus `<DEVICE_SERIAL>`

复核时间：2026-12-01 14:52–14:55 (+08:00)
对照对象：`work/8ud-baseline/g2-report.md`（G2 执行 2026-12-01 14:26–14:51）
执行约束：全程仅读；固定 `adb -s <DEVICE_SERIAL>`（另有无关 `RMX5010` 存在风险，本轮列表中未见）；**未** `adb root` / `remount` / `fastboot` / `sgdisk` / `resize2fs` / `e2fsck` / 写分区 / reboot。
当前设备态：Android 系统内，`ro.build.version.release=17`，`sys.boot_completed=1`，`uptime` 显示本 boot 于约 14:49–14:50 启动（G2 收尾后这一次启动）。

## 0. 结论（一句话）

**G2 结果成立**：`sda21` 内核视图 = **186,826,752**（= 23,353,344 × 8），**GPT 未被 bootloader 扩回**；`/data` 87.13 GiB 可写、FBE 加密态正常、`boot_completed=1`。与 G2 报告逐项一致（含 `stat -f` 块数、inode 数、`start` 值）。

## 1. 逐项实测（原始输出）

### 1.1 设备身份 / 启动

```
$ adb -s <DEVICE_SERIAL> devices -l
<DEVICE_SERIAL>  device usb:1-7 product:equuleus model:MI_8_Pro device:equuleus transport_id:6

$ ro.build.version.release = 17          $ sys.boot_completed = 1
$ uptime → " 14:54:52 up 5 min,  0 users,  load average: 0.32, 0.78, 0.43"
$ ro.build.fingerprint = Xiaomi/equuleus/equuleus:8.1.0/OPM1.171019.026/V9.6.6.0.OECCNFD:user/release-keys
```

### 1.2 `/data` 容量

```
$ df -h /data
Filesystem       Size Used Avail Use% Mounted on
/dev/block/sda21  87G 1.7G   81G   3% /data/user/0

$ df -k /data
/dev/block/sda21  91365088 1801072  84876968   3% /data/user/0

$ df -P /data            (512B 块)
/dev/block/sda21  182730176 3602144 169753936  3% /data/user/0

$ stat -f /data
Block Size: 4096  Fundamental block size: 4096
Blocks: Total: 22841272   Free: 22391004   Available: 21219242
Inodes: Total: 5840896   Free: 5830832

$ grep sda21 /proc/partitions  → " 259       38   93413376 sda21"
$ cat /sys/block/sda/sda21/size  → 186826752
$ cat /sys/block/sda/sda21/start → 3145728
$ cat /sys/block/sda/size        → 240304128
```

> 说明：`df -B1` 在本机 toybox 不支持（`df: Unknown option 'B1'`），改用 `df -k` / `df -P` / `stat -f` 三种口径取证。

**容量断言**：`stat -f` 总块 22,841,272 × 4096 = **93,557,850,112 B = 87.13 GiB**，`df -h` = **87G** → 落在要求的 **87–89 GiB** 区间内 ✅。
**与分区口径的 1.95 GiB 差**：分区 23,353,344 blocks − statfs 22,841,272 blocks = **512,072 blocks（1.953 GiB）**，为 ext4 元数据（superblock 备份/组描述符/位图/inode 表，本 fs inode 总量 5,840,896）在 `statfs` 中被扣除的开销；G2 报告 G-4 记录的正是同一组数（`blocks=22841272`、`23353344` 为 superblock 值，`g2-4c_e2fsck_fn` 复检 `959520/23353344 blocks`）→ **不是 resize 未完成**。

### 1.3 关键判据：GPT 是否被 bootloader 扩回

```
$ cat /sys/block/sda/sda21/size
186826752
```

- 期望 186,826,752；实测 **186,826,752**，**完全相等** ✅
- 未回到 237,158,360（旧值）→ **无「GPT 被 bootloader 扩回」迹象，`gpt_rewritten = false`**
- 一致性交叉：186,826,752 × 512 / 4096 = 23,353,344 blocks；`/proc/partitions` 93,413,376 KiB ×1024 = 95,655,297,024 B；`start=3145728`（4096B 口径 393,216）未变 → 与 G2 改后 `first=393216 / last=23746559` 自洽（393,216 + 23,353,344 − 1 = 23,746,559）

### 1.4 读写验证

```
$ adb shell 'echo g2 >> /data/local/tmp/pi_check && cat /data/local/tmp/pi_check && rm /data/local/tmp/pi_check && echo RW_OK'
g2
RW_OK      (rc=0)
```

### 1.5 加密 / AVB

```
ro.boot.verifiedbootstate = green
ro.crypto.state           = encrypted
ro.crypto.type            = (空 — 本 build 未设该 property)
ro.crypto.volume.filenames_mode = aes-256-cts
/proc/mounts: /dev/block/sda21 /data ext4 rw,seclabel,... ; /data/user/0 独立挂载 ; /data_mirror/misc_ce/null 挂载存在
```

判定：`crypto.state=encrypted` + `filenames_mode=aes-256-cts` + `/data/user/0`（per-user CE 视图）与 `/data_mirror/misc_ce/null` 均正常挂载 → **FBE 仍正常**。`ro.crypto.type` 为空属本 ROM 未导出该属性，不作异常。

### 1.6 G2 前旧数据痕迹（仅记录，不评价）

```
$ ls /data/app   → "ls: /data/app: Permission denied" (rc=1)
$ ls /data/data  → "ls: /data/data: Permission denied" (rc=1)   ← 之前 `| wc -l` 得到 1 即这条错误行
$ ls -l /data/local/tmp → "-rwxrwxrwx 1 shell shell 12800 2026-11-23 13:40 libaudioroute.so"  (24K)
$ id → uid=2000(shell) ... （ro.build.type=user, ro.debuggable=0，无 su，故 /data/app|/data/data 不可列）
```

记录点：`/data/local/tmp/libaudioroute.so`（2026-11-23 13:40，**早于** G2 的 2026-12-01）仍在 → 证明 fs 是**原地缩容**、旧数据保留，未被重建。`/data/app`、`/data/data` 因无 root 无法枚举（与 G2 报告同结论）。

## 2. 与 G2 报告对照

| 项 | G2 报告值 | 本次实测 | 结论 |
| --- | --- | --- | --- |
| `sys.boot_completed` | 1 | 1 | 一致 |
| `df -h /data` Size | 87G（91,365,088 KiB） | 87G（91,365,088 KiB） | 一致 |
| `stat -f` Total blocks | 22,841,272 | 22,841,272 | 一致 |
| `stat -f` Inodes Total | 5,840,896 | 5,840,896 | 一致（→ fs 未重建） |
| `/sys/block/sda/sda21/size` | 186,826,752 | 186,826,752 | 一致 |
| `/sys/block/sda/sda21/start` | 3,145,728 | 3,145,728 | 一致 |
| `/proc/partitions` sda21 | 93,413,376 | 93,413,376 | 一致 |
| GPT 是否被扩回 | 未扩回 | 未扩回（size 精确等于改后值） | 一致 |
| `/data` 可写 | 是 | 是（RW_OK） | 一致 |
| `/data/app`、`/data/data` 可列 | 否（无 root） | 否（无 root） | 一致 |

**不一致项：无。** 仅 `Used`/`Free` 有 ~0.02–0.05 GiB 级差异（`Used 1,802,952→1,801,072 KiB`），属正常启动期写入波动。

## 3. 环境快照（供 G4）

```
ro.product.device  = equuleus
ro.boot.hardware   = qcom
ro.boot.serialno   = <DEVICE_SERIAL>
df -h /data        = /dev/block/sda21  87G 1.7G 81G 3% /data/user/0
df -h /            = /dev/block/dm-2   0.9G 997M 4.0M 100%
```

### `/vendor/firmware/` 完整清单（`ls -l`，2026-12-01 14:52 采集，供 G4/G6 对比）

```
total 1600
3313880  CAMERA_ICP.elf        32768  a630_gmu.bin       31980  a630_sqe.fw
    148  a630_zap.b00            6536  a630_zap.b01        1968  a630_zap.b02
  14256  a630_zap.elf           6684  a630_zap.mdt        2056  bu64748gwz.prog
    481  dipper_ois.coeff        4615  dipper_ois.prog
    212  ipa_fws.b00             6600  ipa_fws.b01        14528  ipa_fws.b02
    128  ipa_fws.b03              320  ipa_fws.b04        33088  ipa_fws.elf
   6812  ipa_fws.mdt           37490  libpn553_rec.so    28364  tas2557_uCDSP.bin
drwxr-xr-x  wlan/  (内含 qca_cld/)
```

BT 侧：`/vendor/bt_firmware` = `/dev/block/sde24`（vfat ro），`image/` 下 10 个文件：
`apbtfw10.tlv 56052`、`apbtfw11.tlv 227332`、`apnv10.bin 1243`、`apnv11.bin 4780`、`crbtfw11.tlv 29368`、`crbtfw20.tlv 56180`、`crbtfw21.tlv 222988`、`crnv11.bin 2798`、`crnv20.bin 3936`、`crnv21.bin 4591`。

## 4. 未执行（按约束刻意不做）

未 reboot 复核二次启动（本轮任务明确不要 reboot；G2 报告称已两次重启保持）；未做任何 `sgdisk`/`fastboot`/`resize2fs`/`e2fsck` 调用；未 `adb root`。

原始输出存档：本次采集完整日志在主机 `/tmp/g2v.log`（如需长期留存请复制到 `work/8ud-baseline/g2-backup/`）。