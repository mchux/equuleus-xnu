# BBB-1：mi8-dualboot-lab 双系统引导设计分析（面向 equuleus）

- 日期：2026-12-02
- 上游：`/tmp/mi8-dualboot-lab`（dipper / 小米 8，README:1-3）
- 目标机：equuleus（小米 8UD），当前 `boot`(sde45) = yy1 镜像，iOS 已能跑
- 约束：纯主机只读；未执行任何 adb / fastboot；未读 APFS/VFS 源码
- 引用格式：`文件:行号`，行号以本仓库当前版本为准

---

## 0. 一句话结论

**上游的「Android」不是分区切换，而是一个写 magic + warm reset 的 EFI 小应用**；Android 的
kernel/DTB/ramdisk **始终留在 boot 分区里，以「被 BootShim patch 过的原 Android 内核」形式
与 UEFI FD、iOS 载荷（XNUP）**一起打进同一个 boot.img**。菜单只是决定「BootShim 复制完 FD 后
跳回原 Android 内核，还是让 UEFI 起来并加载 iOS 加载器」。
→ **没有 recovery 分区、没有新分区、没有 GPT 改动、没有 ESP**。这与「Android 放哪」的直觉答案
（放 recovery / 放新分区）**都不一样**。

---

## 1. 四份必读文档摘要（带行号）

### 1.1 `docs/USAGE.md`（25 行）

| 问题 | 答案 | 证据 |
|---|---|---|
| 开机看到什么 | 图形菜单：两张系统卡片（Android / iOS）+「高级选项」+ 底部启动按钮；默认选中 Android，显示 **10 秒倒计时** | USAGE.md:5 |
| 怎么选 | 音量上/下移动焦点，**短按电源**执行；触控点卡片=只选择，点底部按钮=执行 | USAGE.md:7 |
| 选 Android 后走什么路径 | 文档本身**未写**（只写「执行」）。真实路径见 §3.1：加载 FV 内 `Reboot2PayloadApp` → 写 magic → warm reset → BootShim 分支回原 Android 内核 | USAGE.md:7 + Reboot2PayloadApp.c:20-28 |
| 怎么切回默认 | 高级选项 →「UEFI 启动管理」→ 对某条目按 `Default`，写入 `boot.default` | USAGE.md:13 + bootmgr.c:174-179 |
| 一次性 vs 持久 | **两者都有**。倒计时/本次选择 = 一次性（`boot.current`，`confd_set_save(...,false)` **不落盘**）；`boot.default` = 持久（落盘到 config 文件） | bootmenu.c:114-140（`boot.current` + `set_save false`）；bootmgr.c:178 |
| 倒计时语义 | 只控制**启动选择**，不给 iOS 内核设运行时长上限 | USAGE.md:9 |
| 首次输入 | 任意按键/触控**取消本次开机计时**，之后不再恢复 | USAGE.md:5；bootmenu_hercules.inc:531-534 只在未交互时创建 timer |

其他要点：iOS 用户数据是 **RAMFS + 双槽存档**（USAGE.md:19）；iOS 滑动关机卡圈是已知未修问题
（USAGE.md:21）；缺字库时显示 `Local UI font pack required` 且**不自动倒计时**（USAGE.md:25）。

### 1.2 `docs/INSTALL.md`（59 行）

**文件类型表（INSTALL.md:5-11）**——这是全仓库最关键的 4 行：

| 文件 | 用途 |
|---|---|
| `HerculesBootMenu.efi` | AArch64 UEFI 应用，提供菜单 |
| `HerculesBootMenu.ffs` | 同应用的 FFS 封装，**GUID `6d77b2bb-69eb-42ab-becf-4f40c89568c3`** |
| `AndroidHandoff.efi/.ffs` | 「配合匹配双启动 BootShim 使用的 **Android 交接模块**」 |
| 本机生成字库 RAW FFS / 自行组装的手机 `boot.img` | 均**不在 Release 内** |

- **`.efi`/`.ffs` 不能直接刷到 boot 分区**（INSTALL.md:13）；完整 boot.img 不随仓库分发（README.md:24）。
- 适用目标明确写 **dipper**，且「其他容量、版本或设备不得套用本机分区数值」（INSTALL.md:17）。
- 项目**不自动解锁、不重分区、不格式化**（INSTALL.md:17）。
- 源码集成 6 步（INSTALL.md:33-38）：构建纯 UI → 生成字库 RAW FFS → 集成到**自备的兼容
  edk2-sdm845 固件**（应用 GUID / Android 交接 GUID / iOS 加载器入口须匹配）→ **保留自己的原
  Android 内核、DTB 和 ramdisk**（交接模块依赖匹配的 BootShim，「单独放入交接模块不能替代该引导链」）
  → 自备 iOS 材料 → 组装完整 boot 并检查容量后 RAM 临时启动。
- **FFS 必须按宿主 FDF 的压缩/固件卷布局集成，不能用十六进制覆盖**（INSTALL.md:40）。
- 先 `fastboot boot` 临时验证（不改变正式 boot，INSTALL.md:44），再仅针对 boot 受保护写入
  （INSTALL.md:46），回退用自己哈希核验过的原 boot（INSTALL.md:52）。
