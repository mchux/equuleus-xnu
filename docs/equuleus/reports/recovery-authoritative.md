# T3b：Evolution X recovery 下 sda GPT / lpdump / userdata 的权威只读结论

- 采集时间：2026-12-01 14:17–14:2x（主机本地时间）
- 设备：`<DEVICE_SERIAL>`，`adb devices -l` → `recovery usb:1-7 product:equuleus model:MI_8_Pro device:equuleus`
- 采集身份：`adb -s <DEVICE_SERIAL> shell id` → **`uid=0(root) gid=0(root)`，`context=u:r:su:s0`**（recovery 内 root，块设备可直读）
- ROM：`ro.evolution.build.version=EvolutionX-17.0-20261123-equuleus-12.4-Unofficial`、`ro.build.version.release=17`、`ro.build.version.sdk=37`、`ro.build.id=CP2A.260605.016`、`ro.build.type=userdebug`、security patch `2026-11-01`
  指纹被伪装为 stock：`Xiaomi/equuleus/equuleus:8.1.0/OPM1.171019.026/V9.6.6.0.OECCNFD:user/release-keys`
- 内核：`Linux localhost 4.9.337-ZC_J1an9-V1.60 #5 SMP PREEMPT Mon Nov 23 13:02:58 CST 2026 aarch64 Toybox`
- 原始输出目录：`work/8ud-baseline/raw/recovery_*.txt`；GPT 镜像与解析：`work/8ud-baseline/gpt-authoritative/`
- 只读纪律：**未 reboot、未进 fastboot、未写任何 `/dev/block/*`、未挂载 `/data`**（`mount | grep data` 返回空，rc=1）。设备目前**仍在 recovery**，adb 可用（见 §9）。

---

## 1. 口径判定：sda 的 GPT LBA 单位 = **4096 B / LBA**

### 1.1 sysfs / blockdev（`raw/recovery_20261201T141754_sector_and_tools.txt`）

| 探测 | 命令 | 结果 |
|---|---|---|
| 逻辑扇区 | `blockdev --getss /dev/block/sda` | **4096** |
| 块大小 | `blockdev --getbsz /dev/block/sda` | **4096** |
| 物理扇区 | `blockdev --getpbsz` | **该 toybox 不支持**（`Unknown option`）→ 退回 `cat /sys/block/sda/queue/physical_block_size` = **4096** |
| 盘字节 | `blockdev --getsize64 /dev/block/sda` | **123035713536** |
| `size`(512 单位) | `cat /sys/block/sda/size` | **240304128**（×512 = 123035713536，一致） |
| queue | `logical_block_size` / `physical_block_size` / `minimum_io_size` | 4096 / 4096 / 8192 |

### 1.2 原始字节三重证据（`gpt-authoritative/parse_gpt_output.txt` 段 A / B / H）

镜像：`dd if=/dev/block/sda bs=4096 count=34 of=/tmp/sda-head.img`（139264 B，覆盖 LBA0..33）、
`dd ... bs=4096 skip=30037982 count=34 of=/tmp/sda-tail.img`（覆盖 LBA30037982..30038015）。两条 `dd` 都 `34+0 records in/out`、`dd_rc=0`。

证据 ①（签名位置）：`'EFI PART'` 在 head 镜像中**只出现在 byte 4096**，byte 512 处 16 字节为**全零**
```
byte 512..528   = 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00   ← 512B/LBA 假设下 LBA1 应在此，无签名
byte 4096..4112 = 45 46 49 20 50 41 52 54 00 00 01 00 5c 00 00 00   ← "EFI PART", rev 0x00010000, header_size 0x5c=92
```

证据 ②（CRC 只在 4096 解读下成立）：同一份头按两种口径解析时，条目数组落点不同
| 解读 | 头 CRC32 自校验 | 条目数组落点 | 条目 CRC32 自校验 |
|---|---|---|---|
| 4096 B/LBA | 0x23057f22 **PASS** | byte 8192（LBA2） | 0x1037001e **PASS** |
| 512 B/LBA | 0x23057f22（头本身可解） | byte 4608 | 0xc8d9532f **FAIL**（头部声明 0x1037001e） |

