# darwin 分区的 GPT 身份与 8UD 最小改动集（只读调研）

调研对象（全部只读，未接触任何块设备）：
- dipper-xnu 仓库：`<WORKSPACE>/tmp/pi-github-repos/runtime-tUh3Gc/a1a619b3dbb62810cc2184c4a5ce6f06e7b63929beb594752e5d5e44c9069009`（HEAD `5fcd752`，下称 `DIPPER/`）
- mi8-dualboot-lab：`/tmp/mi8-dualboot-lab`（HEAD `9dfb6f9`，下称 `LAB/`）
- 8UD 实测基线：`<WORKSPACE>/work/8ud-baseline/gpt-authoritative/parse_gpt_output.txt`（下称 `8UD/parse_gpt_output.txt`）

## 0. 结论摘要

| 问题 | 结论 |
| --- | --- |
| darwin type GUID | `7c3457ef-0000-11aa-aa11-00306543ecac`（Apple APFS） |
| unique GUID | loader 参与匹配（不是任意值即可）；公共导出把它清成全零占位符，本机必须给一个真实 UUIDv4 并同步写进 loader |
| `BLOCK_DARWIN_UNIQ` | 分区的 **unique GUID（partuuid）**，不是分区号，也不是首 LBA |
| loader 定位方式 | 按 `BLOCK_DARWIN_TYPE` + `BLOCK_DARWIN_UNIQ` 匹配（源码不在本机，函数体 UNKNOWN）；`BLOCK_DARWIN_FIRST/LAST` 是同一分区的 LBA 边界参数 |
| dipper 尾部布局 | **N−3**（备份条目 @N−2、备份头 @N−1、LastUsable=N−3），是 `sgdisk` 整表重写后的结果 |
| 8UD 尾部布局 | **N−6**（备份条目 @N−5=30038011、备份头 @N−1、LastUsable=N−6=30038010） |
| 推荐写 GPT 方式 | **python 原地改字节**（`sgdisk` 会把布局改成 N−3 并挪动备份条目） |

---

## Q1. darwin 分区的 GPT 身份

### 1.1 type GUID（逐字符原文）

`DIPPER/patches/hackios-kernel.patch:2042`（该行是 patch 的**上下文行**，即以一个空格开头，说明它同时存在于上游 `xnuloader/loader.c`）：

```
 #define BLOCK_DARWIN_TYPE  { 0x7c3457ef, 0x0000, 0x11aa, { 0xaa, 0x11, 0x00, 0x30, 0x65, 0x43, 0xec, 0xac } }
```

`DIPPER/tools/partition/partition-darwin.py:20`：

```
APFS_TYPE = '7c3457ef-0000-11aa-aa11-00306543ecac'
```

即 **`7C3457EF-0000-11AA-AA11-00306543ECAC`**（Apple APFS 容器类型），三处互相印证。另 `DIPPER/patches/hackios-kernel.patch:2039` 的注释说明 dipper 上 darwin 是 LUN0 的第 22 号分区：

```
+/* Mi 8 (dipper): darwin is #22 of LUN 0, 24 GiB, made in EXP-0037 (upstream's phone: 25374720..30617594, uniq FD6854AD-...) */
```

### 1.2 unique GUID 是否必须特定值

必须匹配，不能随便填：

- `DIPPER/patches/hackios-kernel.patch:2043-2044`（删掉的上游私有 GUID → 公共导出改成全零）：

```
-#define BLOCK_DARWIN_UNIQ  { 0xfd6854ad, 0x24aa, 0x4fc3, { 0x94, 0xfe, 0x29, 0x01, 0x16, 0x85, 0x8d, 0x68 } }
+#define BLOCK_DARWIN_UNIQ  { 0, 0, 0, { 0, 0, 0, 0, 0, 0, 0, 0 } } /* public export: device GUID removed */
```

- `DIPPER/docs/build/USERLAND.md:57`：

```
- **Device GPT config**: Public `loader.c` uses zero placeholder `BLOCK_DARWIN_UNIQ`; align GUID and UFS bounds to your GPT and rebuild ([Matching Sources to a New Partition](../install/STARTUP.md#1-matching-sources-to-a-new-partition)).
```

