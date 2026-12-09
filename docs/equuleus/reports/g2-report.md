# G2 报告：/data 缩容 113.09 → 89.09 GiB + 原地改 GPT（userdata last_lba）

设备：equuleus / serial `<DEVICE_SERIAL>` / Evolution X recovery(root) → Android 17
执行时间：2026-12-01 14:26–14:51 (+08:00)
产物目录：`work/8ud-baseline/g2-backup/`

---

## 0. 结论

| 项 | 结果 |
|---|---|
| G-0 状态复核 | PASS（盘面与基线逐字节一致） |
| G-1 备份 | PASS（GPT 双侧 sha 一致；userdata gz `gzip -t` OK + 前 100 MiB 与设备逐字节比对一致） |
| G-2 缩 fs | PASS（29,644,795 → 23,353,344 blocks，e2fsck clean） |
| G-3 改 GPT | PASS（只改 idx21 last_lba 30038010 → 23746559；双条目 + 双头 CRC 重算；读回校验 16/16 通过） |
| G-4 回 Android | PASS（Android 17 启动；`df -h /data` = 87G；`/sys/block/sda/sda21/size` = 186,826,752；**GPT 未被 bootloader 改写**；两次重启均保持） |

---

## 1. G-0 门禁（写前复核）

| 断言 | 期望 | 实测 | 结果 |
|---|---|---|---|
| `adb -s <DEVICE_SERIAL> shell id` | uid=0 | `uid=0(root) … context=u:r:su:s0` | PASS |
| `mount \| grep -E 'data\|sda21'` | 空 | 空（rc=1） | PASS |
| `EFI PART` 位置 | byte 4096 | 4096（唯一命中） | PASS |
| `num_entries` / `sizeof` | 32 / 128 | 32 / 128 | PASS |
| `LastUsable` / `FirstUsable` | 30038010 / 6 | 30038010 / 6 | PASS |
| userdata first/last | 393216 / 30038010 | 393216 / 30038010 | PASS |
| `entries_crc32` | 0x1037001e | 0x1037001e（主备自校验均 PASS） | PASS |
| head/tail sha256 | 基线 | `7ddd1af4…` / `ba83b154…` 与 `gpt-authoritative/SHA256SUMS` 相同 | PASS |

原始输出：`g2-backup/pre/parse_g0.txt`

## 2. G-1 备份

见 `g2-backup/BACKUP-MANIFEST.md`。要点：

- GPT：`g2-head.img`(LBA0..33) `7ddd1af4…`、`g2-tail.img`(LBA30037982..30038015) `ba83b154…`，设备/主机 sha256 一致。
- userdata：`userdata-first89g.img.gz`，1,281,315,778 B，sha256 `a296feb5c721608b959188bce4116b8d6baef7e817e23174baef60677a1865c2`；`gzip -t` rc=0；解压前 100 MiB 与设备 `dd bs=1M count=100 | sha256sum` 同为 `55d109e9…` → 逐字节一致。耗时 816 s（设备侧 `gzip -1`，未退回主机端压缩）。
- 全程设备 `/tmp` 为 tmpfs，未占用设备存储。

## 3. G-2 缩 fs

| 步 | 命令 | rc | 关键输出 |
|---|---|---|---|
| 3.1 | `e2fsck -fn /dev/block/sda21` | 0 | `9921/7413760 files (6.1% non-contiguous), 1059270/29644795 blocks` |
| 3.2 | `e2fsck -f -y /dev/block/sda21` | 0 | 无修改（`EXIT_RC=0`） |
| 3.3a | `resize2fs -p /dev/block/sda21 23353344` | **1** | `Please run 'e2fsck -f /dev/block/sda21' first.` |
| 3.3b | `tune2fs -T 20310101000000 /dev/block/sda21` | 0 | `Last checked: Wed Jan  1 00:00:00 2031` |
| 3.3c | `resize2fs -p /dev/block/sda21 23353344` | **0** | pass2/3/4 → `The filesystem on /dev/block/sda21 is now 23353344 (4k) blocks long.`（约 2 s） |
| 3.4a | `tune2fs -l` | 0 | `Block count: 23353344`, `Filesystem state: clean` |
| 3.4b | `e2fsck -fn` | **4** | 仅 `[QUOTA WARNING] Usage inconsistent …` + `WARNING: Filesystem still has errors`（resize2fs 未同步 quota 记账，非结构性损坏） |
| 3.4c | `e2fsck -f -y` | 0 | `Update quota info for quota type 0/1/2? yes` → `FILE SYSTEM WAS MODIFIED` |
| 3.4d | `e2fsck -fn`（复检） | **0** | `9921/5840896 files (6.1% non-contiguous), 959520/23353344 blocks` |