证据 ③（保护性 MBR 独立佐证，段 H）：LBA0 offset 446 的 MBR 分区项
```
raw = 00 00 02 00 ee ff ff ff 01 00 00 00 ff 57 ca 01
type=0xEE, start_lba=1, size=30038015
```
`size = 30038015 = N(4K) − 1 = 30038016 − 1`；若按 512 扇区记必须是 `240304127`。**该字段也是 4K LBA 计数**。

> **结论句：`sda` 的 GPT LBA 单位 = 4096 B/LBA。依据 = `EFI PART` 只出现在 byte 4096；4096 解读下 header_crc32 与 entries_crc32 双 PASS 而 512 解读下 entries CRC FAIL；保护性 MBR 的 size 字段 = N4K−1。三处独立吻合，无第二种可能。**

---

## 2. GPT 头字段（原样，未推断）

主头 @byte 4096（`LBA1`）、备头 @byte 135168（镜像内，绝对 LBA30038015）：

| 字段 | 主头 | 备头 | 说明 |
|---|---|---|---|
| signature | `EFI PART` | `EFI PART` | ✓ |
| revision | 0x00010000 | 0x00010000 | 1.0 |
| header_size | 92 | 92 | ✓ |
| header_crc32 | 0x23057f22 | 0x809417f4 | 两者均自校验 PASS |
| current_lba | **1** | **30038015** | 互换 ✓ |
| backup_lba | **30038015** | **1** | 互换 ✓ |
| first_usable_lba | **6** | **6** | 与 switch 起始 LBA 6 零空隙对齐 |
| last_usable_lba | **30038010** | **30038010** | ⚠ **不是 N−3=30038013** |
| disk_guid | `14ea3f12-81fb-97cf-248d-72acfc39d582` | 同 | 主备一致 |
| partition_entry_lba | **2** | **30038011** | ⚠ 备份条目**不在标准 N−2=30038014**，而在 N−5 |
| num_partition_entries | **32** | **32** | 非 128 |
| sizeof_partition_entry | **128** | **128** | ✓ |
| entries_crc32 | **0x1037001e** | **0x1037001e** | 主备一致，且 4096 B 数组 CRC PASS |
| 主/备条目逐字节 | True | | `LBA2`、`LBA30038011` 两份数组 sha256 均为 `e7060129…d9cf04` |

- `bs=4096` 读回的 LBA3 / LBA4 / LBA5 **全零**（`nonzero_bytes=0`）→ 盘上确实只写了 32×128 = 4096 B = **1 个 LBA** 的条目数组，不存 128 条目的痕迹。
- 由头部实测值算：`N = 123035713536 / 4096 = 30038016`；`LastUsable = 30038010 = N − 6`；`userdata.last_lba = 30038010 = LastUsable`（**零余量**）。
- 尾部 5 个 LBA 的真实占用见 §4（并**不是**标准 GPT 的「N−2 条目 + N−1 头」）。

---

## 3. GPT 全表（21 个非空条目；机器可读：`gpt-authoritative/gpt-table.tsv`）

