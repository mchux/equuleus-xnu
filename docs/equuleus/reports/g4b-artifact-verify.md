# G4b 产物独立复核：`boot-equuleus.img` / `loader.efi`

- 复核角色：独立验证代理（不信任 g4b-build-report.md 的转述）
- 日期：2026-12-01
- 约束遵守：**纯主机只读**；未使用 adb / fastboot；未修改 `work/` 下既有文件；未构建；临时产物仅落 `/tmp/g4b-verify/`
- 关键方法论警告：`boot-equuleus.img` 的核心内容经过 **三层压缩**（gzip → LZMA GUIDed section → per-FFS），
  **直接在原始 img 字节上搜索 `_FVH` / `equuleus` / `dipper` / `XNUP` / loader 字节全部返回 0 命中**。
  任何"在 img 里 grep 到/没 grep 到"的结论都不成立，必须逐层解包。下文所有命中均标注所在层。

---

## 0. 产物定位

```
$ find work -name 'boot-equuleus.img' -o -name 'loader.efi'
work/hackios/prebuilt/loader.efi          <- 68096 B 参考/预置件（非本次产物）
work/hackios/xnuloader/loader.efi         <- 72704 B 本次构建产物
work/edk2/boot-equuleus.img               <- 6570 KB 唯一 img
work/packages/XnuLoaderPkg/Binary/loader.efi  <- 72704 B（与 xnuloader 同 sha256，发布副本）

$ find tmp -name 'boot-dipper*.img'
（空 —— 无 dipper 参考产物）
```

**loader.efi 存在两份大小不同的文件**，这是本次复核最重要的区分点：

| 路径 | 大小 | sha256 |
|---|---|---|
| `work/hackios/xnuloader/loader.efi` | 72,704 | `cc4e117c07def788d9de97a5214e0fbbc02a4a7461d5fbb7d272fd0d9debe362` |
| `work/packages/XnuLoaderPkg/Binary/loader.efi` | 72,704 | `cc4e117c07def788d9de97a5214e0fbbc02a4a7461d5fbb7d272fd0d9debe362`（同一文件） |
| `work/hackios/prebuilt/loader.efi` | 68,096 | `9749fa6ccaba925a585e72d586a4086150d39c67129d44bce8ae9badb2c895d1`（**不同文件**） |

---

## 1. 文件事实 — **PASS**

```
$ ls -l work/edk2/boot-equuleus.img
-rw-r--r-- 1 <USER> <USER> 6567936 12月  1 15:38 work/edk2/boot-equuleus.img

$ sha256sum work/edk2/boot-equuleus.img
8f34e2f7dcc99dd8bb9d4999edf7b4a301d9a1a5f86e7d7892de82b6702b18aa

$ file work/edk2/boot-equuleus.img
Android bootimg, kernel (0x10000000), ramdisk (0x10000000), page size: 2048

$ file work/hackios/xnuloader/loader.efi
PE32+ executable for EFI (application), ARM64, 4 sections
```

大小 6,567,936 B 与报告一致；sha256 与报告一致；类型判定分别为 Android boot image 与 PE32+ ARM64 EFI application。

---

## 2. boot header 解析 — **PASS**

`unpack_bootimg` 退出码 0，全部字段如下（原文）：

```
boot magic: ANDROID!
kernel_size: 6563133
kernel load address: 0x10000000
ramdisk size: 1
ramdisk load address: 0x10000000
second bootloader size: 0
second bootloader load address: 0x00000000
kernel tags load address: 0x10000000
page size: 2048
os version: 9.0.0
os patch level: 2020-09
boot image header version: 1
product name:
command line args:
additional command line args:
recovery dtbo size: 0
recovery dtbo offset: 0x0000000000000000
boot header size: 1648
```

hexdump 前 64 字节确认结构（`ANDROID!` + kernel_size 0x0064253D + load addr 0x10000000 …）：

```
00000000  41 4e 44 52 4f 49 44 21  3d 25 64 00 00 00 00 10  |ANDROID!=%d.....|
00000010  01 00 00 00 00 00 00 10  00 00 00 00 00 00 00 00  |................|
00000020  00 00 00 10 00 08 00 00  01 00 00 00 49 01 00 12  |............I...|
```

**尺寸自洽性（独立算术校验）**：
- header 区 = 1 page = 2048
- kernel 6,563,133 B → ⌈6563133/2048⌉ = **3205** pages = 6,563,840 B
- ramdisk 1 B → 1 page = 2048 B
- 合计 2048 + 6,563,840 + 2048 = **6,567,936** = `ls -l` 实测大小，**完全吻合，无隐藏尾块**

