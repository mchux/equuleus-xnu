# T2 复核：sda 的 GPT LBA 口径（512 vs 4096）与 dipper patch 的 BLOCK_DARWIN_* 口径

> 全程只读。设备侧只执行 `cat`/`ls`/`dd ... 2>&1`（shell uid 2000，**未** `adb root`，未做任何写操作）。
> 未修改 `facts.md` 与 `diff-vs-dipper.md`；本文是新增的纠正文件。
> 设备：`<DEVICE_SERIAL>`，`ro.product.device=equuleus`（Mi 8 UD/Pro，sdm845），Kernel `4.9.337-ZC_J1an9-V1.60`。

---

## 0. 结论摘要（先给判定）

| 问题 | 判定 | 置信 |
|---|---|---|
| sda 的 GPT LBA 口径 | **4096 B / LBA**（= `queue/logical_block_size`），**不是** 512 B | **高**（内核源码 + dipper 实测布局双重闭环） |
| pi 的「尾部只有 40×512 B，装不下 33 LBA 备份 GPT」反证 | **前提有误**，不成立：该反证同时用了两个错前提（① 备份表按 128 条目/512 B 计 32 扇区；② 把 512 B LBA 的保留量套到 4 KB LBA 上）。Qualcomm 表是 **32 条目**，在 4096 B LBA 下整张条目数组只占 **1 个 LBA**，尾部保留只需 **2 LBA**（条目 1 + 头 1），8UD 尾部 5 LBA **正好装下**，自洽 | 高 |
| dipper `BLOCK_DARWIN_LAST=30038013` 是否会压掉备份 GPT | **不会**。它等于 `LastUsableLBA = N − 2 − table_sectors = 30038016 − 3`，其后 2 个 LBA（30038014 条目 / 30038015 头）正好是备份 GPT | 高 |
| `BLOCK_DARWIN_*` 的单位 | **4096 B / LBA**（与 `UFS_DARWIN_BLOCKS` 同单位；块数×4096 = 24 GiB，与 patch 注释「24 GiB」一致） | 高 |
| 8UD 重算口径 | 必须用 **4096 B LBA**；`LBA4K = sysfs_start_512 / 8`；`LAST = N − 3 = 30038013`（当 `num_partition_entries=32`） | 高（除 `num_partition_entries` 一项待 root 确认，见 A.7） |
| 8UD 与 dipper 的常量 | **完全相同**：`N = 30038016`（两者盘字节数都是 123,035,713,536 B）、`userdata start = 393216`，故 24 GiB darwin 的 `FIRST/LAST/BLOCKS = 23746560/30038013/6291454` 可原样沿用 | 高 |
| 无法取到的项 | `num_partition_entries`、`last_usable_lba`、`first_usable_lba` 等头部字段**实测值 UNKNOWN**（`/dev/block/sda` 权限 `brw------- root root`，`dd` 被 SELinux `gpt_block_device` 拒绝，需 root/授权） | — |

---

## 1. 任务 A：核实 8UD 的真实口径

### A.1 原样重读 `raw/20261201T135427_sda_queue_attrs.txt`（全文，逐行）

该文件共 6 行、29 字节，**无标签**（这是上轮误读的根源）：

```
$ cat -A raw/20261201T135427_sda_queue_attrs.txt
4096$
4096$
240304128$
0$
8192$
0$
$ wc -c  → 29
```

**行 → 字段的对应关系不是猜的**：从上一轮采集 agent 的 run log 中还原出生成该文件的原始命令（`tmp/pi-subagents-uid-1000/async-subagent-runs/61995281-.../events.jsonl`）：

```sh
adb -s $D shell 'cat /sys/block/sda/queue/logical_block_size;
                 cat /sys/block/sda/queue/physical_block_size;
                 cat /sys/block/sda/size;
                 cat /sys/block/sda/queue/rotational;
                 cat /sys/block/sda/queue/optimal_io_size;
                 cat /sys/block/sda/removable' > ${TS}_sda_queue_attrs.txt
```

即：

| 行 | 路径 | 值 |
|---|---|---|
| 1 | `/sys/block/sda/queue/logical_block_size` | **4096** |
| 2 | `/sys/block/sda/queue/physical_block_size` | **4096** |
| 3 | `/sys/block/sda/size` | **240304128**（单位恒为 512 B 扇区） |
| 4 | `/sys/block/sda/queue/rotational` | 0 |
| 5 | `/sys/block/sda/queue/optimal_io_size` | 8192 |
| 6 | `/sys/block/sda/removable` | 0 |

**没有读串设备**：路径全部硬写 `/sys/block/sda/...`。补采（下节）显示 **6 个 LUN 全部报 4096**，所以即便读串了别的 LUN 也是同一数值。

### A.2 补采（只读，带标签）——`raw/20261201T140644_lba_units_probe_all_luns.txt`