| idx | type_guid | unique_guid | first_lba(4K) | last_lba(4K) | attrs | name |
|---|---|---|---|---|---|---|
| 1 | 6a4afef7-0d3f-453a-8a48-6373f67ffff0 | 89207b3c-7a9c-ac6e-81af-b9f65519d832 | 6 | 9 | 0 | switch |
| 2 | 2c86e742-745e-4fdd-bfd8-b6a7ac638772 | ca7ae840-9511-5386-86a5-52f15fd65ec7 | 10 | 17 | 0 | ssd |
| 3 | 7b00b63b-db10-4a44-b544-14d344f55dac | 18eb02a0-6abc-716c-e003-94170f96df29 | 18 | 127 | 0 | bk01 |
| 4 | 53e5b8de-c6a6-4767-875f-6b72ecbed0b0 | ab3b3a7f-5ac1-d4f6-16bf-e661c618a8c0 | 128 | 191 | 0 | bk02 |
| 5 | 7c7e2b25-d52c-4829-ba6e-76408df1b3ce | 95d5c557-505a-975e-1c40-0b7396c6dd88 | 192 | 255 | 0 | bk03 |
| 6 | de7d4029-0f5b-41c8-ae7e-f6c023a02b33 | ca2d7ba1-fb40-4680-3869-7c78b18fbeba | 256 | 383 | 0 | keystore |
| 7 | 91b72d4d-71e0-4cbf-9b8e-236381cff17a | 60c6c5ac-8374-9a8c-6324-67adcdc10808 | 384 | 511 | 0 | frp |
| 8 | 3fb510f6-4e73-49e7-9bdb-f6feaba6086a | 7e858a29-3931-0c6a-e5d0-9aa8b2d9024d | 512 | 1023 | 0 | bk04 |
| 9 | 82acc91f-357c-4a68-9c8f-689e1b1a23a1 | 00c160c0-f510-a765-0edc-aef1c52c87b4 | 1024 | 2047 | 0 | misc |
| 10 | bc0330eb-3410-4951-a617-03898dbe3372 | 60fce24a-7efd-c7bf-6a34-d0a777b140cf | 2048 | 4095 | 0 | logfs |
| 11 | c549751f-0a51-4334-a85e-7d3f4fdb3127 | 9abdc586-1ab8-5f12-5932-bbcc4c1dd4e6 | 4096 | 8191 | 0 | oops |
| 12 | 65addcf4-0c5c-4d9a-ac2d-d90b5cbfcd03 | 5e6dc2a0-f5e2-8888-3506-d4c19340d399 | 8192 | 12287 | 0 | devinfo |
| 13 | 4ef51ebc-5bf2-410b-8970-c2ce87227df6 | 81fa1407-ee88-c9be-d3cc-7f8b409fbdcd | 12288 | 16383 | 0 | bk05 |
| 14 | 6c95e238-e343-4ba8-b489-8681ed22ad0b | 3d095f65-7380-e193-1e8c-a1505a57b333 | 16384 | 32767 | 0 | persist |
| 15 | 6c95e238-e343-4ba8-b489-8681ed22ad0b | 64b387ca-a7d9-1604-6271-fea4e0feaa1a | 32768 | 49151 | 0 | persistbak |
| 16 | 5af80809-aabb-4943-9168-cdfc38742598 | a0e6ef82-c861-8dda-96b1-3626054b58bf | 49152 | 65535 | 0 | logdump |
| 17 | 71d24153-e4e2-4275-815c-08e10959803b | 98c87baf-8d20-1615-7b4e-044903a8e9fd | 65536 | 98303 | 0 | minidump |
| 18 | c3008246-512a-4feb-8a51-068fa4ad5f6d | 13a0046c-53ed-593e-3b3c-b67ca1f39aa4 | 98304 | 311295 | 0 | cust |
| 19 | 9d72d4e4-9958-42da-ac26-bea7a90b0434 | 80759407-6769-a4d6-6fdd-1e1af49a0415 | 311296 | 327679 | 0 | recovery |
| 20 | 5594c694-c871-4b5f-90b1-690a6f68e0f7 | a8e43bff-cb48-ff85-4436-d0169048341c | 327680 | 393215 | 0 | cache |
| 21 | **1b81e7e6-f50d-419b-a739-2aeef8da3335** | 7b41390e-c616-24ce-0ce8-fc16ed076ccd | **393216** | **30038010** | 0 | **userdata** |

- 全部 21 条 attributes = 0（无「只读/隐藏」位）。
- type GUID 与 AOSP/Qualcomm 常规一致（userdata = `1b81e7e6-…` Linux filesystem data 家族变体），本次仅记录原值，不做命名推断。

### 3.1 与 `facts.md` 的 sysfs 表逐行对照（用本轮 recovery 实测 `/sys/block/sda/sda*/start|size`）

对照口径：`sysfs_start512 = first_lba4k × 8`、`sysfs_size512 = (last−first+1) × 8`。

