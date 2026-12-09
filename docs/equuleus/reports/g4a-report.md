# G4a 报告 —— 在 8UD（equuleus, serial `<DEVICE_SERIAL>`）GPT 中新建 darwin 分区

**结论：G4a 成功。** 仅新增 1 条 GPT 条目（idx22 = `darwin`），idx1–21、userdata 文件系统、
`LastUsable`/`num_entries`/`disk_guid` 全部未变；Android 17 正常回到 `device` 并完成开机，
userdata 尺寸与 `/data` 容量不变，内核已生成 `sda22` 与 `by-name/darwin` 软链。

执行时间：2026-12-01 15:42–15:56（主机本地）。全程无 `fastboot`、无 `sgdisk`、无格式化、
未向任何分区写内容、未触碰 LBA30038012/13/14。

---

## 1. 门禁结果总览

| 门禁 | 内容 | 结果 | 关键证据 |
|---|---|---|---|
| **G-0** | 进入 recovery 并复核基线 | **PASS** (21/21 断言) | `id`=uid=0；`entries_crc32=0xaf9a98f2`；idx21 `393216..23746559`；idx22 全零 |
| **G-1** | 备份 pre head/tail | **PASS** | 主机/设备 sha256 双方一致（下 §3） |
| **G-2** | 改 GPT（主机演练 + 设备 4 次单 LBA 写） | **PASS** (27/27 前置断言) | 4 次 `dd` 全部 rc=0，`sync` rc=0 |
| **G-3** | 读回校验 | **PASS** (28/28 断言) | 仅 LBA1/2/30038011/30038015 变化 |
| **G-4** | 回 Android 验证 | **PASS** | boot_completed=1 / rel=17 / sda21 未变 / `/data` 87G / sda22 已出现 |

---

## 2. G-0 基线复核（写入前）

recovery 下 `dd` 取 LBA0..33 → `pre-head.img`，LBA30037982..30038015 → `pre-tail.img`。
`python3 g0_assert.py pre-head.img pre-tail.img` → 21 项断言全部 OK：

- `EFI PART` @ byte 4096；`num_entries=32`、`sizeof=128`、`FirstUsable=6`、`LastUsable=30038010`（主/备一致）
- 主头 `header_crc32=0x0cdb0453` PASS，备头 `0xaf4a6c85` PASS
- `entries_crc32=0xaf9a98f2`（主/备相等且各自自校验 PASS）—— 与 G2 完成值一致
- `disk_guid=14ea3f12-81fb-97cf-248d-72acfc39d582`；`entry_lba` 主 2 / 备 30038011；my/alt 1↔30038015 互换
- 非空条目 21 条；idx21 `userdata` `first=393216`、`last=23746559`（G2 结果）
- **idx22 为全零空条目**（128 B 全 0），无既有 `darwin`，无条目占用目标 unique GUID

补充交叉验证：`g2-backup/post-head.img` 的 sha256 = `8f6ee35a…`，**与本次 `pre-head.img` 完全相同**，
即写入前的 GPT 与 G2 已验证的收尾状态逐字节一致，中间未被 bootloader 改写。

## 3. G-1 备份（`work/8ud-baseline/g4a-backup/`）

| 文件 | 大小 | sha256（主机） | sha256（设备） | 一致 |
|---|---|---|---|---|
| `pre-head.img` | 139264 | `8f6ee35a76221c2a3ac8e38bbdfa84aee728f00b777c78d916fc1378de566b65` | 同 | ✅ |
| `pre-tail.img` | 139264 | `f031a18a52de13125215a66668766dec67c7017a65ce46446a5fd96d69adfe57` | 同 | ✅ |

`g2-backup/` 40 个文件全部保留未删（`g2-head.img` `7ddd1af4…`、`g2-tail.img` `ba83b154…`、
`post-head.img` `8f6ee35a…`、`post-tail.img` `f031a18a…` 均已复核）。

## 4. G-2 改前 / 改后对照

### 4.1 条目 idx22（唯一改动）

| 字段 | 改前 | 改后 |
|---|---|---|
| type_guid | （空条目，全零） | `7c3457ef-0000-11aa-aa11-00306543ecac`（Apple APFS） |
| unique_guid | — | `3cdc8b69-b6e7-4b79-af24-872059ea940b` |
| unique 原始字节 | — | `69 8b dc 3c e7 b6 79 4b af 24 87 20 59 ea 94 0b` |
| first_lba | — | `23746560` |
| last_lba | — | `30038010`（= LastUsable） |
| attributes | — | `0x0000000000000000` |
| name | — | `darwin`（UTF-16LE） |

- unique 字节由 `uuid.UUID(...).bytes_le` 生成并**打印核对**，与 `work/hackios/xnuloader/loader.c:1572`
  `BLOCK_DARWIN_UNIQ { 0x3cdc8b69, 0xb6e7, 0x4b79, {0xaf,0x24,0x87,0x20,0x59,0xea,0x94,0x0b} }` 逐字节相同；
  往返校验 `str(UUID(bytes_le=ub)) == "3cdc8b69-…-940b"` PASS。