- **还需 `HerculesBootConfig.ffs`（GUID `4b0364cf-1c5b-47aa-9073-d7b5039ce49b`）**，封装
  `simpleinit.static.uefi.cfg`，启用同款界面/10 秒默认 Android/两个入口；**只复制 UI 应用不会
  自动加载这些配置**（INSTALL.md:55，README.md:70 同文重复）。
- FDF 模板：`source/edk2-integration/UI.fdf.inc.example`、`Fonts.private.fdf.inc.example`（INSTALL.md:57）。

### 1.3 `docs/STORAGE.md`（19 行）

- 128 GB 闪存 / 8 GB RAM / 分给 XNU 的内存 / 只读系统卷 / 可写数据卷是**不同层次**（STORAGE.md:3）。
- `/private/var` 是 **RAMFS**，原上限 1.5 GiB（STORAGE.md:5）；应用与用户数据同一数据卷，周期保存到
  闪存中的**双槽归档**（STORAGE.md:5）。只读 APFS 根卷统计 ≠ 可写余量（STORAGE.md:5）。
- 装两个测试 App 后出现 `database or disk is full`，把 RAMFS 上限提到 **1920 MiB** 后截图恢复，
  初期可写余量约 546 MiB；**这是局部缓解，不是把 iOS 扩成几十 GB**（STORAGE.md:7）。
- **为什么没做对半分区**：物理布局未变；扣除其他分区后离线草案约**各 60.7 GB**，但「仅修改 GPT 条目
  不会把 RAMFS 变成磁盘可写文件系统」，还需闪存写入后端、完整备份、迁移验证、存储边界同步
  （STORAGE.md:9-11）。**该迁移没有执行**（STORAGE.md:13）。
- 归档双槽 + 头最后提交 + CRC（STORAGE.md:17）。

**结论：上游没有「对半分区」的存储方案，iOS 侧根本没有数十 GB 可写磁盘后端。** 上游的
「darwin 分区」只是一个 **24 GiB 的 APFS 容器载体**（存 iOS 系统卷/数据卷镜像），不是给 iOS
当可写 home 用的。

### 1.4 `docs/BUILD.md`（54 行）

- **公开构建只生成 UI 和 Android 交接的 EFI/FFS**；**不构建固件卷、手机 boot 镜像、XNU、Apple
  用户空间或 IPSW**，也不执行手机命令（BUILD.md:5）。
- 主要源码在 `source/simple-init/`（BUILD.md:7），平台依赖按 `UPSTREAM_SOURCES.json` 固定版本（BUILD.md:7）。
- 环境：Linux/WSL + Git + Python3 + GCC/G++ + **AArch64 GNU 交叉工具链** + Clang + Make + Gettext +
  **uuid-dev** + **edk2 BaseTools 依赖**（BUILD.md:11）；apt 清单见 BUILD.md:15-20。
- 三条命令（BUILD.md:26-30）：
  ```
  python tools/prepare_sources.py --dest local/edk2-sdm845
  bash tools/build_ui_components.sh
  python tools/package_components.py --workspace local/build-ui/workspace --out dist/ui
  ```
- `HERCULES_PORT_ROOT` 可指向已有的固定版本平台树；脚本用**模块专用 DSC**，不引用 XNU/Darwin 包、
  不读 `XNU_PAYLOAD`、不生成/刷写 `.img`（BUILD.md:32）。
- Clang 用 `FIX_CLANG=1`（BUILD.md:34）。
- `dist/ui/` = UI EFI/FFS + Android 交接组件 + 清单 + SHA256（BUILD.md:36）。
- 主机测试 `tools/run_host_tests.py` 覆盖 10 秒默认 Android / 首键取消 / 返回不恢复计时等
  （BUILD.md:41-46）。

**能否只编 bootmenu 不重编整个 UEFI：能。** 见 §5.2 的实现级证据。

---

## 2. 补充证据（文档未写、但决定设计的源码事实）

### 2.1 两个系统条目都是 `mode = "efi"`，靠 FV 内文件 GUID 定位

`source/edk2-integration/simpleinit.static.uefi.cfg:1-27`：

```cfg
boot { hercules_skin = true  title = "Android / iOS"  timeout = 10  default = "android"
  configs {
    android { mode="efi" desc="Android (MIUI)" ... extra { efi_fv_guid = "801a189c-e4a4-4195-85c2-64c5450a15ee" } }
    ios     { mode="efi" desc="iOS 16.5"       ... extra { efi_fv_guid = "d82f808b-ecca-4bb8-8e9f-9b9bafc490f5" } }
  } }
```

- **android 的 GUID `801a189c-…` = `Reboot2PayloadApp.inf:4` 的 `FILE_GUID`**（交叉验证：
  `tools/package_components.py:5` 里 `ANDROID='801a189c-…'`）。