| # | name | GPT first/last(4K) | 推算 sysfs start/size(512) | 本轮 sysfs 实测 start/size | 一致 |
|---|---|---|---|---|---|
| 1 | switch | 6..9 | 48 / 32 | 48 / 32 | ✓ |
| 2 | ssd | 10..17 | 80 / 64 | 80 / 64 | ✓ |
| 3 | bk01 | 18..127 | 144 / 880 | 144 / 880 | ✓ |
| 4 | bk02 | 128..191 | 1024 / 512 | 1024 / 512 | ✓ |
| 5 | bk03 | 192..255 | 1536 / 512 | 1536 / 512 | ✓ |
| 6 | keystore | 256..383 | 2048 / 1024 | 2048 / 1024 | ✓ |
| 7 | frp | 384..511 | 3072 / 1024 | 3072 / 1024 | ✓ |
| 8 | bk04 | 512..1023 | 4096 / 4096 | 4096 / 4096 | ✓ |
| 9 | misc | 1024..2047 | 8192 / 8192 | 8192 / 8192 | ✓ |
| 10 | logfs | 2048..4095 | 16384 / 16384 | 16384 / 16384 | ✓ |
| 11 | oops | 4096..8191 | 32768 / 32768 | 32768 / 32768 | ✓ |
| 12 | devinfo | 8192..12287 | 65536 / 32768 | 65536 / 32768 | ✓ |
| 13 | bk05 | 12288..16383 | 98304 / 32768 | 98304 / 32768 | ✓ |
| 14 | persist | 16384..32767 | 131072 / 131072 | 131072 / 131072 | ✓ |
| 15 | persistbak | 32768..49151 | 262144 / 131072 | 262144 / 131072 | ✓ |
| 16 | logdump | 49152..65535 | 393216 / 131072 | 393216 / 131072 | ✓ |
| 17 | minidump | 65536..98303 | 524288 / 262144 | 524288 / 262144 | ✓ |
| 18 | cust | 98304..311295 | 786432 / 1703936 | 786432 / 1703936 | ✓ |
| 19 | recovery | 311296..327679 | 2490368 / 131072 | 2490368 / 131072 | ✓ |
| 20 | cache | 327680..393215 | 2621440 / 524288 | 2621440 / 524288 | ✓ |
| 21 | userdata | 393216..30038010 | 3145728 / 237158360 | 3145728 / 237158360 | ✓ |

**差异：0 处（21/21 逐字段一致）**；`start(512) % 8 == 0` 21/21 成立，`size(512) % 8 == 0` 亦 21/21 成立（880=110×8、1703936=212992×8、237158360=29644795×8）。即 `facts.md` A.2 表的位置/尺寸**数值全部正确**，错的只是「4K LBA 可能非 8 对齐」这一句解读（见 §7）。

---

## 4. 磁盘尾部真实字节结构（本节修正了上一轮「40 个 512 扇区 = 备份 GPT」的说法）

`raw/` + 解析段 C/F/G 实测（每行都是 4096 B 实际读出的块）：

| 绝对 LBA(4K) | 512 单位区间 | 内容 | 非零字节 |
|---|---|---|---|
| 30038011 | 240304088..240304095 | **备份条目数组**（32×128=4096 B），与主表 `LBA2` **sha256 全同** `e7060129…` | 853 |
| 30038012 | …096..103 | 全零 | 0 |
| 30038013 | …104..111 | 全零 | 0 |
| 30038014 | …112..119 | **另一份 GPT 条目数组（陈旧副本）**，sha256 `4eb3de9b…`，与主表**不同** | 947 |
| 30038015 | …120..127 | **备份 GPT 头**（`EFI PART`, current=30038015, backup=1, entry_lba=30038011） | 50 |
| 30038008..30038010 | — | 全零（userdata 之后、备份区之前的空洞） | 0 |