- 长度 = 6,291,451 LBA = 25,769,783,296 B = **24.00 GiB**；末 LBA 恰等于 `LastUsable`。

### 4.2 分区名与参考实现核对（任务要求）

两处源码互相印证，均为 **`darwin`**，与任务给定值一致，无需更正：

1. `work/hackios/xnuloader/loader.c:1913` — `static const char name[] = "darwin";`（`block_is_darwin()` 用它逐字节比对
   UEFI 报出的分区名，并额外校验 type GUID、unique GUID、first/end LBA、unit、block_size/blocks）。
2. 参考仓库 `tools/partition/partition-darwin.py` — 写条目用
   `uuid.UUID(APFS_TYPE).bytes_le + ident.bytes_le + struct.pack('<QQQ', start, end, 0) + 'darwin'.encode('utf-16-le').ljust(72, b'\0')`，
   与本次生成方式逐字段同构（本次 128 B 条目已被 G-3 断言与期望值逐字节相等）。

> 另注：`BLOCK_DARWIN_FIRST=23746560` / `BLOCK_DARWIN_LAST=30038010` 与本次条目完全吻合，
> loader 的 `bp->blocks != LAST - FIRST + 1` 检查亦将得到 6,291,451。

### 4.3 头部与 CRC 变化

| 字段 | 改前 | 改后 |
|---|---|---|
| `entries_crc32`（主/备） | `0xaf9a98f2` | **`0x324d3cc1`** |
| 主 `header_crc32`（LBA1） | `0x0cdb0453` | **`0x70f31a81`** |
| 备 `header_crc32`（LBA30038015） | `0xaf4a6c85` | **`0xd3627257`** |

保持不变（脚本内断言 + G-3 复核）：`FirstUsable=6`、`LastUsable=30038010`、
`partition_entry_lba` 主 2 / 备 30038011、`num_entries=32`、`sizeof_entry=128`、
`disk_guid`（主备一致）、`revision`、`header_size`、`current_lba/backup_lba` 互换关系。

### 4.4 写回顺序（全部 `conv=notrunc` + `sync`，单 LBA 4 KiB 对齐写）

1. `LBA30038011`（备份条目）→ `dd` 1+0 records, rc=0
2. `LBA30038015`（备份头）→ rc=0
3. `LBA2`（主条目）→ rc=0
4. `LBA1`（主头）→ rc=0
5. 末尾 `sync; echo sync_rc=$?` → `sync_rc=0`

写入前把 4 个 blob `adb push` 到 `/tmp/` 并比对设备端 sha256，与主机完全一致后才写。

## 5. G-3 读回校验（重新 dd 后）

`python3 patch_darwin.py verify pre-head.img pre-tail.img post-head.img post-tail.img` → **28 项断言全 OK**：

- idx22：type APFS ✅ / unique ✅（含 raw 字节）/ `first=23746560` / `last=30038010` / `attrs=0` / `name=darwin`；
  整条 128 B 与期望产物**逐字节相同**
- **仅 idx22 变化**（sha256 变化 idx=`[22]`）；idx1–21 条目数组与备份**逐字节未变**
- 非空条目数 22；`entries_crc32` 主备相等且与主机计算值同为 `0x324d3cc1`；
  主 `header_crc32` `0x70f31a81` PASS、备 `0xd3627257` PASS；主/备条目数组逐字节相同
- `LastUsable` 仍 `30038010`、`FirstUsable` 仍 `6`、`entry_lba` 2/30038011、`num_ent/size=32/128`、`disk_guid` 未变
- **无空洞无重叠**：idx21 `last=23746559` + 1 == idx22 `first=23746560`；darwin 末 LBA == LastUsable

LBA 级差异明细（证明改动面最小）：

```
head  变化 LBA = [1, 2]              (LBA1 仅 8 B 变: header_crc32@16 + entries_crc32@88)
tail  变化 LBA = [30038011, 30038015] (LBA30038011 仅 42 B 变 = darwin 条目非零字节)
LBA30038012/13/14 未变: True        ← 陈旧条目数组 30038014 未被触碰
写回内容 == 主机演练产物: head True / tail True
```

## 6. G-4 回 Android 验证

`adb -s <DEVICE_SERIAL> reboot` → 120 s 后 `adb devices -l` 显示 `device`（非 recovery），回到 Android 17。

| 检查 | 期望 | 实测 | 结果 |
|---|---|---|---|
| `sys.boot_completed` | 1 | `1` | ✅ |
| `ro.build.version.release` | 17 | `17` | ✅ |
| `/sys/block/sda/sda21/size` | 186,826,752 | `186826752` | ✅ userdata 未被改 |
| `df -h /data` | ≈87G | `/dev/block/sda21 87G 1.6G 81G 3%` | ✅ |
| `/data` 读写测试 | ok | `echo ok > …; cat` → `ok`；`rm` → `RW_OK` | ✅ |
| `ls /dev/block/by-name/ \| grep darwin` | 记录 | `darwin -> /dev/block/sda22`（已生成软链） | 记录 |
| `ls /sys/block/sda/ \| grep sda22` | 记录 | `sda22`（已生成） | 记录 |