注意：ramdisk 只有 **1 字节**（`work/edk2/ramdisk` 也是 1 B），即 boot.img 无可用 ramdisk，符合"loader/FV 全部装在 kernel 槽"的设计。
与 build report 的 "BootShim+FD+payload → gzip → 追加 equuleus.dtb" 描述一致（见 §3 分层实测）。

---

## 3. loader.efi 是否真在 FV 里 — **PASS（但需分层，不是原始字节直嵌）**

### 3.1 原始 img 上直接搜索：**全部 0 命中**（否则才是可疑）

```
raw boot-equuleus.img: b'_FVH':0  b'MZ':83  b'equuleus':0  b'dipper':0  b'MI 8 UD':0  b'XNUP':0
```

即 `loader.efi` 的完整字节、首 64 B、首 1 KB、尾 64 B 在原始 img 中**都不存在**。
注：两个 loader.efi 的 `tail64` 都"命中偏移 48"是**伪命中**——两者尾部 64 B 均为全零填充，落在 boot header 的零区。

### 3.2 逐层解包链（全部在 `/tmp/g4b-verify/` 重建，可复现）

```
L0  img[0:2048]                        = ANDROID! v1 boot header
L0  img[2048:2048+6563133]             = kernel 槽
L1  gunzip(kernel 槽)                  → 6,068,944 B 输入 → 7,340,296 B 输出
L1  输出 = 192 B BootShim + 7,340,032 B FVMAIN_COMPACT + 72 B XNUP 头
L1  gzip 流后剩余 494,189 B            = 追加的 DTB（magic d00dfeed）
L2  FVMAIN_COMPACT 内的 FV image 文件 9E21FD93-… 位于 FVC+0xC1C0
    其 GUIDed section（EE4E5898-3914-4259-9D6E-DC7BD79403CF = LZMA）解压
L3  → 30,590,720 B，sha256 9cdb344e408d7ef34764527c1f39d88608fcbcf1675622d2fb86c0c5b520c240
    与 work/edk2/workspace/Build/equuleus/RELEASE_CLANG38/FV/FVMAIN.Fv **字节完全一致**
    （校验：解压结果 [8:] == 该文件，即 LZMA 头 8 B 尺寸字段归属，偏移已修正）
```

同时实测 `FVMAIN_COMPACT`（从 img 解出）== 磁盘上的 `Build/.../FV/FVMAIN_COMPACT.Fv`：
`FVC from img == on-disk FVMAIN_COMPACT.Fv: True`，`blob == SDM845_UEFI.fd-bootshim: True`。

### 3.3 在 L3 的 FVMAIN.Fv 中解析 XnuLoader FFS 并逐字节比对

```
loader.efi 所属 FFS 文件：D82F808B-ECCA-4BB8-8E9F-9B9BAFC490F5  type=0x09 (APPLICATION)
  位于 FVMAIN.Fv 偏移 0x1D1AAA0 (30,517,920)，FFS size=72,756
  ├─ section type=0x10 (PE32)      size=72,708  → payload 72,704 B @ FVMAIN.Fv+0x1D1AABC
  └─ section type=0x15 (UI)        size=24
（72,756 = 24 FFS头 + 4 sec头 + 72,704 + 4 sec头 + 20 UI 内容，结构闭合）
```

**提取出的 PE32 payload：**

```
$ sha256sum /tmp/g4b-verify/loader_from_fv.efi
cc4e117c07def788d9de97a5214e0fbbc02a4a7461d5fbb7d272fd0d9debe362
$ ls -l /tmp/g4b-verify/loader_from_fv.efi
72704  首 4 字节 4d5a7800 (MZ)
```

→ 与 `work/hackios/xnuloader/loader.efi` 的 sha256 **完全相同**（`cc4e117c…debe362`），
→ 与 `work/hackios/prebuilt/loader.efi`（`9749fa6c…`，68,096 B）**不同**。

**结论**：嵌入的是本次构建的 72,704 B 版 loader.efi，**不是** 68,096 B 预置件；且 PE32 section 的 size(72,708)=4+72,704 精确对齐，无截断/无填充污染。"字节级嵌入"成立。

**`loader_efi_found_at_offset`**：原始 img 内**不存在任何偏移**（三层压缩）；在解包后的 FVMAIN.Fv 中为 **0x1D1AABC（30517948）**。

---

## 4. FV 结构 — **PASS**

`_FVH`（`5F 46 56 48`）逐层计数：