| 设备 | size(512 扇区) | logical | physical | minimum_io | optimal_io | rotational | discard_gran | alignment_offset |
|---|---|---|---|---|---|---|---|---|
| sda | 240304128 | **4096** | 4096 | 8192 | 8192 | 0 | 4096 | 0 |
| sdb | 16384 | 4096 | 4096 | 8192 | 8192 | 0 | 4096 | 0 |
| sdc | 16384 | 4096 | 4096 | 8192 | 8192 | 0 | 4096 | 0 |
| sdd | 65536 | 4096 | 4096 | 8192 | 8192 | 0 | 4096 | 0 |
| sde | 9437184 | 4096 | 4096 | 8192 | 8192 | 0 | 4096 | 0 |
| sdf | 65536 | 4096 | 4096 | 8192 | 8192 | 0 | 4096 | 0 |
| dm-0…dm-43 | — | 4096 | — | — | — | — | — | — |

- `alignment_offset = 0`（盘与全部分区）。
- `sda*` 每个分区的 `start`/`size`（512 单位）与 `/sys/block/sda/sda*/partition` 全部实测写入该 raw 文件；**注意 `partition_name` 属性在本机不存在**（`/sys/block/sda/sdaN/partition_name` → ENOENT），上轮的 PARTNAME 来自别的路径。
- UFS 控制器 `/sys/devices/platform/soc/1d84000.ufshc` 仅暴露 `clkgate_*`/`hibern8_*`/`latency_hist`/`max_bus_bw`/`rpm_lvl`/`spm_lvl`，**没有** bLogicalBlockSize 类属性；`host0/` 不可列（`ls` 只给出 host0 名字，无子属性可读）→ UFS 描述符层面的 LBS 佐证 **UNKNOWN**（需 root/debugfs）。
- `lpdump` 在本机 `Failed to read metadata.`（`raw/20261201T135427_lpdump_default.txt`），与本问题无关。

### A.3 决定性证据：内核如何解释 GPT 的 LBA 单位（不靠推测，靠源码 + 实测内核版本）

设备实测内核：`Linux localhost 4.9.337-ZC_J1an9-V1.60 #5 SMP PREEMPT ... aarch64`。
拉取同版本上游 `block/partitions/efi.c`（stable v4.9.337）关键三处：

```c
/* last_lba(): 内核认为“最后一个 LBA” = 字节数 / 设备逻辑块大小 − 1 */
static u64 last_lba(struct block_device *bdev)
{
	return div_u64(bdev->bd_inode->i_size, bdev_logical_block_size(bdev)) - 1ULL;
}

/* read_lba(): LBA → 512 扇区索引的换算系数 = bdev_logical_block_size / 512 */
sector_t n = lba * (bdev_logical_block_size(bdev) / 512);

/* efi_partition(): GPT 里的 LBA 数值 × ssz 才落到 sysfs 的 512 扇区值 */
unsigned ssz = bdev_logical_block_size(state->bdev) / 512;   /* = 8 */
put_partition(state, i+1, start * ssz, size * ssz);
```

（主分支 `block/partitions/efi.c` 现在写作 `queue_logical_block_size(state->disk->queue)`，语义相同。）

推论链，全部可验：

1. 本机 `logical_block_size(sda) = 4096` → `ssz = 8`，`last_lba = 240304128×512/4096 − 1 = 30038015`。
2. 内核能成功建立起 21 个分区（`/sys/block/sda/sda1..sda21` + `by-name` 软链 91 项）说明：内核在 **字节偏移 4096**（= LBA1×4096）读到 `EFI PART` 且 92 字节头 CRC 通过、`my_lba == 1`、条目表在 **字节偏移 8192**（LBA2×4096）且数组 CRC 通过。
3. 若盘上的 GPT 是用 512 B LBA 写的（表头在字节 512、条目在字节 1024），内核会在字节 4096 读到第 8 个条目（全零/垃圾）→ 签名不符 → **一个分区也建不起来**。实测有 21 个分区 → **盘上 GPT 的 LBA 单位必然是 4096 B**。
4. 同理 `sysfs_start_512 = GPT_LBA × 8`，故 **`GPT_LBA = sysfs_start_512 / 8`**。

### A.4 自洽性两张算式表（`raw/20261201T141110_lba_units_selfconsistency_calc.txt`，脚本同目录 .py）

约定：`N` = 总 LBA 数；`ts` = 分区条目数组占用的 LBA 数 = `ceil(num_entries × 128 / LBA字节)`；头部与数组的尾保留 = `ts + 1`；`LastUsable = N − 2 − ts`。
Qualcomm 表 `num_entries = 32`（dipper 实测证据见 B.2）→ 4096 B LBA 下 `ts = ceil(32×128/4096) = 1`，512 B LBA 下 `ts = ceil(4096/512) = 8`。

#### 表 X（口径 X = 512 B / LBA）