- **ios 的 GUID `d82f808b-…` = XNU loader 应用的 FILE GUID**（`UI.fdf.inc.example:10` 注释明确写
  "Keep your existing compatible XNU loader (GUID d82f808b-…)"；我们自己的
  `work/edk2/Platform/Xiaomi/sdm845/dipper.fdf.inc` 里 `FILE APPLICATION = d82f808b-… { SECTION PE32 = XnuLoaderPkg/Binary/loader.efi }`）。
- 路由实现 `source/simple-init/src/boot/efi.c:26-57` `locate_fv_guid()`：从
  `efi_fv_guid` 构造 `MEDIA_FW_VOL_FILEPATH_DEVICE_PATH`，再 `gBS->LoadImage` + `StartImage`
  （efi.c:100-107、efi.c:149）。**即：菜单只是「按 GUID 从当前 FV 里 LoadImage 一个 EFI 应用」。**

### 2.2 「Android 交接模块」到底是什么：写 magic + warm reset

`source/edk2-integration/Reboot2PayloadApp.c:12,20-28`：

```c
#define LINUX_BOOT_ACQUIRED_MAGIC 0x5241
UINT16* ptr = (UINT16*)0x17FE00000;
for(int i = 0; i < 128; i++) *(ptr + i) = LINUX_BOOT_ACQUIRED_MAGIC;
WriteBackInvalidateDataCacheRange(ptr, 256);
gRT->ResetSystem(EfiResetWarm, EFI_SUCCESS, 0, NULL);
```

它**不加载内核、不读分区、不切 slot**——只是往固定物理地址 `0x17FE00000` 写 256 B 的 `0x5241`，
然后 warm reset。

### 2.3 BootShim 读这个 magic，决定「回 Android」还是「起 UEFI」

`source/device-adapters/dipper/BootShim.Dualboot.S`：

- `_Start`（:38-52）：在 `0x17FE00000` 起扫描 **128 个 16-bit** 找 `0x5241`（`mov w7,#0x5241`）。
- **找到** → `_ClearFlags`（:112-123）：把该区 32×8 B 清零，然后 `b _KernelStart`（:123）
  → **回到原 Android 内核**（`_KernelStart` 在 :5-8，offset 在 patch 时填入）。
- **没找到** → `_ChargerProbe`（:54-68）充电模式探测（非 0 则也直接回内核），否则 `_CopyUEFI`
  （:70-79）把 FD 复制到 `UEFI_BASE`，再把紧随其后的 `XNUP` 载荷复制到 `0xF0000000`
  （:81-98），最后 `_Entry`（:100-103）`br x5` 跳进 UEFI。

即：**「选 Android」= 让 shim 走 magic 分支；「选 iOS」= 让 shim 走复制 FD 分支，再由菜单
LoadImage iOS loader**。magic 是**一次性的**（BootShim 用完即清零 :112-123），warm reset 后
RAM 内容保留是这条链的前提。

`source/device-adapters/dipper/README.md:3` 原文印证：
> "It reads the warm-reset magic written by AndroidHandoff, then either enters the original Android
> kernel or copies the UEFI region to its configured base."
`README.md:5` 警告：magic 地址、branch patch、UEFI_BASE/UEFI_SIZE 都是 Mi8 内存图专用，
**换机型必须重做 reserved-memory 与 reset-survival 分析**。

### 2.4 Android boot 在物理上「在哪」：在 boot.img 的 kernel 段里

`tools/compose_dipper_boot.py` 是整个答案的核心：

| 行 | 事实 |
|---|---|
| :7 | `--device` **只接受 `choices=['dipper']`** |
| :10-15 | 读**原 boot.img**，断言 `ANDROID!`、page=4096、header v0（:13 `Only legacy header version zero is supported`）；解压得 linux + appended DTB |
| :16 | 断言 `len(fd)==0x700000` —— **FD 必须正好 7 MiB** |
| :17 | 读 XNUP 载荷，断言 magic `0x50554e58` |
| :24 | **剔除名为 `usb` 的条目**（一次性启动，不暴露 fastboot） |
| :29-33 | 用 kernelpatcher 把 BootShim **patch 进原 Android 内核头部**，并写 `image_size = len(patched)+len(fd)+len(payload)` |
| :34-35 | `uncompressed = patched_kernel + FD + payload`，用 `libdeflate-gzip -12` 压 |
| :36 | `kernel = compressed + dtb`（**原 DTB 原样保留**），ramdisk 用原 boot 的 ramdisk |
| :37-38 | 重算 SHA1、拼 header |
| :39 | 断言 `0 < len(image) <= --boot-partition-bytes` |
| :41 | report 里 `'flashed': False`、`'device_test':'NOT RUN'` |

→ **Android 内核/DTB/ramdisk 一个字节都没搬出 boot 分区**；它们只是被 BootShim 头部 patch 后
与 UEFI FD + iOS 载荷**同处一个 boot.img**。`docs/FIRMWARE-v0.2.md:9` 原话：
> "完整 boot 是目标设备原 Android 内核/DTB/ramdisk、宿主 UEFI 和自备载荷的组合。"