| 层 | `_FVH` 次数 | 偏移 |
|---|---|---|
| 原始 `boot-equuleus.img` | **0** | — （全部压缩） |
| L1 解 gzip 后 blob | **1** | 0xe8（FVMAIN_COMPACT，FV base=0xC0） |
| L3 FVMAIN.Fv | **1** | 0x30（FV base=0） |

FVMAIN_COMPACT 头字段实测（`blob[192:]`，base=192）：

```
ZeroVector     94040014 000000000000000000000000   ← 前 4 B 非零（GenFv 遗留，非缺陷）
FileSystemGuid 7ac07354cb3dca4dbd6f1e9689e7349a   = FFS3 (5473C07A-3DCB-4DCA-BD6F-1E9689E7349A) ✓
FvLength       0x0000000000700000 = 7,340,032
Signature      "_FVH"  @base+40
Attributes     0x000CFEFF
HeaderLength   0x0048 = 72
Revision       2 (FFS3)
BlockMap       NumBlocks=1792, BlockLength=4096 → 1792×4096 = 7,340,032
```

**自洽性判定**：
- FvLength 7,340,032 == FD_SIZE 0x700000 == 磁盘 `SDM845_UEFI.fd` 大小 ✓
- BlockMap 乘积 1792×4096 = 7,340,032 == FvLength ✓
- FV body 起点 192，终点 192+7,340,032 = 7,340,224；blob 长 7,340,296，尾部正好 72 B = XNUP 头 ✓
- FVMAIN.Fv：FvLength 30,590,720 == 文件长度 ✓
- 文件区起始 base+72=264，末尾 0xFF 空闲区实测起于 6,090,593，止于 FV 末尾 7,340,224 ✓
- FVMAIN_COMPACT 文件区在 0x48..0xFE8 有一段 FF 填充空隙，其后 0xFE8（8AF09F13-…, type 0x03, 45,528 B）与 0xC1C0（9E21FD93-…, type 0x0B, 6,040,801 B）两个文件，与 `FVMAIN_COMPACT.Fv.txt` 记录的 `0x00000FE8` / `0x0000C1C0` **完全对应** ✓

### FFS 数量 — **PASS（85 与声称一致）**

按 FFS 头（GUID+IC+Type+Attr+Size3+State）自 0x48 步进遍历 FVMAIN.Fv：

```
FFS file count in FVMAIN.Fv: 85
  首个 00000048 FC510EE7-FFDC-11D4-BD41-0080C73C8881 type=02 size=988
  末个 01D1AAA0 D82F808B-ECCA-4BB8-8E9F-9B9BAFC490F5 type=09 size=72756  ← XnuLoader
  空闲 01D2C6D8 起
```

85 与 build report 的 "85 个 FFS" 一致；且 `D82F808B-…` 确为 XnuLoader（type 0x09 APPLICATION）。

---

## 5. 身份 PCD 字符串 — **PASS（身份已改为 equuleus）+ 2 处 `dipper` 残留（需关注）**

搜索域：`/tmp/g4b-verify/ffs_expanded.bin`（85 个 FFS 全部 section 解压后拼接，30,587,274 B）
以及 L3 的 FVMAIN.Fv 原始字节。

| 字符串 | 次数 | 偏移 |
|---|---|---|
| `equuleus` | **52** | 见下（全部为构建路径） |
| `EQUULEUS` / `Equuleus` | 0 / 0 | — |
| **`dipper`** | **2** | 0x1cbb85f、0x1d26fc8（FVMAIN.Fv 坐标） |
| `DIPPER` / `Dipper` | 0 / 0 | — |
| `MI 8 UD` | **1** | FVMAIN.Fv 0x47006F |
| `MI 8`（不带 UD） | **1** | 同上一处（是 `MI 8 UD` 的子串，**无**独立 "MI 8"） |
| `Z181` | 0 | — |
| `polaris` | 8 | qcom prebuilt 固件路径 |

### 5.1 身份 PCD 确认为 equuleus — **PASS（强证据）**

FVMAIN.Fv 偏移 **0x470068** 存在唯一一条连续字符串块（与 build report 声称的 0x470068 **完全一致**）：

```
0x470068: 58 69 61 6f 6d 69 00 4d 49 20 38 20 55 44 00 65 71 75 75 6c 65 75 73 00 53 6e 61 70 ...
          "Xiaomi\0MI 8 UD\0equuleus\0Snapdragon (TM) 845 @ 2.80 GHz\0"
```