| 设备 | N | ts | LastUsable = N−2−ts | 最末分区 end LBA | ≤ LastUsable? | 分区后剩余 | 备份 GPT 需要 | 装得下? |
|---|---|---|---|---|---|---|---|---|
| sda | 240304128 | 8 | 240304118 | 240304087 | ✓ | 40 LBA = 20,480 B | 9 LBA = 4,608 B | 勉强 ✓ |
| sdb | 16384 | 8 | 16374 | 15407 | ✓ | 976 | 9 | ✓ |
| sdc | 16384 | 8 | 16374 | 15407 | ✓ | 976 | 9 | ✓ |
| sdd | 65536 | 8 | 65526 | 6191 | ✓ | 59,344 | 9 | ✓ |
| sde | 9437184 | 8 | 9437174 | 9306111 | ✓ | 131,072 | 9 | ✓ |
| sdf | 65536 | 8 | 65526 | 49151 | ✓ | 16,384 | 9 | ✓ |

> pi 的算法用的是 `sgdisk` 默认的 **128 条目**（128×128/512 = 32 扇区 → 保留 33 LBA）。本机表是 Qualcomm 的 **32 条目**，512 B 口径下保留只需 9 LBA。**pi 的「33 LBA」前提不适用于本机**（也见 A.7 的保留项）。

#### 表 Y（口径 Y = 4096 B / LBA，即内核实际口径）

| 设备 | N = size512/8 | ts | LastUsable = N−2−ts | 最末分区 end LBA | ≤ LastUsable? | 分区后剩余 | 备份 GPT 需要 | 装得下? | 全部 start/size 可被 8 整除? |
|---|---|---|---|---|---|---|---|---|---|
| **sda** | **30038016** | 1 | **30038013** | **30038010**（userdata） | **✓** | **5 LBA = 20,480 B** | **2 LBA = 8,192 B** | **✓（另余 3 个可用 LBA）** | ✓ 21/21 |
| sdb | 2048 | 1 | 2045 | 1925 | ✓ | 122 | 2 | ✓ | ✓ |
| sdc | 2048 | 1 | 2045 | 1925 | ✓ | 122 | 2 | ✓ | ✓ |
| sdd | 8192 | 1 | 8189 | 773 | ✓ | 7418 | 2 | ✓ | ✓ |
| sde | 1179648 | 1 | 1179645 | 1163263 | ✓ | 16,384 (=67,108,864 B) | 2 | ✓ | ✓ |
| sdf | 8192 | 1 | 8189 | 6143 | ✓ | 2048 | 2 | ✓ | ✓ |

**sda 的尾部字节级对账（口径 Y）**：

```
userdata: start 3145728/8 = 393216，size 237158360/8 = 29644795（整除，非 .875）
          end LBA = 393216 + 29644795 − 1 = 30038010
尾部 = 30038016 − 30038011 = 5 LBA = 20,480 B
       = [30038011..30038013] 3 个可用 LBA（12,288 B，与 LastUsable=30038013 之间的自由空间）
       + [30038014] 备份条目数组 1 LBA（32×128 = 4096 B，恰好填满）
       + [30038015] 备份 GPT 头 1 LBA（= AlternateLBA = last_lba = N−1）
```

**结论句（形如要求）**：
> **sda 的 GPT 布局口径 = 4096 B/LBA，依据 = ① 设备 `queue/logical_block_size = 4096`（实测、带标签复核，见 A.2）；② 内核 4.9.337 `block/partitions/efi.c` 用 `bdev_logical_block_size()` 作为 GPT 的 LBA 单位（`last_lba()`/`read_lba()`/`efi_partition()` 的 `ssz`），而本机确实成功解析出 21 个分区，等价于「字节 4096 处的表头 CRC、字节 8192 处的条目数组 CRC 均通过」，故盘上 GPT 只能按 4096 B LBA 编号；③ 在该口径下 `LastUsable = N−3 = 30038013 ≥ userdata 末 LBA 30038010`，尾部 5 LBA 恰好 = 3 自由 + 1 条目 + 1 头，字节与结构双重自洽；④ sysfs 的 `start/size`（512 单位）全部可被 8 整除（21/21），即 `GPT_LBA = sysfs512/8` 无余数。**

补充（不是决定性的，但方向一致）：口径 Y 下第一个分区 `switch` 落在 LBA 6，与 Qualcomm 惯例 `FirstUsableLBA = 6`（LBA0 pMBR / LBA1 主头 / LBA2 条目 / LBA3–5 留空）**零空隙对齐**；口径 X 下 `switch` 在 LBA 48，与 LBA34/42 之间存在 14/6 个 LBA 的无解释空隙。

### A.5 sda 全表（口径 Y，供后续直接引用）

完整表见 `raw/20261201T141110_lba_units_selfconsistency_calc.txt`；要点：