- 备份头声明的 `partition_entry_lba = 30038011` **与盘上实际一致**（不是标准 `N−2 = 30038014`）。
- `LastUsable = 30038010` 恰等于 userdata 末 LBA → **在 GPT 语义下尾部可用空间为 0**；30038011..30038015 这 5 个 LBA 全部被 GPT 元数据/空洞占住。
- **陈旧副本（LBA30038014）的内容差异（原样报告，不推断动机）**：仅第 21 条 userdata 不同——`first_lba = 26607616`（当前为 393216），`last_lba` 同为 30038010；其余 20 条与 attributes 逐字节相同。`26607616 − 393216 = 26214400` LBA = **恰好 100 GiB**。
  → 该副本记录的是「userdata 起点曾为 26607616、393216..26607615 这 100 GiB 曾不属于 userdata」的历史状态。**当前主/备头都不引用它**（`entry_lba=30038011`），故它是历史残留、不影响当前解析；但它证明本盘**曾被切过 100 GiB 区间并回滚过**。

---

## 5. lpdump：**UNKNOWN**（附原因，按任务要求不自行解析 super metadata）

| 尝试 | 结果 |
|---|---|
| `command -v lpdump` / `ls /system/bin/lpdump` / `/sbin/lpdump` / `/vendor/bin/lpdump` / `/system/bin/lptools` | **全部 No such file / MISSING** |
| `find /system /vendor /sbin -name "*lp*"` | 只有 `/system/lib64/liblp.so`（**有库无二进制**） |
| `ls -l /dev/block/by-name/ \| grep -iE "super\|product"` | **无 `super`、无 `product` 条目**（`by-name` 共 91 项） |

- 结论：该 recovery 镜像**未编入 `lpdump`/`lptools`**，且 `by-name` 里**没有 `super`**（本机是 retrofit：super 由 `system`(sde48)+`vendor`(sde47)+`cust`(sda18) 三块拼成，见 `facts.md` B）→ 即便有二进制也无单一 `super` 可 `-s`。
- 因此 **lpdump group 明细 = UNKNOWN**，原因是「无二进制 + 无 super 设备节点」，**不是权限问题**（本轮 uid=0 可直读任何块设备）。
- 按任务约束，**未**对 super/liblp 元数据做 dd 自解析；列入 §9 next_risks。

---

## 6. `/data` 文件系统类型与加密形态（本任务最关键产出）

### 6.1 类型 = **ext4**（三重佐证）

**(a) `tune2fs -l /dev/block/by-name/userdata` → rc=0，元数据完整**（`raw/recovery_20261201T141859_data_fs_tools.txt`）：
```
tune2fs 1.47.2 (1-Jan-2025)
Filesystem volume name:   <none>
Last mounted on:          /data
Filesystem UUID:          56bc8712-e68a-4cb2-bf34-9c6f651c464f
Filesystem magic number:  0xEF53
Filesystem features: has_journal ext_attr resize_inode dir_index orphan_file filetype extent
                     64bit flex_bg metadata_csum_seed encrypt sparse_super large_file huge_file
                     dir_nlink extra_isize quota metadata_csum project
Filesystem state:         clean
Inode count:              7413760
Block count:              29644795
Free blocks:              28585525
Block size:               4096
```
**(b) 原始 superblock 字节（`od`，只读 dd 2 个 4K 块）**：
```
offset 1080..1083: 53 ef 01 00      ← s_magic = 0xEF53 (LE) = ext4  → 是 ext4
offset 1024..1027: 00 20 71 00      ← f2fs magic 应为 10 20 f5 f2  → 不是 f2fs
```
逐字段核对（纯字节）：`s_inodes_count@1024=0x00712000=7413760`、`s_blocks_count_lo@1028=0x01c457fb=29644795`、`s_log_block_size@1048=2 → 1024<<2 = 4096 B`、`s_blocks_per_group@1056=0x8000=32768`、`s_inodes_per_group@1064=0x2000=8192`、`s_state@1082=0x0001(clean)`。
**(c) `dump.f2fs -l` 不支持该开关**（`invalid option -- l`，rc=1）→ 未作为判据；判据为 (a)+(b) 的 magic。

> **判定：`/data` 是 ext4（块大小 4096，`s_magic=0xEF53`）。后续缩容必须用 `resize2fs`（设备上有 `/system/bin/resize2fs` 1.47.2 + `/system/bin/e2fsck`），绝不能用 `resize.f2fs`。**