**darwin 设备节点：已出现**（`by-name/darwin -> /dev/block/sda22`，`/sys/block/sda/sda22`）。

额外换算核对（读自 sysfs，均为 512 B 扇区口径）：

```
/sys/block/sda/sda22/start = 189972480 = 23746560 * 8   ✅
/sys/block/sda/sda22/size  =  50331608 = 6291451 * 8    ✅ (= 25,769,783,296 B = 24 GiB)
/proc/partitions(KiB) sda22 = 25165804 KiB              ✅ 同值
by-name/userdata -> /dev/block/sda21；by-name/darwin -> /dev/block/sda22
```

> 关于「预期两种可能」：本机实际落在**内核已识别**一侧 —— 内核在启动扫描 GPT 时读到新条目，
> ueventd 生成 `sda22` 与 `by-name/darwin`。这本身即证明新 GPT 已被内核按盘上内容解析成功。
> （Android 侧 `adb shell` 为 `shell` uid 2000，`dd /dev/block/sda` 被 SELinux 拒绝，
> 故未能从 Android 再取原始 GPT 字节做主机侧复核；该复核已在 recovery 下完成，见 §5。）

## 7. 产物清单（`work/8ud-baseline/g4a-backup/`）

```
pre-head.img  pre-tail.img                 # G-1 备份（34 LBA 各一）
post-head.img post-tail.img                # G-3 读回镜像
write/lba1.bin write/lba2.bin write/lba30038011.bin write/lba30038015.bin   # 实写 blob
dryrun/g4a-head-patched.img dryrun/g4a-tail-patched.img                    # 主机演练产物（与写回逐字节相同）
dryrun/patch-manifest.json                 # 改动前后 sha/CRC 清单
gpt_lib.py patch_darwin.py g0_assert.py    # 解析库 / 改+校验脚本 / G-0 基线断言
SHA256SUMS                                 # 13 项，sha256sum -c 全 成功
logs/                                      # g0-* g2-* g3-* g4-* 每步原始输出
```

## 8. 回退方法（若后续需要撤销 G4a）

GPT 区域已被完整备份，回退 = 把 4 个 LBA 写回 pre 状态（顺序与写入相反：主头→主条目→备份头→备份条目）：

```bash
cd work/8ud-baseline/g4a-backup
adb -s <DEVICE_SERIAL> reboot recovery && sleep 60 && adb -s <DEVICE_SERIAL> shell id   # 确认 uid=0
adb -s <DEVICE_SERIAL> push pre-head.img /tmp/pre-head.img
adb -s <DEVICE_SERIAL> push pre-tail.img /tmp/pre-tail.img
H=/tmp/pre-head.img; T=/tmp/pre-tail.img
adb -s <DEVICE_SERIAL> shell "dd if=$H of=/dev/block/sda bs=4096 skip=1  seek=1        count=1 conv=notrunc; sync"
adb -s <DEVICE_SERIAL> shell "dd if=$H of=/dev/block/sda bs=4096 skip=2  seek=2        count=1 conv=notrunc; sync"
adb -s <DEVICE_SERIAL> shell "dd if=$T of=/dev/block/sda bs=4096 skip=29 seek=30038011 count=1 conv=notrunc; sync"  # 29 = 30038011-30037982
adb -s <DEVICE_SERIAL> shell "dd if=$T of=/dev/block/sda bs=4096 skip=33 seek=30038015 count=1 conv=notrunc; sync"  # 33 = 30038015-30037982
```

回退后应复核：`entries_crc32` 回到 `0xaf9a98f2`、主 `header_crc32=0x0cdb0453`、备 `0xaf4a6c85`、
`sha256(pre-head/img)` 与设备读回一致。**注意 LBA30038014（陈旧条目数组）既未在 G4a 改动、
也不应在回退时改动**——上文 pre 备份中的该 LBA 与设备现值本就相同，写回它是幂等的，但无必要。

> 更上层的完全回退（把 userdata 恢复到 30038010）不属于本任务，见 `g2-report.md` 的回退章节；
> G4a 未改 userdata 任何字节，`/data` 内容与 G2 完成后一致。

## 9. 后续阶段注意（不属于 G4a）

- `boot-equuleus.img`（G4b 产物）的刷入测试是后续阶段，本任务**未**刷任何镜像。
- loader 的 `block_is_darwin()` 会额外校验 `bp->unit == 0`、`block_size == 4096`、
  `blocks == 6291451`、`bio->media->read_only == 0`，这些需在 UEFI 侧实测确认（本任务无 UEFI 环境）。
- darwin 分区内**尚无任何内容**（未格式化、未写 cryptexes）；`BLOCK_WRITE_FIRST=2042368` 之前的
  保护逻辑待写入阶段验证。