- `DIPPER/docs/install/STARTUP.md:17`：

```
Convert GUIDs into the C struct fields carefully—raw GPT byte order differs for the first three fields rather than copying string digits verbatim. Rebuild the kernel if bounds change; if only the unique partition GUID changes, rebuilding the loader and UEFI suffices.
```

- `LAB/docs/IOS-REPRODUCTION.md:43`：

```
私有 GUID 不写回公共仓库；GUID 字符串与 C 字段/磁盘原始字节序要正确转换。边界变化必须重建相应内核与 loader；只改唯一 GUID 也必须重建 loader 和包含它的 UEFI。不要取消身份/范围校验来“兼容”。
```

- `LAB/docs/FROM-ZERO.md:183`：

```
将本机darwin首末LBA、类型及唯一GUID同步到 `work/hackios/xnuloader/loader.c` 的BLOCK_DARWIN字段；……公开全零GUID是占位，不可取消校验绕过。
```

- `DIPPER/docs/validation/VALIDATION.md:57`（实测证据：只改 unique GUID 就要重建 loader）：

```
Round 08 updated local `loader.c` unique GUID only and rebuilt via `tools/build/build-loader-uefi.sh` (...)
```

**结论**：`BLOCK_DARWIN_UNIQ` = 该分区的 unique GUID。全零只是公共导出占位符 → 意味着**不能留零**（留零时 loader 里的比较值就是 00000000-0000-0000-0000-000000000000；loader 是否把全零当通配符 **UNKNOWN**，源码不在本机，不能假设）。8UD 的做法：生成一个新鲜 UUIDv4，同时写进 GPT 条目和 `loader.c`，两边一致即安全。

### 1.3 loader 靠什么找到 darwin 分区

- 可用证据：`BLOCK_DARWIN_TYPE` 与 `BLOCK_DARWIN_UNIQ` 是**两个独立的匹配量**，且 `UNIQ` 与分区几何无关；若按硬编码 LBA 直接读写，`UNIQ` 宏没有必要存在。
- `DIPPER/docs/install/STARTUP.md:13`（loader.c 需要匹配的四个参数，含 TYPE 和 UNIQ 两个身份量）：

```
| `xnuloader/loader.c` | `BLOCK_DARWIN_FIRST`, `BLOCK_DARWIN_LAST`, `BLOCK_DARWIN_TYPE`, `BLOCK_DARWIN_UNIQ` |
```

- `DIPPER/patches/hackios-kernel.patch:2037-2041`，两个 LBA 宏的注释都写着 “as the GPT has them”：

```
-#define BLOCK_DARWIN_FIRST 25374720ULL                 /* its first and last LBA of unit 0, as the GPT has them */
-#define BLOCK_DARWIN_LAST  30617594ULL
+#define BLOCK_DARWIN_FIRST 23746560ULL                 /* its first and last LBA of unit 0, as the GPT has them */
+#define BLOCK_DARWIN_LAST  30038013ULL
```

**结论（loader_locates_darwin_by）**：按 **type GUID + unique GUID 扫描 GPT 条目**定位；`FIRST/LAST` 是与之一致的边界参数（用于范围/尺寸校验与直写窗口），不是定位用的硬编码 LBA。
**UNKNOWN**：`loader.c` 的函数体（扫描循环、全零 UNIQ 是否通配、TYPE+UNIQ 是否都要匹配）本机无源码。已确认 `loader.c` 不在两处克隆内：

```
$ timeout 60 rg -n 'BLOCK_DARWIN_TYPE|BLOCK_DARWIN_UNIQ' --type c -g 'loader.c' /tmp <WORKSPACE>/tmp
（无输出，exit 0）
```

`work/hackios/xnuloader/loader.c` 是 `prepare.py` 按 `upstream.lock.json` 拉取上游后才存在的构建树，8UD 工作区目前没有；一次全盘 `grep -rl BLOCK_DARWIN_TYPE <HOME> /tmp` 超时（TIMEOUT，放弃）。