**为何 3.3a 失败（重要，非 fs 问题）**：recovery 的 RTC 停在 1970-05-25，导致 superblock `s_lastcheck`(1970) < `s_mtime`(真实 2025 挂载时间)，resize2fs 的健全性检查因此拒绝执行。用 `tune2fs -T` 把 `time-last-checked` 置为 2031-01-01（纯元数据，不改任何布局/大小），随后 resize2fs 一次成功。未使用 `resize2fs -f` 跳过检查。

fs 用块：1,059,270 → 959,520 blocks（≈3.66 GiB）。

## 4. G-3 改 GPT

脚本：`g2-backup/patch_gpt.py`（`patch` / `verify` 两模式，23 项前置断言 + 不可变字段断言）。
在**写前最新读回**的主机镜像 `g2-head.img`/`g2-tail.img` 上修改（写前重新 dd 复核，sha 仍 = 基线）。

### 4.1 字段对照（改前 → 改后）

| 字段 | 主头 LBA1 改前 | 改后 | 备头 LBA30038015 改前 | 改后 |
|---|---|---|---|---|
| signature / revision / header_size | EFI PART / 0x00010000 / 92 | 同 | 同 | 同 |
| current_lba / backup_lba | 1 / 30038015 | 1 / 30038015 | 30038015 / 1 | 30038015 / 1 |
| first_usable_lba | 6 | **6（未变）** | 6 | 6 |
| last_usable_lba | 30038010 | **30038010（未变）** | 30038010 | 30038010 |
| disk_guid | 14ea3f12-81fb-97cf-248d-72acfc39d582 | 未变 | 同 | 未变 |
| partition_entry_lba | 2 | **2（未变）** | 30038011 | **30038011（未变）** |
| num_partition_entries / sizeof | 32 / 128 | 32 / 128 | 32 / 128 | 32 / 128 |
| partition_entries_crc32 | 0x1037001e | **0xaf9a98f2** | 0x1037001e | **0xaf9a98f2** |
| header_crc32 | 0x23057f22 | **0x0cdb0453** | 0x809417f4 | **0xaf4a6c85** |
| **idx21 userdata first/last** | 393216 / **30038010** | 393216 / **23746559** | 同 | 同 |

条目 sha256 变化集合 = `[21]`（其余 20 条逐条 sha256 不变）。分区长度 23,353,344 LBA = 95,655,297,024 B = 89.09 GiB。

### 4.2 写回（顺序：备份条目 → 备份头 → 主条目 → 主头；每步 `conv=notrunc` + `sync`）

```
dd if=/tmp/lba30038011.bin of=/dev/block/sda bs=4096 seek=30038011 count=1 conv=notrunc   rc=0
dd if=/tmp/lba30038015.bin of=/dev/block/sda bs=4096 seek=30038015 count=1 conv=notrunc   rc=0
dd if=/tmp/lba2.bin       of=/dev/block/sda bs=4096 seek=2       count=1 conv=notrunc   rc=0
dd if=/tmp/lba1.bin       of=/dev/block/sda bs=4096 seek=1       count=1 conv=notrunc   rc=0
```
未触碰 LBA30038012/13/14（读回比对：12/13 仍全零、14 陈旧条目数组 sha 前后相同 `4eb3de9bfd01f07e…`）。

### 4.3 读回校验（`dd` → pull → `patch_gpt.py verify`）

16/16 断言通过：userdata `last=23746559`、first 未变、仅 idx21 变化、主/备 entries_crc32 自校验 PASS 且相等（0xaf9a98f2）、主/备 header_crc32 PASS（0x0cdb0453 / 0xaf4a6c85）、主备条目逐字节相同、LastUsable 30038010、FirstUsable 6、entry_lba 2/30038011、num/size 32/128、disk_guid 未变、my/alt 互换保持、分区长度 23,353,344。
读回镜像 sha256 = `8f6ee35a…`(head) / `f031a18a…`(tail)，与主机预期改后镜像完全一致。

## 5. G-4 回 Android