所属 FFS：`BAD0554E-22E9-4D83-9AFD-CC87727A1A45`，PE32 section。
三字段 `PcdDeviceVendor="Xiaomi"` / `PcdDeviceProduct="MI 8 UD"` / `PcdDeviceCodeName="equuleus"` 齐备，
且 **`MI 8` 只有 1 次（就是 `MI 8 UD` 本身），没有裸 "MI 8"** → 产品名确实改到了 UD。
52 处 `equuleus` 均为 `…/Build/equuleus/RELEASE_CLANG38/…/DEBUG/…` 调试路径（PE 内嵌 NB10 路径），已排除。

### 5.2 ⚠ 2 处 `dipper` 残留 — 需明确指出的证据

**残留 A（良性，属厂商预置二进制）**：FVMAIN.Fv 0x1cbb85f

```
所属 FFS: 5BD181DB-0487-4F1A-AE73-820E165611B3 (type 0x10 PE32)
文本: /home/work/dipper-q-stable-build/vendor/qcom/non-hlos-sdm845-la201/
      boot_images/Build/SDM845LA_Core/RELEASE_CLANG39LINUX/AARCH64/Qco…
```

性质：高通 non-hlos 预置 blob 编译时烙入的构建机路径（`dipper-q-stable-build`）。
**不是** 我们的身份 PCD，改写本体源码也不会消除；属"预置件自带字符串"，可在报告中声明豁免。

**残留 B（⚠ 应记录为未改干净项）**：FVMAIN.Fv 0x1d26fc8 → **就在 loader.efi 自身内**，loader 文件内偏移 `0xC50C`

```
所属 FFS: D82F808B-ECCA-4BB8-8E9F-9B9BAFC490F5 = XnuLoader
context: …"tz","%s%x"," %x","-v","cpu","uart","reboot","result","right","cpus","rdres",
          "ranges","super","dipper","hyp","isp","dsp","aop","ui-pip","arm-io","common",
          "chosen","screen","modem","nvram","pram","kernel","model","xbl","abl","flash",
          "torch","hung","reg","state","name","cpu-…"
```

这是一张 8 字节对齐的 **DT 节点/属性名字符串表**，`dipper` 作为其中一个 token 被硬编码。
loader.efi 内 `equuleus` 出现 **0** 次、`MI 8` **0** 次、`polaris` **0** 次
→ **loader 侧的身份字符串完全没有向 equuleus 迁移**，仍带着 dipper 的机型 token。

补充：该 token 也存在于 68,096 B 的 `prebuilt/loader.efi` 中（`dipper` 0 次、但 `ui-pip`/`arm-io` 各 1 次，
说明表结构同源、两者出自同一代码血统；`dipper` 是本次构建引入/保留的）。源目录
`work/packages/XnuLoaderPkg`、`work/unixnu/drivers/DarwinBoot` 的 `.c/.h` 中 **grep 不到 `ui-pip` 与 `"dipper"`
字面量**，说明该表来自预置的二进制库/预编译件而非可直接改的源文件（build report §6 也记录了
`DEVICE_DXE_FV_COMPONENTS` 复用 `dipper.fdf.inc` 这一同源问题）。

**判定**：身份 PCD（平台侧）= equuleus **PASS**；但"身份已完全改干净"**不成立** —— loader 二进制内仍残留 1 处 `dipper` DT token。
若该 token 参与机型匹配/节点查找，equuleus(MI 8 UD) 可能在加载阶段走 dipper 分支或匹配失败，属**功能风险**，建议列入 phase-3 真机前必修项。

---

## 6. XNUP magic — **存在（仅头，无 payload，符合预期）**

按 u32-LE `0x50554E58`（字节序 `58 4E 55 50` = `"XNUP"`）逐层搜索：

```
raw boot-equuleus.img : 0 次
L1 blob               : 1 次 @ 0x7000C0 (7,340,224，紧贴 FV 末尾)
L3 FVMAIN.Fv          : 0 次（payload 不在 FV 内）
```

72 B 头实测（`blob[7340224:7340296]`）：

```
   0 584e5550 40000000 75736200 00000000   XNUP  size=0x40  "usb"
  16 00000000 00000000 02000000 00000000   …             field=2
  32 31000000 00000000 00000000 00000000   field=0x31=49
  48 …全零…                                (至 72 B 结束)
```

- magic `XNUP` **present**：`584e5550`
- 头部声明长度 0x40=64，加 8 B 前缀共 72 B，恰好等于 blob 尾部剩余长度，**头之后没有任何 payload 字节**
- `0x4E58`(58 4E) 与 `0x5055`(55 50) 独立字节序搜索：仅此一处配对出现，无其他散落