### 1.4 文档对 darwin 分区属性的要求（逐条）

- `DIPPER/docs/install/PARTITION_DARWIN.md:11`：

```
Supports `dipper` `/dev/block/sda` with 4096-byte logical sectors, `userdata` at the tail of the disk (Linux filesystem type, zero attributes, 1 MiB-aligned start, < 1 MiB trailing slack), no existing `darwin` partition, and at least 8 GiB retained for `userdata`.
```

- `DIPPER/docs/install/PARTITION_DARWIN.md:45`（

```
Generate a fresh GUID per run with `python3 -c 'import uuid; print(uuid.uuid4())'` rather than copying an old device GUID.
```

- `DIPPER/docs/install/PARTITION_DARWIN.md:61`：

```
The generator validates input digests, primary/backup GPT CRCs and consistency, bounds, and overlap; preserves `userdata` start/type/GUID and all other entries; and creates `darwin` in a free slot after `userdata`, aborting if `darwin` exists, layout differs, or space is insufficient.
```

- `DIPPER/docs/install/PARTITION_DARWIN.md:89`：

```
... and match the new `darwin` GUID in loader/UEFI before staging images.
```

- `DIPPER/docs/install/INSTALL.md:67-70`（说明 size 口径：结束于 LastUsable；这张表**没有** type GUID 列）：

```
| Partition | Start LBA (4096 B) | End LBA | Kernel Node Bytes |
| --- | --- | --- | --- |
| `userdata` | 393216 | 23746559 | 95655297024 |
| `darwin` | 23746560 | 30038013 | 25769795584 |
```

- 名称/label：没有文档要求特定 label 文本；但两个工具自己都写死名字 `darwin`（`partition-darwin.py:59` 的 `'darwin'.encode('utf-16-le')`、`:74` 的 `--change-name={d}:darwin`），且 loader 侧宏里只有 TYPE/UNIQ 没有 name 宏 → **name 不是匹配条件**；仍建议沿用 `darwin` 以便人工/工具识别。
- attributes：`partition-darwin.py:59` 里 `struct.pack('<QQQ', first, before['last'], 0)` → **attrs=0**。

---

## Q2. dipper 尾部到底是 N−3 还是 N−6

### 2.1 代码原文

`DIPPER/tools/partition/partition-darwin.py:33-34`（**读的是真机 GPT**，不是自己造的测试表）：

```
before = gpt.pair(blobs['before_primary'], blobs['before_backup'], SECTOR, c['disk_bytes'] // SECTOR)
entries = before['entries']
```

`DIPPER/tools/partition/partition-darwin.py:59`、`:62`（darwin 结束 LBA 直接取头部 `last_usable_lba`）：

```
target[(d - 1) * 128:d * 128] = uuid.UUID(APFS_TYPE).bytes_le + ident.bytes_le + struct.pack('<QQQ', first, before['last'], 0) + 'darwin'.encode('utf-16-le').ljust(72, b'\0')
...
darwin_entry=d, darwin_start=first, darwin_end=before['last'],
```

`DIPPER/tools/partition/restore-android-layout.py:50-51`（**这是尾部布局的硬约束**）：

```
    require(table_lba == (disk_sectors - 1 - table_sectors if backup else 2), 'unsupported GPT table location')
    require(2 + table_sectors <= first <= last < disk_sectors - 1 - table_sectors, 'invalid usable range')
```

`DIPPER/tools/partition/restore-android-layout.py:63`（每条分区必须落在 usable 范围内）：

```
        require(first <= a <= b <= last, 'partition outside usable range')
```

### 2.2 推导