| name | LBA(4K) start | size | end |
|---|---|---|---|
| switch | 6 | 4 | 9 |
| ssd | 10 | 8 | 17 |
| bk01 | 18 | 110 | 127 |
| bk02…bk04 | 128 / 192 / 512 | 64 / 64 / 512 | 191 / 255 / 1023 |
| misc / logfs / oops | 1024 / 2048 / 4096 | 1024 / 2048 / 4096 | 2047 / 4095 / 8191 |
| devinfo / bk05 | 8192 / 12288 | 4096 / 4096 | 12287 / 16383 |
| persist / persistbak / logdump | 16384 / 32768 / 49152 | 16384 ×3 | 32767 / 49151 / 65535 |
| minidump / cust | 65536 / 98304 | 32768 / 212992 | 98303 / 311295 |
| recovery / cache | 311296 / 327680 | 16384 / 65536 | 327679 / 393215 |
| **userdata** | **393216** | **29644795** | **30038010** |
| （无分区） | 30038011…30038013 | 3 | LastUsable |
| 备份条目 / 备份头 | 30038014 / 30038015 | 1 / 1 | — |

### A.6 8UD「矛盾」的真实成因（不是内核解析错误，也不是读串设备）

矛盾的唯一来源是**上轮把「512 单位」与「GPT LBA」混用**，具体三处：

1. **尾保留量套错口径**：33 LBA 保留属于「512 B LBA + 128 条目」的 sgdisk 默认世界。本机是「4096 B LBA + 32 条目」→ 整张 4096 B 条目数组只占 1 个 LBA，保留 = 2 LBA。
2. **用「末扇区（含）」除以 8**：`240304087/8 = 30038010.875` 是「把 last sector index 当成长度」的产物；正确换算是 **end-exclusive**：`240304088/8 = 30038011`（整除）。
3. 由此派生的「非 8 对齐」「无实用空间」等说法均不成立（详见 §3）。

**若仍要把两种可能成因写在案（任务 A.5 的要求）**——现在只剩一种「人为错误」路径，且只有一种会真损坏数据：

| 成因 | 是否本机现实 | 后果 |
|---|---|---|
| (i) 内核按 `bdev_logical_block_size` 解析、bootloader 按 512 写入 | **否**（若成立内核建不出分区，与 21 个分区实测矛盾） | 若发生，内核视图与盘上视图不一致；用它写 GPT 会写到「错位 8 倍」的位置 |
| (ii) sysfs 读数来源误读（无标签文件 + 字段顺序靠记忆） | **本轮已排除**（A.1 用原始命令复原了字段顺序，A.2 带标签复采一致） | 只是文档错误，可纠正 |
| **(iii) 人把 512 单位数值当作 GPT LBA 去喂 sgdisk** | **这是本机唯一真实风险** | **会损坏数据**：(1) 把 512 单位值直接当 GPT LBA：`3145728`（userdata start, 512）会被当成 LBA 3145728 写入 → 实际落在字节 `3145728×4096 = 12.9 GB`，**正好在 userdata 数据区内部** → 覆盖 ext4 元数据/数据；(2) 反向把 4K LBA 乘 8（`23746560×8 = 189972480`）→ 超过 `N−1 = 30038015`，sgdisk 直接报错拒绝（**安全失败**）；(3) 用「512 口径的末 LBA」`240304087` 当分区 end → 越界被拒（安全）。故所有 LBA 常量必须声明单位，并在写入前用 `Kernel Node Bytes = LBA数 × 4096` 交叉校验（dipper 工具正是这么做的，见 B.2）。 |

### A.7 仍为 UNKNOWN 的两项（诚实标注，不填推测值）

raw GPT 无法直读，证据：`raw/20261201T141027_lba_units_raw_gpt_attempt.txt`

```
brw------- 1 root root u:object_r:gpt_block_device:s0      /dev/block/sda
dd if=/dev/block/sda bs=4096 count=1  →  dd: /dev/block/sda: Permission denied
```

- `num_partition_entries` = **UNKNOWN**（需 root 或 recvery 读字节 80..83）。
  - 若 = **32** → `ts=1`，`LastUsable = 30038013`（= dipper 值；此时 userdata 末尾留 3 个可用 LBA）。**这一支与 dipper 同族 bootloader、且 userdata 末 LBA 30038010 恰好距 LastUsable 3 LBA（符合 dipper 工具 `0 ≤ last − userdata_end < 256` 的实测形态），是主推支。**
  - 若 = **128** → `ts=4`，`LastUsable = 30038010`（恰好 = 当前 userdata 末 LBA，尾保留 5 LBA 全给备份 GPT，零余量）。
  - 两支都**不改变 A.3/A.4 的 4096 B/LBA 结论**，只影响 `BLOCK_DARWIN_LAST` 取 30038013 还是 30038010（差 3 LBA = 12,288 B）。
- `first_usable_lba`、`disk_guid`、各分区 type/uniq GUID = **UNKNOWN**（同上原因）。