### 2.5 「持久默认」落在哪：`logfs` 分区（或 ESP），不是 boot

- `source/simple-init/src/confd/uefi.c:60-67`：
  ```c
  static void load_default(){
    if(try_default(fsvol_lookup_by_part_label("logfs")))return;
    if(try_default(fsvol_lookup_by_part_label("esp")))return;
    tlog_warn("no logfs or esp found");
  }
  ```
  `try_default()` 还要求卷**非只读且有文件系统**（uefi.c:54-56）。
- 配置前缀 `PcdConfDefaultPrefix = "\\simpleinit.uefi"`（`SimpleInit.dec:45`），运行时文件名
  `<prefix>.cfg`（uefi.c:44-47）。
- 点击「Default」→ `confd_set_string("boot.default", ident)`（bootmgr.c:178）；菜单初始选中读
  `confd_get_string("boot.default","android")`（bootmenu_hercules.inc:524-526）。
- 一次性选择：`boot.current` + `confd_set_save("boot.current",false)`（bootmenu.c:121-122）
  → **不落盘**。

**对 equuleus 的意义（重要）**：我们设备上 **`logfs` 分区存在**——sda10，
start 16384 / size 16384（512 扇区）= **8 MiB**（`facts.md:50`；`recovery-authoritative.md:95`）。
这正是 SimpleInit 的**首选**配置落盘位置，无需新建分区。其文件系统类型未实测
（GPT type GUID `bc0330eb-…` 非标准值，见 §6 未解问题）。

### 2.6 菜单如何被拉起

`bootmenu.c:114-140` `bootmenu_boot()`：选定条目后
`gui_run_and_exit(after_exit)`（bootmenu.c:137）→ 由 `after_exit` 按 `boot.current` 走
`run_boot_efi()`（efi.c:81-163）。菜单本身是 `SimpleInitMain.efi`（`UefiMain`，
`src/main/uefimain.c:77`；`SimpleInitMain.inf:4` FILE_GUID `6D77B2BB-…` 即 `HerculesBootMenu.ffs` 的 GUID），
`bootmenu_draw()` 先试 `bootmenu_hercules_draw()`（bootmenu.c:483）。

---

## 3. 四个关键判断

### Q1：Android boot 存哪？

**答：不新增任何位置。Android 内核/DTB/ramdisk 留在 `boot` 分区，被 BootShim patch 后与 UEFI FD
和 iOS 载荷打进同一个 boot.img。**

| 候选 | 结论 | 依据 |
|---|---|---|
| 放 `recovery` 分区 | **否**。recovery 只用于 TWRP/备份，从未作为 Android 启动源 | INSTALL.md:19-25 只把 recovery 当恢复入口；compose_dipper_boot.py 只读原 boot |
| 放新建分区 | **否**（对 Android 而言）。新建的只有 `darwin`（APFS 载体），与 Android 无关 | FROM-ZERO.md:170-179；STORAGE.md:9-13 |
| 放文件系统让 UEFI 读 | **否**。UEFI 不读 Android 的 kernel 文件；Android 内核是被 shim 直接跳转执行的 | BootShim.Dualboot.S:5-8,112-123 |
| **打包进 boot.img** | **是**（唯一路径） | compose_dipper_boot.py:29-39；FIRMWARE-v0.2.md:9 |

补充：`AndroidHandoff.efi` 本身**不含** Android 内核（它是 30 行的 magic 写入器，
Reboot2PayloadApp.c 全文 30 行），也不是「把内核搬到别处」的工具。

### Q2：bootmenu 怎么集成？

**答：不是替换现有 FFS，不是追加裸文件，也不是独立 ESP —— 而是「重新封装进宿主 FV」：
①替换同 GUID 的应用（`6d77b2bb`）②新增交接应用（`801a189c`）③新增配置 FFS（`4b0364cf`）
④可选新增两个字库 RAW FFS（`e71a7a5c` / `30c1b010`），全部按宿主 FDF 重新 GenFfs + 重压 FV。**

- 替换 vs 追加：`HerculesBootMenu.ffs` 的 GUID `6d77b2bb` **就是** edk2-sdm845 里
  `SimpleInitMain` 的 FILE_GUID（`work/edk2/GPLDrivers/Library/SimpleInit/src/main/SimpleInitMain.inf:4`；
  `SimpleInit.dec:63` 的 `gSimpleInitFileGuid`）。所以它**替换**同名文件，而不是多一个。
  同理 `HerculesBootConfig.ffs`（`4b0364cf`）在 stock FV 中不存在 → **新增**；
  `AndroidHandoff.ffs`（`801a189c`）也不存在 → **新增**。
- 为什么不能 hex 覆盖：INSTALL.md:40「FFS 文件需按宿主 FDF 的压缩和固件卷布局集成，不能用十六进制
  覆盖文件来替代重新封装」；且我们的 FD 是 `FVMAIN_COMPACT`（LZMA GUIDed 压缩 FV 包 FVMAIN），
  改内容必须重压整卷。