- 脚本要求备份条目表在 `N − 1 − table_sectors`，本机 `table_sectors = 1`（32×128=4096 B = 1 个 4096 B LBA）→ 备份条目 **@N−2**，备份头 @N−1，`LastUsable < N−2` 即 **LastUsable ≤ N−3**。
- `darwin_end := before['last']`，而 `INSTALL.md:70` 记录 dipper 上 `darwin = 23746560..30038013` → dipper 真机 `LastUsable = 30038013`。
- 8UD 的 N = 30038016（`8UD/parse_gpt_output.txt` A/E 节），39013 = N−3；同一 N 下 8UD 的 LastUsable = 30038010 = N−6。
- 校验 dipper 尺寸口径：`(30038013−23746560+1)*4096 = 25,769,795,584 B`，正好等于 `INSTALL.md:70` 的 Kernel Node Bytes，且比 24 GiB 少 8,192 B —— 与 `PARTITION_DARWIN.md:45` “ends at last usable LBA, actual size can be slightly under the requested GiB … 8,192 bytes less in the verified 24 GiB layout” 完全吻合。

**结论**：**dipper 真机（改造后）的 GPT 尾部是 N−3，不是 N−6**。`BASELINE` 里 8UD 的 N−6 是 Qualcomm 出厂布局（FirstUsable=6 / LastUsable=N−6 / 备份条目 @N−5），两者不同源。

### 2.3 脚本是“自己造测试表”吗？不是，但它会拒绝 8UD

- `partition-darwin.py` 不合成 GPT：它 `capture()` 真机主/备 GPT 二进制并比对 CRC（`restore-android-layout.py:25-30`、`:41-55`），`pair()` 还要求主备逐字节一致（`:74-78`）。
- 但它把“备份条目 @N−2”写成了硬性断言（`:50`）→ **对 8UD 直接报 `STOP: unsupported GPT table location`**，同时 `validate_device_config()` 还限定 `c['device'] == 'dipper'`（`:83`）。
- 写盘部分：`partition-darwin.py:74` 用的是 **`sgdisk` 命令行整表重写**，不是原地改字节：

```
              f'/tmp/sgdisk --delete={u} --new={u}:{plan["userdata_start"]}:{plan["userdata_end"]} --typecode={u}:{LINUX_TYPE} --partition-guid={u}:{plan["userdata_guid"]} --change-name={u}:userdata --new={d}:{plan["darwin_start"]}:{plan["darwin_end"]} --typecode={d}:{APFS_TYPE} --partition-guid={d}:{plan["darwin_guid"]} --change-name={d}:darwin /dev/block/sda',
```

即 dipper 的 N−3 尾部**正是 sgdisk 重写的结果**（脚本自己生成的 `expected-gpt-entries.bin` 只用于校验，`PARTITION_DARWIN.md:59` 明确 “never `dd` it to disk”）。

### 2.4 mi8-dualboot-lab 里到底有什么（更正任务描述的前提）

- `LAB` 内**没有** `partition-darwin.py`、`test-restore-android-layout.py`；`LAB/tools/` 只有 `prepare_sources.py`、`compose_dipper_boot.py`、`read_device.ps1` 等，无任何 GPT 生成/校验代码。
- 唯一相关内容是文档转述上游：`LAB/docs/FROM-ZERO.md:177`：

```
此工具只离线生成计划，不直接改手机。审阅plan.json、create-darwin.sh、SHA256SUMS，确认所有其他分区不变。将核验工具和本轮脚本传入Recovery并回读核验，先按上游做sgdisk --pretend演练。
```

- 对 `LAB/docs/*.md`、`LAB/tools/*.py` 做 `last_usable|LastUsable|N-3|N−3|sgdisk --|30038013|30038010` 定点检索：只有上面这一条命中 → **LAB 里没有任何 GPT 公式，N−3/N−6 全部来自上游 dipper 仓库**。

---

## Q3. 8UD 上安全建 darwin 分区的最小改动集

### 3.1 darwin 条目应填字段（`entry[21]`，即 GPT 编号 22）