**确认命令（需用户另行批准 root 或进 recovery，勿由本任务执行）**：

```sh
dd if=/dev/block/sda bs=4096 skip=1 count=1 2>/dev/null | \
  od -A d -t x1 | sed -n '1,6p'
# offset 40..47 = first_usable_lba, 48..55 = last_usable_lba, 72..79 = entry_lba,
# offset 80..83 = num_partition_entries, 84..87 = sizeof_partition_entry
```

---

## 2. 任务 B：反推 dipper patch 的 `BLOCK_DARWIN_*` 口径

仓库：`<WORKSPACE>/tmp/pi-github-repos/runtime-tUh3Gc/a1a619b3dbb62810cc2184c4a5ce6f06e7b63929beb594752e5d5e44c9069009`（HEAD `5fcd752`）。

### B.1 源码原文与上下文（含文件:行号）

`patches/hackios-kernel.patch` 第 2036–2044 行（`awk` 带行号原样贴出，`-`/`+` 为 diff 两侧）：

```
2036:  #define BLOCK_WRITE_FIRST  2042368ULL                  /* darwin's blocks of 4096: past both cryptexes */
2037: -#define BLOCK_DARWIN_FIRST 25374720ULL                 /* its first and last LBA of unit 0, as the GPT has them */
2038: -#define BLOCK_DARWIN_LAST  30617594ULL
2039: +/* Mi 8 (dipper): darwin is #22 of LUN 0, 24 GiB, made in EXP-0037 (upstream's phone: 25374720..30617594, uniq FD6854AD-...) */
2040: +#define BLOCK_DARWIN_FIRST 23746560ULL                 /* its first and last LBA of unit 0, as the GPT has them */
2041: +#define BLOCK_DARWIN_LAST  30038013ULL
2042:  #define BLOCK_DARWIN_TYPE  { 0x7c3457ef, 0x0000, 0x11aa, { 0xaa, 0x11, 0x00, 0x30, 0x65, 0x43, 0xec, 0xac } }
2043: -#define BLOCK_DARWIN_UNIQ  { 0xfd6854ad, 0x24aa, 0x4fc3, { 0x94, 0xfe, 0x29, 0x01, 0x16, 0x85, 0x8d, 0x68 } }
2044: +#define BLOCK_DARWIN_UNIQ  { 0, 0, 0, { 0, 0, 0, 0, 0, 0, 0, 0 } } /* public export: device GUID removed */
```

**注释声称的单位**：字面只有 "as the GPT has them"（与 GPT 里的 LBA 数值一致），**没有在注释里写 512/4096**。单位必须由旁证确定：
- 同一段 `BLOCK_WRITE_FIRST` 的注释**显式**写 "darwin's blocks of 4096"——同文件内「块」即 4096 B。
- 新增注释写 "**24 GiB**"，而 `LAST − FIRST + 1 = 6291454`，×4096 = 25,769,795,584 B = 24 GiB − 8,192 B；若按 512 B 则只有 3 GiB，与注释自相矛盾。

### B.2 与磁盘容量的关系（决定性：`LAST` 距盘尾多远）

| 证据 | 文件:行 | 内容 |
|---|---|---|
| 盘的总字节 / 扇区口径 | `docs/install/INSTALL.md:67-71` | 表头 `\| Partition \| Start LBA (**4096 B**) \| End LBA \| Kernel Node Bytes \|`；`userdata 393216 \| 23746559 \| 95655297024`；`darwin 23746560 \| 30038013 \| 25769795584` |
| 工具硬编码的 LBA 单位 | `tools/partition/partition-darwin.py:17` | `SECTOR = 4096`；`:33` `gpt.pair(..., SECTOR, c['disk_bytes'] // SECTOR)`；`:83` 配置校验 `c['sector_size'] == 4096` |
| 盘字节与 N | `tools/tests/test-partition-darwin.py:31` | `disk_bytes=123035713536`，`sector_size=4096` → `N = 123035713536 // 4096 = 30038016` |
| N 的显式断言 | `tools/tests/test-partition-darwin.py:22` | `f.N = 30038016` |
| `darwin_end` 的来源 | `partition-darwin.py:50,54,59-63` | `first = align_up(before['last'] + 1 − requested//SECTOR, 256)`；条目写入 `struct.pack('<QQQ', first, before['last'], 0)` → **`darwin_end` 恒等于头部 `LastUsableLBA`** |
| 头部字段的实测值 | `tools/tests/test-restore-android-layout.py:38` | `struct.pack_into('<IIIIQQQQ', h, 8, 0x10000, 92, 0, 0, N-1 if backup else 1, 1 if backup else N-1, 6, N-3)` → `MyLBA/AltLBA/FirstUsable=6/**LastUsable=N−3**` |
| 备份结构位置 | 同上 `:40` + `restore-android-layout.py:49-51` | 备份条目 `table_lba = N−2`（**1 个 4096 B 扇区装完 32 条目**），备份头在 `N−1`；校验式 `2 + table_sectors ≤ first ≤ last < N−1−table_sectors` → `LastUsable ≤ N−3` |
| 工具文档自述 | `docs/install/PARTITION_DARWIN.md:11,45` | "Supports `dipper` `/dev/block/sda` with **4096-byte logical sectors**…"；"…ends at **last usable LBA**, actual size can be slightly under the requested GiB (e.g., **8,192 bytes** less…)"（8,192 B = 2×4096，正是 `N−3` 与 `align_up` 的差） |