**分区容量 / fs 容量对账（新结论）**：`Block count = 29644795` × 4096 = **121,425,080,320 B = 分区字节数**（29644795 LBA × 4096）→ **fs 已铺满整个 userdata 分区，无 FDE footer 预留、无「fs 比分区小」**。上一轮 `df` 看到的 2.33 GiB 差是 ext4 自身开销：`Overhead clusters = 611842 × 4096 = 2,506,104,832 B`，与差值逐字节相等。

### 6.2 加密形态 = **FBE（文件级，fscrypt + Qualcomm ICE），非 FDE**

| 证据 | 内容 | 来源 |
|---|---|---|
| 运行时状态（Android 侧实测） | `ro.crypto.state = encrypted`、`init.svc.vold = running`、`vold.has_quota=1`、`ro.crypto.volume.filenames_mode=aes-256-cts` | `raw/20261201T135409_getprop_all.txt`（上一轮在 Android 内采集） |
| `/data` 的块设备就是裸分区 | `df -h /data` → `Filesystem /dev/block/sda21 … Mounted on /data/user/0`（不是 `/dev/block/dm-*`）→ **没有整盘 dm-crypt 映射** | `raw/20261201T135604_df_data_h.txt` |
| 无 FDE footer | ext4 `Block count = 29644795` = 分区全长的 LBA 数，分区尾没有留 16 KiB footer 空间 | 本轮 tune2fs |
| fs 支持加密策略 | ext4 features 含 **`encrypt`**（+`metadata_csum_seed`） | 本轮 tune2fs |
| recovery 的挂载策略 | `/etc/recovery.fstab` 第 11 行原样：`/dev/block/bootdevice/by-name/userdata  /data  ext4  noatime,nosuid,nodev,barrier=0,noauto_da_alloc  latemount,wait,check,fileencryption=ice,quota,formattable` | 本轮 `cat /etc/recovery.fstab` |
| 已装 ROM 的 vendor fstab（Android 侧采集） | `/vendor/etc/fstab.qcom` 的 userdata 行：`... ext4 noatime,nosuid,nodev,barrier=0,noauto_da_alloc  latemount,wait,check,quota,formattable` —— **无 `forceencrypt=`、无 `fileencryption=`、无 `metadata_encryption=`** | `raw/20261201T135440_fstab_qcom_grep.txt` |
| `/metadata` | vendor fstab: `by-name/logdump /metadata ext4 … wait,check,formattable,first_stage_mount`（= sda16），**无 `metadata_encryption` 标志**；Android 侧 `dev.mnt.blk.metadata=sda16` | 同上 + `135409_getprop_all.txt` |

> **判定：`/data` 为 ext4 + FBE（per-file fscrypt，硬件 ICE 加速）。** 依据：① 运行时 `ro.crypto.state=encrypted` 而 `/data` 直接挂在 `sda21` 裸分区上（FDE 必然出现 dm 映射）；② ext4 `encrypt` 特性已启用且分区尾部无 FDE footer 空间；③ recovery.fstab 明确 `fileencryption=ice`。
> 注意（诚实标注）：**「未启用 metadata/directory 加密」的结论来自上一轮在 Android 内采集的 vendor fstab**，本轮 recovery 中 `/vendor` 未挂载（`/vendor/etc/fstab*` No such file），无法现场复核该文件。FBE 本身不影响 `resize2fs` 缩容（ext4 层元数据仍是明文，ICE 只在读写时按文件策略加解密）。

---

## 7. 对 `facts.md` 的修正（只列出需改的行，**未修改原文件**）