- 不是独立 ESP：`UI.fdf.inc.example:1` 首行即 "Merge into your compatible host FV, not a phone
  partition."；`efi.c:26-57` 的 `locate_fv_guid` 从**当前 FV**取设备路径，不看 ESP。
- 打包工具链：`tools/package_components.py:10-12` 用 `GenFw -z` → `GenSec EFI_SECTION_PE32` →
  `GenFfs -t EFI_FVILETYPE_APPLICATION -g <guid> -s`；配置用 `FREEFORM` + `RAW` + `UI` 两个 section
  （package_components.py:20-21），与 `UI.fdf.inc.example:5-8` 一致。

### Q3：能否在现有 yy1 镜像上增量实现（不重做整个系统）？

**答：能「增量改 boot.img」，但「增量改 FD」空间上已接近临界，需要重编 FV（不是重做系统）。**

实测（本轮真实读取，只读）：

| 事实 | 数值 | 证据 |
|---|---|---|
| 当前 FD | `7,340,032 B` = `0x700000` | `work/runs/yy1-stage0-md0/SDM845_UEFI.fd` |
| FD 结构 | 单 FV `FVMAIN_COMPACT`，内含 LZMA GUIDed section 包 `FVMAIN`（LZMA GUID `ee4e5898…` 命中 @0x10DC8） | 本机 python 解析 |
| `FVMAIN` 未压缩 | `31,537,600 B`（30.08 MiB） | `FVMAIN.Fv` |
| `FVMAIN` 空间 | `TOTAL=0x1E139C0`，`TAKEN=0x1E139B8` → **仅剩 8 字节** | `FVMAIN.Fv.txt:1-2` |
| `FVMAIN_COMPACT` 压缩后 | used 6,211,213 / free **1,128,819 B (1.08 MiB)** | 解析 |
| 已有 SimpleInitMain(`6d77b2bb`) | 在 FV 内，占 **8,540 KiB** | FVMAIN.Fv 索引 |
| 已有 XnuLoader(`d82f808b`) | 在 FV 内，占 71.6 KiB | 同上 |
| 缺失 `Reboot2Payload`(801a189c) / Config(4b0364cf) / 字库 | 均 **不在** FV 内 | 同上 |

→ **`FVMAIN` 已 100% 满（8 B 余量）**。任何新增文件都必须**重跑 FDF/GenFv 重压 FVMAIN**，不能
在现有二进制上打补丁。但这是「重编 FV」而非「重做系统」：源码树 `work/edk2` 完整、
`SimpleInitMain.efi`（8.9 MB，CLANG38 产物）已存在、`BootShim.Dualboot.{S,bin}` 已存在、
`mkbootimg.py` 与 `compose` 流程已有等价脚本（`work/runs/yy1-stage0-md0/build.sh`）。

**boot 分区容量实测（决定能否装下）**：

| 项 | 字节 |
|---|---|
| boot 分区 | 131,072 × 512 = **64 MiB**（`facts.md:133`） |
| 当前 yy1 镜像 | 21,663,744 B（20.66 MiB），已用 23.43 MiB 口径 → 余 **40.57 MiB** |
| Android 原 boot 解压 kernel | 41,752,608 B（39.8 MiB）+ appended DTB 7,598,892 B |
| 估算合成镜像（shim+FD+android_kernel_gz+XNUP → gzip-6 → +DTB+ramdisk） | **46,973,133 B = 44.80 MiB**，余 **19.20 MiB**（gzip-9：44.73 MiB / 余 19.27 MiB） |

→ **容量可行**（本轮实测压缩，非估算）。

### Q4：equuleus 与 dipper 的差异点（只列影响本设计的）