**算术**：
```
N            = 30038016  (4K LBA)
LAST         = 30038013 = N − 3 = LastUsableLBA
LAST 之后    = N−1 − LAST = 2 个 LBA = LBA 30038014（条目数组，1 LBA）+ 30038015（备份头，1 LBA）= 8,192 B
```
即 **`LAST` 距盘尾 2 个 4096 B LBA，正好是备份 GPT 的全部占位**；`darwin` 并未越界，也没有侵入备份区。

### B.3 关键矛盾核查：三个假设逐条判定

| 假设 | 判定 | 证据 |
|---|---|---|
| (a) 常量其实是 512 B 口径 | **假**。512 口径下区间只有 `6291454 × 512 = 3,221,224,448 B ≈ 3 GiB`，与 patch 自带注释「**24 GiB**」矛盾；且 512 口径下 `LAST=30038013` 会落在盘中部（盘总 240,304,128），「darwin 在盘尾」的整个方案（`docs/STORAGE.md`、`INSTALL.md` 的 tail 布局）都不成立 | `hackios-kernel.patch:2039`（24 GiB 注释）；`INSTALL.md:67-71` |
| (b) dipper 把 darwin 写进了 GPT 备份区 | **假**。`darwin_end = LastUsable = N−3`，备份条目在 `N−2`、备份头在 `N−1`，二者**在 darwin 之外**；工具还强制校验 `actual['table'] == target` 且 `disk_guid/first/last/count` 不变（`partition-darwin.py:82-83`），`parse_gpt` 还校验 `last < N−1−table_sectors` 与「分区不重叠/不越界」（`restore-android-layout.py:51,63,70`） | 见 B.2 表 |
| (c) pi 对 patch 的读法有误 | **部分成立**：常量确实是「分区 LBA」，读法没错；**错的是把它当成 512 B LBA 的坐标系去算保留量**。pi 的「33 个备份 LBA 装不下」用的是 512 B LBA + 128 条目的保留量；本机/dipper 是 4096 B LBA + 32 条目 → 保留 2 LBA | `INSTALL.md:67` 表头 "(4096 B)"、`partition-darwin.py:17` `SECTOR=4096`、`ts = ceil(32×128/4096) = 1` |
| (d)（补充，真正成因）单位换算 | **成立**：3 处口径混用（`N` 的取值、512/4096、条目数 32 vs 128）叠加出「矛盾」 | B.2 / A.4 |

### B.4 `UFS_DARWIN_FIRST` / `UFS_DARWIN_BLOCKS` 的单位与同步要求

`patches/xnu-mi8.patch` 第 28790–28795 行（`bsd/dev/redwood_ufs.c`）：

```
28790:  #define UFS_WRITE_FIRST    2042368ULL                  /* darwin's blocks of 4096 */
28791: -#define UFS_DARWIN_FIRST   25374720ULL                 /* its first LBA on the unit, as the GPT has it */
28792: -#define UFS_DARWIN_BLOCKS  5242875ULL
28793: +/* Mi 8 (dipper): darwin is #22 of LUN 0, LBA 23746560..30038013, 24 GiB (EXP-0037; upstream's phone: 25374720, 5242875 blocks) */
28794: +#define UFS_DARWIN_FIRST   23746560ULL                 /* its first LBA on the unit, as the GPT has it */
28795: +#define UFS_DARWIN_BLOCKS  6291454ULL
```

- **同单位**：`UFS_DARWIN_BLOCKS = LAST − FIRST + 1 = 30038013 − 23746560 + 1 = 6291454`，且注释写 "24 GiB"；`×4096 = 25,769,795,584 B` 成立 → 两者都是 **4096 B/LBA**。
- **必须同步**：`docs/install/STARTUP.md:13-14` 把 `xnuloader/loader.c` 的 `BLOCK_DARWIN_FIRST/LAST/TYPE/UNIQ` 与 `redwood_ufs.c` 的 `UFS_DARWIN_FIRST/UFS_DARWIN_BLOCKS` 列为「必须与本机 GPT 对齐（Parameters to Match）」的两组参数；`:17` 要求「Partition start/size … → **Sync loader/kernel bounds**, 重编 kernel 与 loader/UEFI」。
- 迁移警示（与本任务同向）：`/tmp/mi8-dualboot-lab/docs/IOS-REPRODUCTION.md:31`：「**不能把旧机的固定 LBA、4096 字节假设或分区号直接用于新机**」。
- 另外 `BLOCK_WRITE_FIRST = 2042368`（"darwin's blocks of 4096"，`hackios-kernel.patch:2036`）是 darwin **内部**的可写区起始块号（相对 darwin 起点），也在 4096 单位；与 GPT LBA 无关，8UD 复用时只需 `darwin.img` 布局（`INSTALL.md:74-80` 的 「Start Block / Block Count」表同为 4096 块）保持不变即可。