| 文件:行 | 现文（摘要） | 应改为（本轮实测） | 依据 |
|---|---|---|---|
| `facts.md:15` | 「disk 末尾 **40 个 512 扇区**留作备份 GPT 头」 | 末尾 **5 个 4K LBA（30038011..30038015）= 20,480 B**：条目@30038011、头@30038015，中间 30038012/13 为空洞 | §4 |
| `facts.md:62` | 「盘尾 40 个 512 扇区 = 备份 GPT + 尾对齐」 | 同上；且 `LastUsableLBA = 30038010`（= userdata 末 LBA，尾部**无可用 LBA**） | §2、§4 |
| `facts.md:64` | 「userdata 末扇区 240,304,087 即 4K LBA **30,038,010.875**，不按 4K 对齐」 | 末 LBA(4K) = **30038010**（整数，`237158360/8=29644795` 整除）；`.875` 是把含端点索引当长度除以 8 的产物 | §3 表 |
| `facts.md:66` | 「size 有 880/1,703,936/237,158,360，故 **4K LBA 长度可能非 8 对齐**，写 GPT 时必须用 512 扇区口径换算」 | 21/21 的 start 与 size **都能被 8 整除**（880=110×8…）；写 GPT 必须用 **4096 B LBA**（`GPT_LBA = sysfs512 / 8`），**不是** 512 口径 | §3.1 |
| `facts.md:22` | 「GPT 类型 GUID（每分区）= **UNKNOWN**（shell 无权限）」 | **已知**：完整 21 条 type/unique GUID 见 §3（root@recovery 直读字节） | §2、§3 |
| `facts.md:89` | 「lpdump 明细 UNKNOWN — 打不开 by-name/system，0700 root」 | 原因改为：**该 recovery 无 `lpdump`/`lptools` 二进制（只有 liblp.so）**，且 by-name 无 `super`；不是权限问题（本轮 uid=0） | §5 |
| `facts.md:109` | 「userdata … 4K LBA 393,216 … **30,038,010.875**」 | 393,216 … **30,038,010** | §3 |
| `facts.md:112` | 「分区容量 − fs 容量 = 2,506,104,832 B（fs 比分区小），原因 UNKNOWN」 | 差值 = ext4 **overhead clusters**（611842×4096 = 2,506,104,832 B）；`Block count=29644795` → **fs 正好铺满分区** | §6.1 |
| `facts.md:113` | 「userdata 之后的自由空间：**无实用空间**：仅 40 个 512 扇区，GPT 备份头占其中」 | 「GPT 可用空间 = **0 LBA**（LastUsable = userdata 末 LBA）；尾部 5 LBA 全是 GPT 元数据/空洞」——结论方向一致，但**「40 扇区」与「头占其中」的描述不准确**（有 1 个条目数组 + 2 个空洞 + 1 个头） | §4 |
| `facts.md:226`（BLOCKED-1） | GPT GUID 需 root 才能拿到 | **本轮已解除**（root recovery 读原始字节） | §2 |
| `facts.md:227`（BLOCKED-2） | lpdump 需 root | **未解除**，但原因是缺二进制 + 无 super 节点，非权限 | §5 |
| 新增建议 | 无「LBA 口径」章节 | 加固定条款：`LBA=4096 B`；`N=30038016`；`num_entries=32`、`sizeof=128`、条目数组占 **1** LBA；`FirstUsable=6`、`LastUsable=30038010`；备份条目@30038011、备份头@30038015 | §1/§2/§4 |

补充（对 `correction-lba-units.md` A.7 的影响）：该文把 `num_partition_entries=32` 当「主推支」、把 `LastUsable=30038013` 当 32 条目下的必然结果。**本轮实测：条目数确实 = 32，但 `LastUsable` 实际 = 30038010（= N−6），不是 N−3。** 即尾部保留了「按 128 条目算」的 5 个 LBA 位置（30038011 起写 32 条目），与 32 条目的标准 `N−3` 不一致。故 **dipper 的 `BLOCK_DARWIN_LAST=30038013` 不能原样套到 8UD**（它会越过 `LastUsable` 3 个 LBA，并压到备份条目数组 30038011 上）。

---

## 8. 本轮新增原始输出清单