| # | 项 | equuleus（实测） | dipper（上游） | 影响 |
|---|---|---|---|---|
| 1 | **boot header version** | **v1**，page 4096，`recovery_dtbo_size=0`，header_size 1648（`boot-backup.img` 解析） | v0 legacy（compose_dipper_boot.py:13 硬断言 v0） | **必须改 composer**：现脚本直接 `assert header_version==0` 会拒绝我们的镜像 |
| 2 | **boot 分区容量** | 64 MiB（facts.md:133） | 上游同样传 `--boot-partition-bytes`，实测 64 MiB 够（余 19.2 MiB） | 可沿用断言，但数值须本机传 |
| 3 | **动态分区 (retrofit)** | 是：无 `super` 节点，由 system(sde48)+vendor(sde47)+cust(sda18) 拼 5,167,382,528 B（diff-vs-dipper.md:11 行） | 静态 GPT 分区 | 与本设计**无关**（我们不碰 Android 分区），但**禁止**把 Android 内核放 super |
| 4 | **magic 地址 0x17FE00000** | 6/8 GB 机型均在 6 GiB 边界(`0x1_8000_0000`)以下 → 地址合法；**但 reserved-memory 与 warm-reset 存活未验证** | Mi8 专用（README.md:5 明确警告） | **必须本机验证**；若与 `removed_region`/`qcom_*` 预留区冲突需改址（两侧同时改） |
| 5 | **`removed_region` / `ramdump_fb` / `ramoops`** | `0x85fc0000+73MiB` / `0xaf000000+16MiB` / `0xb0000000+4MiB` —— 与 dipper **逐字节一致**（diff-vs-dipper.md:7 行） | 同 | 有利：magic 区不在这些范围内 |
| 6 | **`qseecom` 预留** | **20 MiB @0x8ab00000**（非 dipper 的 seecom 60 MiB） | seecom 60 MiB @0x86d00000 | 与 magic 区无关，但 iOS 侧 TZ 假设须重取 |
| 7 | **DTB 形态** | append-dtb（kernel 尾部多 dtb + board-id 选择，board-id 实测 0x4f=79），**本机构建不产 dtbo.img** | overlay（产 dtbo） | composer 的 `d.unused_data` 取 DTB 逻辑**可用**（我们 boot.img 尾部确有 7,598,892 B dtb），但**不要**造 dtbo overlay |
| 8 | **Android 内核压缩** | gzip，解压后 41,752,608 B，`ARM\x64` 魔数在 offset 56 ✅ | 同 | kernelpatcher 的 ARM64 branch patch 前置条件满足 |
| 9 | **分辨率 / DPI** | 1080×2248，DPI **410**（`work/edk2/Platform/Xiaomi/sdm845/equuleus.dsc:25-28`） | 1080×2248，DPI 410（HerculesUiOnly.dsc:20-22） | **完全一致** → 布局/字体/安全区**零改动** |
| 10 | **触控** | FTS `0x49@i2c-3`，irq **tlmm31**，rst **tlmm32**（diff-vs-dipper.md:3 行）——与 dipper 三 pin 一致 | FTS 同 pin | **可复用** dipper 的 `HerculesFtsDxe`（但固件名 e8 vs e1，且 8UD 无 Atmel） |
| 11 | **`logfs` 分区（持久默认落盘点）** | **存在**：sda10，8 MiB（facts.md:50） | 上游用 `logfs` 或 `esp`（uefi.c:63-65） | **有利**：无需新建分区即可持久化 `boot.default`；FS 类型待确认 |
| 12 | **BootShim 双启动分支** | 我们树里 `BootShim.Dualboot.S` 是**上游的删减版**（无 `_ChargerProbe`、无 XNUP 二次复制），`BootShim.bin` 用 `PAYLOAD_BASE` 单分支 | 完整双启动分支 | 需**替换为上游完整版**（见 §5.3） |
| 13 | **BuildShim 里的 XNUP 目标地址** | 我们 `Makefile:7 PAYLOAD_BASE ?= 0xF0000000`，与上游 :97 一致 | 0xF0000000 | **一致，可沿用** |

---

## 4. 与「Android boot 放哪」相关的三个常见误解（明确否证）

1. ❌「Android 放 recovery，iOS 占 boot」——上游从不这样。recovery 始终是 TWRP 入口（INSTALL.md:19-25）。
2. ❌「Android 放一个新建分区，菜单切换 GPT」——上游只有 `darwin`（APFS 载体）新建，且明确
   「仅修改 GPT 条目不会把 RAMFS 变成磁盘可写文件系统」（STORAGE.md:11）。
3. ❌「UEFI 读 Android 的 kernel 文件再 kexec 式启动」——没有这种代码路径；Android 是被 shim
   **直接 `b _KernelStart` 跳转**（BootShim.Dualboot.S:5-8,123）。

---

## 5. equuleus 实施路径（分阶段，每阶段可独立验收）

> 总原则：**boot 分区是唯一写入点**；FD 重编在主机完成；每阶段先 `fastboot boot` 临时验证再落盘。

### 阶段 B1（主机，零风险）— 环境与产物基线
1. 复用 `work/edk2` 现有树（已含 SimpleInit 源码、`BootShim.Dualboot.S`、`mkbootimg.py`）。
2. 从 `/tmp/mi8-dualboot-lab` 取：`source/simple-init/src/gui/interface/core/{bootmenu_hercules.inc,hercules_tap_guard.h,hercules_target.h}`、
   `source/edk2-integration/{Reboot2PayloadApp.c,.inf,HerculesUiOnly.dsc,UI.fdf.inc.example,Fonts.private.fdf.inc.example}`、
   `source/device-adapters/dipper/`（FTS + charger_probe + HerculesCharger.ld）、`tools/{compose_dipper_boot.py,make_local_font_pack.py,package_components.py}`。
3. 生成目标头：写 `profiles/` 风格的 json（primary=android/`801a189c-…`，secondary=ios/`d82f808b-…`），
   跑 `generate_target_profile.py`（:10 会拒绝空 GUID），得到 `hercules_target.h` + `simpleinit.static.uefi.cfg`。
4. 字库：`make_local_font_pack.py`（fonttools==4.68.0，输入须为自有合法字库），产出
   `HerculesFont-{regular,bold}.ffs`（GUID `e71a7a5c-…` / `30c1b010-…`，FONTS.md:18-21）。