| 检查 | 结果 |
|---|---|
| `adb devices -l` | `<DEVICE_SERIAL> device`（非 recovery） |
| `getprop ro.build.version.release` | 17 |
| `getprop sys.boot_completed` / `init.svc.bootanim` | 1 / stopped |
| `df -h /data` | `87G`（总 91,365,088 KiB；Used 1.7G / Avail 81G）→ 89.09 GiB 减去 ext4 overhead 后与预期一致 |
| `stat -f /data` | `blocks=22841272 bfree=22390583 files=5840896`（inode 总数与 resize2fs 后一致 → **fs 未被重建**） |
| 读写 | `touch /data/local/tmp/g2_ok` + 4 MiB dd + rm → WRITE_OK；重启后 RW_OK |
| `/sys/block/sda/sda21/size` | **186,826,752**（= 23,353,344 × 8） |
| `/proc/partitions` | `sda21 93413376` KiB = 95,655,297,024 B（同口径） |
| `/sys/block/sda/sda21/start` | 3145728（未变） |
| **GPT 是否被 bootloader 改写** | **否**（若被扩回应为 237,158,360；实测 186,826,752，且**连续两次重启后仍为 186,826,752**） |
| `getprop ro.boot.verifiedbootstate` | `green` |
| `ro.crypto.state` / `vold.has_quota` | `encrypted` / `1`（FBE 正常，/data 挂 `rw,seclabel,…,data=ordered`） |
| `ls /data/data` | **跑不了**：release 版（`ro.build.type=user`、`ro.debuggable=0`），`adb root` 无效、`su` 不存在，shell 访问 `/data/data` 被拒。替代证据：`stat -f /data` inode 数一致 + `/data` 挂载 rw + `df` 正常 |
| `dumpsys mount` | 可跑（输出见 `g4-6_dumpsys_mount.log`）；其中 `Internal storage (null) total size: 128000000000` 为磁盘级历史值，与分区口径无关 |
| `touch /data/local/tmp` | 通过（未出现 setup wizard / 需要格式化提示，属比预期更顺利） |

## 6. 执行顺序偏差（按要求单列）

- **设备写入顺序无偏差**：实际执行 G-0 → G-1（完整备份并完成全部校验）→ G-2（resize2fs 成功）→ G-3（写 GPT）→ G-4，与任务单门禁顺序一致。
- **有一处“看似越序”需澄清**：中途编排方曾判断「GPT 已被写回设备、处于 fs>分区 的非法中间态」。实测复核否定了该判断——`patch_gpt.py patch/verify` 的全部运行都是**主机侧演练**（输入 `g2-head.img`/`g2-tail.img` 副本，输出到 `dryrun/`、`g3-patched/`），从未 dd 到 `/dev/block/sda`。写前 14:44:5x 再取设备 head/tail sha256 仍 = 基线 `7ddd1af4…`/`ba83b154…`，`userdata last=30038010`，`entries_crc32=0x1037001e`，即 **GPT 在 G-3 之前一个字节都没改**，全程不存在非法中间态。
- **真正的偏差只有一处操作**：G-2 里为绕过 recovery RTC(1970) 导致的 resize2fs 健全性检查失败，执行了 `tune2fs -T` 修改 `s_lastcheck`。这是元数据（时间戳）修改，不改布局、不符 fs 结构、不影响 boot；未使用 `resize2fs -f`。已在此显式记录。
- **授权与决策记录（用户后续追加）**：用户表示 `/data` 内数据不重要 → 备份降级为非硬门禁、失败时不补跑、兜底改为 `mke2fs` 重建而非从 89 GiB 备份恢复。本次备份与 resize **都一次成功**，故 `mke2fs` 兜底与「放弃从备份恢复」的决策**均未实际执行**；决策理由：备份只覆盖 89.09 GiB 的新边界，无法还原旧 113.09 GiB fs，用它回滚必然不完整，且用户已声明数据不重要 → 重建比部分恢复更干净。

## 7. 原始输出索引

`g2-backup/` 下：`pre/parse_g0.txt`、`g2-1_e2fsck_fn.log`、`g2-2_e2fsck_fy.log`、`g2-2b_tune2fs_T.log`、`g2-3_resize2fs.log`、`g2-4_verify_after_resize.log`、`g2-4b_e2fsck_fix_quota.log`、`g2-4c_e2fsck_fn_after_quota_fix.log`、`g3-0_pre_sanity.*`、`g3-1_patch.log`、`g3-2_write.log`、`g3-3_readback.sha256`、`g3-4_verify_readback.log`、`g4-*`、`userdata-gz.sha256`、`pre100-{host,dev}.sha256`、`dryrun_patch.log`。