| 文件（`work/8ud-baseline/` 下） | 内容 | 命令退出码 |
|---|---|---|
| `raw/recovery_20261201T141748_identity.txt` | `adb devices -l`、`id`(uid=0)、getprop 身份、`/sbin/recovery` 存在 | 0 |
| `raw/recovery_20261201T141754_sector_and_tools.txt` | `blockdev --getss/--getbsz/--getsize64`、sysfs、15 个工具可用性 | 0 |
| `raw/recovery_20261201T141757_dd_gpt.txt` | 两次 `dd` + 设备侧 `sha256sum` + `ls -l` | 0 |
| `gpt-authoritative/sda-head.img` / `sda-tail.img` | 各 139264 B 原始镜像 | pull rc=0 |
| `gpt-authoritative/SHA256SUMS` | 主机/设备双方 sha256（一致）+ 产物校验 | 0 |
| `gpt-authoritative/parse_gpt.py` | 纯 struct 解析器（可复现） | 0 |
| `gpt-authoritative/parse_gpt_output.txt` | 解析全文（段 A–H：签名定位/双口径 CRC/主备头/全表/尾部逐块/pMBR） | 0 |
| `gpt-authoritative/gpt-table.tsv` | 21 条条目机器可读表 | 0 |
| `raw/recovery_20261201T141850_lpdump_probe.txt` | lpdump/lptools 缺失证据、by-name 全 91 项 | 0 |
| `raw/recovery_20261201T141855_byname_df_mount.txt` | by-name 全表、`df -T` 不支持（toybox）、`df /data` 空、`mount` 无 data | 0 |
| `raw/recovery_20261201T141859_data_fs_tools.txt` | `tune2fs -l` 全文（ext4 0xEF53）、`dump.f2fs -l` 不支持 | 0 / 1 |
| `raw/recovery_20261201T141905_userdata_magic.txt` | `od` 原始 superblock 字节（1080: `53 ef`；1024: `00 20 71 00`） | 0 |
| `raw/recovery_20261201T141913_fstab_crypto.txt` | `/etc/fstab`、`/etc/recovery.fstab` 全文、crypto props | 0 |
| `raw/recovery_20261201T141939_build_identity.txt` | Evolution X 17 身份 props、`/system` 是 recovery ramdisk | 0 |
| `raw/recovery_20261201T142014_sysfs_sda_recovery.txt` | `uname`、`sda1..21` start/size、dm 设备在 recovery 不存在 | 0 |

**sha256 双方一致：`true`**（head `7ddd1af4…b3f2`、tail `ba83b154…28fb`，设备 `sha256sum` 与主机 `sha256sum` 逐字节相同）。

---

## 9. 设备状态与残余风险

- **设备仍在 Evolution X recovery，adb 可用**（本轮结束时再次 `adb -s <DEVICE_SERIAL> shell id` 仍 uid=0；未 reboot）。`/data` 未被挂载（`mount|grep data` 无输出），`/tmp/sda-*.img` 留在设备 tmpfs 中（可删、不影响）。
- 残余风险 / 待办：
  1. **`lpdump` group 明细仍 UNKNOWN**：需换用带 `lpdump` 的 recovery/TWRP，或在 Android 内 `lpdump`（root），或从 `rom/` 构建产物确认 group 配置；本轮按约束未自解析 super metadata。
  2. **尾部布局非标准**：备份条目在 `N−5` 而非 `N−2`；若后续用 `sgdisk`（标准 32/128 条目规则）重写 GPT，会把备份条目挪到 `N−2` 并把 `LastUsable` 改成 `N−3`，**与当前盘上布局不同**。任何写 GPT 的操作必须先备份 `sda-tail.img`（已有）并逐字段对比，否则可能在 30038011..30038015 留下两套不一致的元数据。
  3. **darwin 常量不能照抄 dipper**：8UD 的 `LastUsable=30038010`（比 dipper 的 30038013 小 3 LBA），`BLOCK_DARWIN_LAST=30038013` 会越界并压到备份条目数组；按当前盘面，`darwin_end` 必须 ≤ 30038010。
  4. **陈旧备份表**（LBA30038014，userdata first=26607616，暗示 100 GiB 历史区间）说明本盘曾被切分/回滚过；任何重新分区前应再确认 393216..26607615 区间当前归属（本表显示全属 userdata，与历史痕迹不同）。
  5. `/vendor/etc/fstab.qcom` 本轮无法现场复核（recovery 内 `/vendor` 未挂载），「无 `metadata_encryption`」结论沿用上一轮 Android 内采集值。