### 阶段 B2（主机）— 重编 FD
5. 在 `Platform/Qualcomm/sdm845/sdm845.fdf` 的 `[FV.FvMain]`（:208 附近）与 `DEVICE_DXE_FV_COMPONENTS`
   （`Platform/Xiaomi/sdm845/dipper.fdf.inc`，被 `equuleus.dsc:12` 引用）中：
   - 保留 `INF src/main/SimpleInitMain.inf`（替换为含 hercules 的源码即可，**GUID 不变**）；
   - 追加 `INF Platform/RenegadePkg/Application/Reboot2PayloadApp/Reboot2PayloadApp.inf`（GUID `801a189c`）；
   - 追加 `FILE FREEFORM = 4b0364cf-… { SECTION RAW = …/simpleinit.static.uefi.cfg  SECTION UI = "simpleinit.static.uefi.cfg" }`；
   - 追加两个字库 `FILE FREEFORM`（RAW）；
   - **不要**重复加入同 GUID 的 INF 与 FILE（INSTALL.md:57）。
6. `build.sh` 现有 `FD_BASE=0xCE000000 / FD_SIZE=0x00700000` 与 `HerculesUiOnly.dsc:17` 一致，沿用。
7. 验收：`FVMAIN.Fv.txt` 的 `TAKEN <= TOTAL`；FD 仍 **恰好 7,340,032 B**（compose 脚本 :16 硬断言）；
   用 `grep` GUID 确认 5 个 GUID 全在（`6d77b2bb`/`801a189c`/`4b0364cf`/`e71a7a5c`/`30c1b010`/`d82f808b`）。

### 阶段 B3（主机）— 改写 composer 以支持 equuleus
8. **必须改的 4 处**（其余逻辑可复用）：
   - :7 `choices=['dipper']` → 增加 `'equuleus'`；
   - :13 `assert header_version==0` → equuleus 是 **v1**：允许 v1，并处理
     `header_size=1648`、`recovery_dtbo_size=0`、`signature` 区（v1 有 4×`AVB` 字段，原样保留即可，
     因为我们不做 AVB 重签）；
   - :16 `len(fd)==0x700000` 保留（我们 FD 正好 0x700000 ✅）；
   - :12 的 `page==4096`、`second_size==0` **equuleus 满足**（实测 page 4096、second 0）✅。
9. 注意 :27 `assert b'loader_return_after=' not in payload` —— 我们 yy1 的 payload 需检查是否含该项。
10. 输入：`--original-boot work/8ud-baseline/boot-backup.img`（64 MiB 原 boot 备份，sha 已知）、
    `--firmware <新 FD>`、`--shim BootShim.Dualboot.bin`、`--kernelpatcher <自建>`、
    `--payload <XNUP>`、`--boot-partition-bytes 67108864`。
11. 产物验收：`composition-report.json` 的 `bytes <= 67108864`；本轮预演值 ≈ 46.97 MB（§Q3）。

### 阶段 B4（主机）— 修 BootShim 双启动分支
12. 我们树 `work/edk2/tools/BootShim/BootShim.Dualboot.S` 比上游少了
    `_ChargerProbe`（上游 :54-68）与 FD 后 XNUP 二次复制（上游 :81-98），`diff` 已确认。
    → **以 `/tmp/mi8-dualboot-lab/source/device-adapters/dipper/BootShim.Dualboot.S` 为准**替换，
    并按 FROM-ZERO.md:230 联编 `charger_probe.c` + `HerculesCharger.ld`。
13. `make UEFI_BASE=0xCE000000 UEFI_SIZE=0x00700000`（`build.sh:121` 已是此形式）。
14. 必须保留：magic 扫描（:38-52）、`_ClearFlags` 清零（:112-123）、XNUP→`0xF0000000`（:81-98）。

### 阶段 B5（设备，需 owner 授权 + 备份就绪）
15. 先 `fastboot boot` 临时验证（INSTALL.md:44；FROM-ZERO.md:232 验收清单：菜单触控/误触取消/
    高级页返回/10 秒无操作 Android/首次输入取消/Android 桌面/进入 TWRP/关机充电）。
16. 通过后仅写 `boot`，全长回读 + SHA256 + GPT/Recovery 前后比对（FROM-ZERO.md:236-238）。
17. 回退：写回 `boot-backup.img`（sha 已记录）。

### 阶段 B6（可选）— 持久默认
18. 若 `logfs`(sda10, 8 MiB) 可被 UEFI FAT 驱动挂载 → 在其中放 `\simpleinit.uefi.cfg` 即可持久化；
    否则退回「菜单每次选择 + `boot.current` 不落盘」的一次性模式（功能仍完整）。

---

## 6. 未解问题 / 风险（必须在本机验证，不得假设）