| 字段 | 值 | 依据 |
| --- | --- | --- |
| `type_guid` | `7c3457ef-0000-11aa-aa11-00306543ecac` = 字节 `ef 57 34 7c 00 00 aa 11 aa 11 00 30 65 43 ec ac` | `partition-darwin.py:20`、`hackios-kernel.patch:2042` |
| `unique_guid` | 新鲜 `uuid4()`（禁止全零、禁止与现有 21 条重复；同时写进 8UD 版 `loader.c` 的 `BLOCK_DARWIN_UNIQ`） | `STARTUP.md:17`、`PARTITION_DARWIN.md:45`、`IOS-REPRODUCTION.md:43` |
| `first_lba` | `23746560`（1 MiB 对齐 = 256 LBA） | 见 3.2 算术 |
| `last_lba` | **`30038010`**（= 8UD 的 `LastUsable`；**绝不能是 30038013**，那是 N−3 口径，会压到 LBA30038011 的备份条目表） | `8UD/parse_gpt_output.txt` B/E 节 |
| `attributes` | `0` | `partition-darwin.py:59` |
| `name` | `darwin`，UTF-16LE，72 字节零填充 | `partition-darwin.py:59`（name 不参与 loader 匹配，见 1.4） |

### 3.2 与 userdata 的联动（唯一被改动的另一条）

userdata 当前 393216..30038010、零余量 → darwin 只能从 userdata 尾部切：

| 条目 | 改前 | 改后 |
| --- | --- | --- |
| `userdata`（#21） | 393216..30038010 | **393216..23746559**（start/type/unique/attrs/name 全部不变，只改 last） |
| `darwin`（#22） | 空（全零） | 23746560..30038010 |

算术（python 验算过）：
- darwin = 30038010−23746560+1 = **6,291,451 LBA = 25,769,783,296 B** = 24 GiB − 20,480 B（因 1 MiB 对齐向下取整；若要严格 24 GiB，first 需 =23746557，但破坏 1 MiB 对齐约定，不推荐）。
- userdata 新长度 = (23746560−393216)×4096 = **95,655,297,024 B**，ext4 = **23,353,344** 个 4096 B 块 → `resize2fs` 目标值。
- 附注：这组 userdata 数字与 dipper 实测行（`INSTALL.md:70` 的 `393216 | 23746559 | 95655297024`）**逐字节相同**，只是 darwin 尾部少 3 个 LBA（12,288 B）。

### 3.3 必须保持不变的字段（改一个就可能导致 bootloader/GPT 不一致）

主头 @LBA1、备头 @LBA30038015 各一份，以下字段**不动**：

- `revision`=0x00010000、`header_size`=92、`reserved`=0、`current_lba`/`backup_lba`（主 1/30038015，备 30038015/1）
- `first_usable_lba` = **6**、`last_usable_lba` = **30038010**
- `disk_guid` = `14ea3f12-81fb-97cf-248d-72acfc39d582`
- `partition_entry_lba`：主 = **2**，备 = **30038011**（**不要**改成标准的 30038014）
- `num_partition_entries` = **32**、`sizeof_partition_entry` = 128
- 其余 20 条条目（#1..#20）128 字节逐字节不变；userdata 除 `last_lba` 外逐字节不变
- LBA0 的保护性 MBR、LBA30038012/30038013（全零保留区）、**LBA30038014 的陈旧条目表**（背景：`8UD/parse_gpt_output.txt` F/G 节显示它是另一版布局，userdata 起点 26607616，与当前表不同）→ 一律不碰

### 3.4 必须重算的 CRC（4 个）

1. 主条目表（LBA2，4096 B）→ 写回主头 offset **88** 的 `partition_entries_crc32`；
2. 主头 offset **16** 的 `header_crc32`（计算时把 16..19 四字节置零，覆盖 `header_size`=92 字节）；
3. 备份条目表（LBA30038011，4096 B，必须与 LBA2 **逐字节相同**）→ 写回备头 offset 88 的 entries CRC；
4. 备头 offset 16 的 `header_crc32`（同上规则）。
（当前值可作对照：主头 CRC `0x23057f22`、备头 CRC `0x809417f4`、entries CRC `0x1037001e` —— 改完后均应变化。）

### 3.5 GUID 字节序规则（含可验证例子）

GPT 条目的 16 字节 GUID = `UUID.bytes_le`：前三段 `Data1(4B)`/`Data2(2B)`/`Data3(2B)` 小端，末 8 字节按字符串顺序原样。C 结构体形式即 `{ 0x12345678, 0xabcd, 0xef01, { 8 bytes } }`（与 `loader.c` 的 `BLOCK_DARWIN_TYPE` 一致）。