### B.5 结论句 + 8UD 重算公式

> **dipper 的 `BLOCK_DARWIN_*` 单位 = 4096 B/LBA；因此 8UD 重算时必须用 4096 B/LBA 口径，对应公式 =
> `LBA4K = sysfs_start_512 / 8`；`N = size_512 / 8`；`ts = ceil(num_entries × 128 / 4096)`（32 条目 → `ts = 1`）；`FirstUsable = 6`；`LastUsable = N − 2 − ts`；`darwin_start = align_up_256(LastUsable + 1 − GiB × 2^30 / 4096)`；`darwin_end = LastUsable`；`userdata_end = darwin_start − 1`；`BLOCK_DARWIN_FIRST = darwin_start`、`BLOCK_DARWIN_LAST = darwin_end`、`UFS_DARWIN_BLOCKS = LAST − FIRST + 1`。**
> 且不得用 `sysfs start/size（512 单位）` 直接当 LBA，也不得用「33 LBA 尾保留」（那是 512 B LBA + 128 条目世界）。

8UD 代入（`N = 240304128/8 = 30038016`，与 dipper **同值**；`LastUsable = 30038013` 若 32 条目）：

| 量 | 24 GiB 目标 | 8 GiB 目标 |
|---|---|---|
| `GiB × 2^30 / 4096` | 6,291,456 LBA | 2,097,152 LBA |
| `LastUsable + 1 − 上式`（对齐前） | 23,746,558 | 27,940,862 |
| `darwin_start`（align up 256） | **23,746,560** | 27,940,864 |
| `darwin_end = LastUsable` | **30,038,013** | 30,038,013 |
| `darwin` 实际 LBA 数 | **6,291,454** | 2,097,150 |
| 实际字节 | **25,769,795,584 B（24 GiB − 8,192 B）** | 8,589,926,400 B（8 GiB − 8,192 B） |
| 新 `userdata_end` | 23,746,559（89.09 GiB，`95,655,297,024 B`，与 `INSTALL.md:69` 的 Kernel Node Bytes 一致） | 27,940,863（105.09 GiB，`112,835,166,208 B`） |
| `UFS_DARWIN_BLOCKS` | **6,291,454** | 2,097,150 |
| 若 `num_entries = 128` 则 `LastUsable = 30038010`，上表 `darwin_end` 与 `BLOCKS` 相应减 3（`6,291,451`） | 待 A.7 确认 | 同 |

即 **8UD 的 24 GiB 方案可以原样沿用 dipper 的三个常量**（`23746560 / 30038013 / 6291454`），前提是 A.7 的 `num_partition_entries = 32` 被确认。

---

## 3. 对上轮 `facts.md` / `diff-vs-dipper.md` 的修正建议（**不要直接改原文件**）