| # | 风险 | 说明 | 缓解 |
|---|---|---|---|
| R1 | **`0x17FE00000` 在 equuleus 的合法性** | 地址 < 6 GiB，6/8 GB 机型都覆盖；但与哪个预留区相邻、warm reset 后是否保留**未实测** | 读 `/proc/iomem` 与 dts reserved-memory 交叉确认；必要时改址（shim 与 app 同步改） |
| R2 | **`logfs` 文件系统类型未知** | GPT type `bc0330eb-…` / unique `60fce24a-…` 均非标准 GUID（`recovery-authoritative.md:95`）；本机备份只有 139,264 B 的头/尾，覆盖不到 logfs（需 16,777,216 B 偏移） | 下次可读设备时 `dd` 该分区头部判断是否 FAT |
| R3 | **header v1 + AVB** | equuleus boot header v1 含 AVB 字段；上游 composer 只支持 v0 且不做重签。虽然 `vbmeta` flags=3（验证+hashtree 均 disabled，见 facts.md:140），仍应在临时启动验证阶段确认 bootloader 不校验 | 临时 `fastboot boot` 验证；失败则只在 `--header_version 1` 路径上保留原 AVB 区不改 |
| R4 | **kernelpatcher 缺失** | 上游只提供调用接口（compose:29），不下载预编译 patcher（device-adapters/dipper/README.md:5） | 需从固定上游树取匹配源码自行构建；或先实现等价 patch（改 ARM64 `b` 指令 4 处 + image_size 字段） |
| R5 | **`FVMAIN` 已满（8 B）** | 任何新增都必须重跑 GenFv 重压；`FVMAIN_COMPACT` 压缩后余 1.08 MiB（≈5.5 MiB 未压缩） | 若字库过大挤爆，可裁字库子集（FONTS.md:37 本就只裁界面所需字符） |
| R6 | **equuleus 无 dtbo** | append-dtb 形态；composer 取 DTB 用 `decompressor.unused_data`（:15），我们实测尾部 dtb 7,598,892 B 可正常取到 | 不需造 overlay；但若后续要 board-id 选择多 dtb，需另写逻辑 |
| R7 | **iOS 侧存储边界** | STORAGE.md:9-13 明确「未实现对半分区」；darwin 24 GiB 是 APFS 载体而非可写 home | 与本设计无关，但**不要**把「双系统菜单可用」误报为「iOS 有 24 GiB 可写空间」 |
| R8 | 上游 FTS 驱动仅 dipper/FTM5 有证据 | FIRMWARE-v0.2.md:3；8UD 固件名 `st_fts_e8.ftb` 而非 `e1` | 触控需单独验证；失败时菜单仍可用音量键+电源键（USAGE.md:7） |

---

## 7. 关键文件清单（本报告引用的全部证据）

**上游 `/tmp/mi8-dualboot-lab`**
- `docs/USAGE.md`（25 行）、`docs/INSTALL.md`（59 行）、`docs/STORAGE.md`（19 行）、`docs/BUILD.md`（54 行）
- `docs/FROM-ZERO.md:230-240`、`docs/PORTING.md:9-13,34`、`docs/FIRMWARE-v0.2.md:9`、`docs/STATUS.md:9-20`
- `source/edk2-integration/simpleinit.static.uefi.cfg:1-27`
- `source/edk2-integration/Reboot2PayloadApp.c:12,20-28` / `.inf:4`
- `source/edk2-integration/UI.fdf.inc.example:1-11`、`HerculesUiOnly.dsc:14,20-25`
- `source/simple-init/src/boot/efi.c:26-57,81-163`
- `source/simple-init/src/gui/interface/core/bootmenu.c:114-140,351,387,483`
- `source/simple-init/src/gui/interface/core/bootmenu_hercules.inc:113-129,524-534`
- `source/simple-init/src/gui/interface/bootmgr/bootmgr.c:174-179`
- `source/simple-init/src/confd/uefi.c:60-67`
- `source/simple-init/SimpleInit.dec:45,63`
- `source/device-adapters/dipper/BootShim.Dualboot.S:5-8,38-52,54-68,70-103,112-123`
- `source/device-adapters/dipper/README.md:3,5,7`
- `tools/compose_dipper_boot.py:7,10-16,24,27,29-41`
- `tools/build_ui_components.sh:34-38`、`tools/package_components.py:5,10-12,20-21`
- `tools/make_local_font_pack.py:8,12,20-21`、`tools/generate_target_profile.py:10,17-19`

**本机 equuleus 侧**
- `work/runs/yy1-stage0-md0/{SDM845_UEFI.fd,boot-equuleus-yy1.img,build.sh,payload.bin}`
- `work/edk2/workspace/Build/equuleus/RELEASE_GCC5/FV/{FVMAIN.Fv,FVMAIN.Fv.txt,FVMAIN_COMPACT.Fv}`
- `work/edk2/Platform/Qualcomm/sdm845/sdm845.fdf:27-34,60-86,208,227,229-253`
- `work/edk2/Platform/Xiaomi/sdm845/{equuleus.dsc,dipper.fdf.inc}`
- `work/edk2/tools/BootShim/{BootShim.S,BootShim.Dualboot.S,Makefile}`
- `work/edk2/GPLDrivers/Library/SimpleInit/src/{main/SimpleInitMain.inf,confd/uefi.c}`
- `work/8ud-baseline/{facts.md,diff-vs-dipper.md,boot-backup.img,recovery-authoritative.md}`