验算（实跑）：

```
7c3457ef-0000-11aa-aa11-00306543ecac -> ef 57 34 7c 00 00 aa 11 aa 11 00 30 65 43 ec ac
1b81e7e6-f50d-419b-a739-2aeef8da3335 -> e6 e7 81 1b 0d f5 9b 41 a7 39 2a ee f8 da 33 35   （= 8UD 现有 userdata type，可与 LBA2 原始字节直接对照）
```

### 3.6 用 sgdisk 重写 8UD 会怎样 —— 推荐 python 原地改字节

会发生（都能从 GPT 规范 + 上面的代码证据推出，实际值需 `sgdisk --pretend` 复核）：

- 备份条目表会写到 `N−1−table_sectors`（若 32 条 → **N−2 = 30038014**，即覆盖现在那份陈旧表；若 sgdisk 默认 128 条 → 表占 4 LBA，备份表在 30038012，**LastUsable 变 30038007 或类似值**，主表也会扩到 LBA2..5）；
- `last_usable_lba` 由 sgdisk 自己按“N−1−表长”重算 → 变成 **N−3（30038013）或更小**，与 Qualcomm 的 N−6 口径不一致；
- `first_usable_lba` 会按其对齐策略重算（不再是 6）；`partition_entry_lba` 也会被重写。

对 Qualcomm bootloader 的风险：无法用现有证据证明 bootloader 依赖 `LastUsable`/备份表位置的任何细节；但 8UD 的 N−6 / @N−5 布局是出厂原样，而 A/B slot 元数据、`devinfo`、`misc` 等都在 LBA0..393215（不涉尾部），**风险集中在**：(a) 备份条目表搬家后 `LBA30038014` 的残余表若被某些工具（TWRP/`sgdisk --verify`、旧的 fastboot 分区解析）当作权威读，可能造成不一致；(b) 32→128 条会挤压可用区间；(c) 头部字段全变，与任何已存的 GPT 备份对不上。

**推荐：python 原地改字节**（只改 2 条条目 + 4 个 CRC，其余字节零改动），可 100% 保持 Qualcomm 的 `FirstUsable=6 / LastUsable=30038010 / 备份条目@30038011 / num_entries=32`。这也正是 8UD 与 dipper 的关键差异：dipper 可以整表重写，因为那台机器的尾部早就被 sgdisk 改过了；8UD 要保持出厂布局就不能用 sgdisk。

---

## UNKNOWN（明确未取得，禁止猜测）

1. `xnuloader/loader.c` 源码不在本机（`rg -g loader.c` 无命中；全盘 grep TIMEOUT），因此：
   - loader 的定位函数体（是否分别比较 TYPE 与 UNIQ、扫描范围、是否读主/备 GPT）**UNKNOWN**；
   - 全零 `BLOCK_DARWIN_UNIQ` 是否被当作通配符 **UNKNOWN** → 本机必须给出真实 UUIDv4 且与 loader 一致，不能指望留零通过。
2. dipper 的 N 只由 `darwin last = 30038013` + `restore-android-layout.py:50` 反推为 30038016（与 8UD 同型号同容量盘一致）；**dipper 的 `disk_bytes` 实测值未在本仓库留档，UNKNOWN**。
3. `sgdisk` 在 4096 B/LBA + 现有 32 条表下的具体重算结果（FirstUsable/表长）需 `sgdisk --pretend` 实测，本文只给推论。

## 后续动作（不在本任务范围）

- 由授权方在 recovery 中对 `/dev/block/sda` 做 LBA2/LBA30038011 的读回与 python 原地写；写完立即回读两处 CRC 与 21/22 号条目。
- 8UD 版 `loader.c` 的 `BLOCK_DARWIN_FIRST 23746560` / `BLOCK_DARWIN_LAST 30038010` / `BLOCK_DARWIN_UNIQ <本机 uuid4>` / `BLOCK_DARWIN_TYPE` 保持原值；内核 `redwood_ufs.c` 的 `UFS_DARWIN_FIRST/BLOCKS` 同步。