**判断**：XNU payload **尚未嵌入**，仅写入 72 B XNUP 头（含 `usb` 标记与字段 2/49）。这与任务说明
"loader 阶段可能尚未嵌入 payload，缺失属正常"一致 → **符合预期，非缺陷**。

另：payload 本体（Mach-O，magic `d00dfeed`）确实存在于 gzip 流之后追加的 494,189 B DTB 块中
（前 4 B `d00dfeed` = MH_MAGIC_64），但那是 `bootshim`/`-dtb` 通道，与 XNUP 容器无关。

---

## 7. 与 dipper 参考产物对比 — **无参考产物可比**

```
$ find tmp -name 'boot-dipper*.img'          → 空
$ find tmp work -name '*dipper*.img' -o -name 'boot-dipper*'  → 空
```

**无参考产物可比**。build report §4 亦自述"主机上没有 dipper 产物可比"，本次独立搜索确认该前提为真。
可用的间接量化对照仅限：

| 项 | 实测值 | 参照 |
|---|---|---|
| FD 大小 | 7,340,032 (0x700000) | `configs/sdm845.conf` FD_SIZE 固定 0x700000 |
| FFS 数量 | 85 | 无法与 dipper 比对（无产物） |
| loader.efi | 72,704 PE32+ ARM64 | 无 dipper 对应件 |

---

## 8. 结论汇总

| # | 检查项 | 实测 | 结论 |
|---|---|---|---|
| 1 | 文件事实（大小/哈希/类型） | 6,567,936 B，`8f34e2f7…2b18aa`，Android bootimg / PE32+ ARM64 | **PASS** |
| 2 | boot header 可解析 + 尺寸自洽 | `ANDROID!` v1，page 2048，kernel 6,563,133，ramdisk 1，cmdline 空；2048+3205×2048+2048 = 6,567,936 精确闭合 | **PASS** |
| 3 | loader.efi 真在 FV 内 | 从 img 逐层解包提取 PE32，sha256 `cc4e117c…debe362` == 本次构建件（非 68,096 预置件） | **PASS** |
| 4 | FV 结构 + FvLength 自洽 | `_FVH` 原始 0 / L1 1 / L3 1；FvLength 0x700000 == FD_SIZE == BlockMap 1792×4096 | **PASS** |
| 4b | FFS 数量 | **85**（自 0x48 步进遍历，含 XnuLoader D82F808B） | **PASS** |
| 5 | 身份 PCD | `Xiaomi\0MI 8 UD\0equuleus\0` @ FVMAIN+0x470068；`MI 8` 仅 1 次（即 UD 本身） | **PASS** |
| 5b | 身份是否改干净 | **`dipper` 2 处残留**：1 处厂商预置路径（良性）、**1 处在 loader.efi 内 DT token 表** | **FAIL（局部）** |
| 6 | XNUP magic | 存在 1 处 @ blob+0x7000C0，72 B 头、无 payload | **符合预期 / PASS** |
| 7 | 与 dipper 参考产物对比 | 无任何 dipper img 产物 | **无法验证（无参照物）** |

### 关注事项（concerns）
1. **loader.efi 内硬编码 `dipper` DT token**（loader 偏移 0xC50C），loader 二进制中 `equuleus`/`MI 8`/`MI 8 UD` 均为 0 次
   → 平台侧身份已改、loader 侧身份未改。真机前应确认该 token 是否参与机型匹配。
2. FVMAIN_COMPACT 与 XnuLoader 的来源上游仍是 `dipper.fdf.inc`（build report §6 已记录），与上条同根。
3. ramdisk 仅 1 字节（占位），boot.img 无可用 ramdisk —— 若后续 stage 依赖 ramdisk 需另作安排。
4. XNUP 仅头无 payload —— 符合当前阶段定义，但不可据此认为"XNU 可启动"。
5. 厂商预置 blob 内含 `/home/work/dipper-q-stable-build/…` 与 `qcom/sdm845/polaris/*.mbn` 路径，
   属预置件自带，**不代表**本次构建误用 dipper 配置。

### 可复现路径
全部中间层保留于 `/tmp/g4b-verify/`：`blob.bin`（L1 7,340,296 B）、`dtb.bin`（494,189 B）、
`FVC` 切片、`FVMAIN_from_img.fv`（GUIDed 段）、`FVMAIN_dec.bin`（L3 解压）、`FVMAIN.fv`（== Build/FV/FVMAIN.Fv）、
`loader_from_fv.efi`（72,704 B，sha `cc4e117c…`）、`ffs_expanded.bin`（30,587,274 B，全 FFS 解压拼接）。