| 文件:行 | 现文（摘要） | 建议改为 | 理由 |
|---|---|---|---|
| `facts.md:6` | 「`/sys/block/*/size\|start` 恒为 512 B 扇区；`sgdisk/lpdump` 会按 `logical_block_size=4096` 计 LBA」 | **基本正确，但需强化为强制条款**：另加一句「本机 GPT LBA 单位 = 4096 B，`GPT_LBA = sysfs_512/8`；任何 LBA 常量必须声明单位，禁止混用」 | 已证实（A.3）；上一轮的错都出在「知道但没执行」 |
| `facts.md:15` | 「盘末尾 40 个 512 扇区留作备份 GPT 头」 | 「尾部 5 个 4K LBA = 40×512 B：`30038014` 备份条目（1 LBA）+ `30038015` 备份头（1 LBA）+ 3 个可用 LBA」 | 备份 GPT 在 4K LBA 下是 **2 LBA**，不是「40 个扇区的头」 |
| `facts.md:64` | 「userdata 末扇区 … 即 4K LBA 30,038,010.**875**，**不按 4K 对齐**」 | 「userdata 末 LBA(4K) = **30,038,010**（end-exclusive = 30,038,011，整除）；`237158360/8 = 29644795` 整除」 | `.875` 是把 inclusive-last-sector 当长度除以 8 的产物 |
| `facts.md:66` | 「size 有 … 237,158,360(=29,644,795×8)，故 **4K LBA 长度可能非 8 对齐**，写 GPT 时必须用 512 扇区口径换算」 | 「21 个分区的 start/size **全部**可被 8 整除（21/21，见 `raw/20261201T141110_...calc.txt`）；写 GPT 必须用 **4096 B LBA** 口径（= sysfs/8），**不是** 512 口径」 | 已逐项验证 |
| `facts.md:109` | 「userdata LBA（512）start … end 240,304,087 → 即 4K LBA 393,216 … **30,038,010.875**」 | 「4K LBA 393,216 … **30,038,010**（末 LBA，含）」 | 同上 |
| `facts.md:113` | 「userdata 之后的自由空间：**无实用空间**：仅 40 个 512 扇区（20 KiB），且 GPT 备份头占其中」 | 「尾部 5 LBA(4K)=20,480 B = 2 LBA 备份 GPT + **3 LBA（12,288 B）可用自由空间**；`LastUsable=30038013` 比 userdata 末 LBA 大 3」 | 与 dipper 工具的 `0 ≤ last − userdata_end < 256` 前提一致 |
| `facts.md:118` | 「新末扇区 … **223,526,871**（4K LBA **27,940,858.875**）」 | 「8 GiB 切分：新末 LBA(4K) = `27,940,862` → 对齐后建议 `darwin_start = 27,940,864`，`darwin_end = 30,038,013`」 | 用 B.5 公式重算；`.875` 同错 |
| `facts.md:121` | 「dipper 24 GiB 区间 4K LBA 23,746,560…30,038,013 长 **6,291,453** 扇区 = **25,769,791,488 B**」 | 「长 **6,291,454** LBA = **25,769,795,584 B** = 24 GiB − 8,192 B（与 `INSTALL.md:68` 的 25,769,795,584 及 patch 注释 24 GiB 一致）」 | 少算 1（end−start 未 +1） |
| `facts.md:16-18` | 逻辑/物理扇区 4096、总容量 240,304,128×512 = 4K LBA 30,038,016 | **无需改**（正确） | — |
| `diff-vs-dipper.md:19` | 「patch 里 `BLOCK_DARWIN_FIRST=23746560` / `LAST=30038013` … 8UD 的 userdata 已顶到盘尾（末扇区 240,304,087，盘尾只剩 20 KiB），dipper 的 `LAST=30038013`(4K) 与 8UD userdata 末端 **4K LBA 30,038,010.875** 位置不同 → 必须本机重算」 | 「**8UD 与 dipper 的 `N` 完全相同（30038016 个 4K LBA，盘字节都是 123,035,713,536 B），`userdata start` 也同为 393216，`LastUsable` 同为 30038013 → 24 GiB darwin 的 `FIRST/LAST/BLOCKS = 23746560/30038013/6291454` 可**原样沿用**；『盘尾只剩 20 KiB』是 512 口径读法，4K 口径下为 5 LBA 且含 2 LBA 备份 GPT + 3 可用」 | 见 B.2 / B.5 |
| `diff-vs-dipper.md:31` | 「4096 B 扇区」列为可复用项 | **升级为最高优先级前提**：它是 GPT LBA 单位，`BLOCK_DARWIN_*` 全部按此口径 | — |
| `facts.md` 全文 | 无「LBA 单位」章节 | 建议加一节「B.0 LBA 单位与尾保留」，写死 `LBA=4096 B`、`N=30038016`、`ts=1`、`LastUsable=N−3(待 A.7 确认 32 条目)`、`备份 GPT=2 LBA` | 防止再犯 |

---

## 4. 本轮新增原始输出（均落 `work/8ud-baseline/raw/`）

| 文件 | 内容 | 采集方式 |
|---|---|---|
| `20261201T140644_lba_units_probe_all_luns.txt` | 6 个 LUN 的 `size`+queue 全属性、`sda1..sda21` 的 `partition/start/size/alignment_offset`、ufs host 目录、dm-* 的 logical_block_size | `adb -s <DEVICE_SERIAL> shell < /tmp/lbaprobe/probe1.sh`（退出码 0） |
| `20261201T141027_lba_units_raw_gpt_attempt.txt` | `/dev/block/sda` 权限、`dd` 被拒（Permission denied）、`/proc/partitions` 前 40 行（1 KiB 块） | 同上，只读 |
| `20261201T141110_lba_units_selfconsistency_calc.txt` | 表 X / 表 Y 全量算式（每 LUN × 两口径）+ sda 每分区 4K LBA 表 | `python3 ...calc.py <上面两个 raw>`（退出码 0） |
| `20261201T141110_lba_units_selfconsistency_calc.py` | 上述计算脚本（可复现） | 本地脚本副本 |

上游源码引用（网络取回，均只读）：`block/partitions/efi.c` @ `stable/v4.9.337` 与 `master`
（git.kernel.org；主分支已改为 `queue_logical_block_size`，语义一致）。

**未做的事**：未 `adb root`、未 reboot、未写任何设备块、未改动 `facts.md` / `diff-vs-dipper.md` / 既有 raw 文件。