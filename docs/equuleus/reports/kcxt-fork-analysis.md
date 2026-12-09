# L 任务：kcxt/edk2-sdm845 fork 的 equuleus 支持分析（纯主机只读）

- 时间：2025-12-01（本地）
- 分析对象：`<WORKSPACE>/tmp/pi-github-repos/runtime-m46R4x/63879cba3e42c00951ffd4cb9534a2c133f06136f0fe2da0758d110c182c9632`（下称 KCXT）
- 对照对象：`<WORKSPACE>/work/edk2`（下称 OURS，commit `e1952621`，远程 `github.com/edk2-porting/edk2-sdm845.git`）
- 约束：只读；未 adb/fastboot、未构建、未下载、未装包、未修改任何仓库文件（本文件除外）
- **一句话结论：KCXT 的 `equuleus` 支持是假的**——它的 `device_specific/equuleus.dtb` 与它自己的 `dipper.dtb` **逐字节相同**（sha256 完全一致），`equuleus.dsc` 只是 `dipper.dsc` 的 3 行改动，且仍 `FLASH_DEFINITION = dipper.fdf`。这个 fork 对我们**没有任何可移植的新东西**，也**不能**解决我们的引导问题。真正的线索不在这个 fork 里，而在「DTB 到底有没有被送到 UEFI」这条链上（见 §4.3）。

---

## 0. 读取用的工具（主机现状，实测）

```
$ command -v dtc fdtdump fdtget   → 全部 missing   # 主机没有 dtc，不能 dtc -I dtb -O dts
$ python3 -V                      → Python 3.14.10
$ command -v aarch64-linux-gnu-gcc clang nasm iasl docker podman abootimg → 全部 missing
$ command -v gcc                  → /usr/bin/gcc（仅宿主 x86_64）
```

因此 DTB 解析改用手写 Python FDT 解析器（`/tmp/fdt2.py`、`/tmp/fdtnodes.py`，直接按 FDT 规范读 header + 结构块，不依赖 libfdt），结果与 `i1-boot-test-with-real-dtb.md` 里已有的 dtc/dtb 解析结论一致（交叉验证通过）。

---

## 1. Q1：KCXT 的 `equuleus.dtb` 是不是「真的」

### 1.1 命令与结果

```
$ cd <KCXT> && sha256sum device_specific/equuleus.dtb
54dac87914edea4d29377da9e3295425028f5b9bbdbfe24f58f8bf18f70fc47f  device_specific/equuleus.dtb
$ ls -l device_specific/equuleus.dtb
-rw-r--r-- 1 <USER> <USER> 494189 12月  1 18:35 device_specific/equuleus.dtb
$ sha256sum device_specific/*.dtb | sort          # 25 个 dtb 全量
54dac87914edea4d29377da9e3295425028f5b9bbdbfe24f58f8bf18f70fc47f  dipper.dtb
54dac87914edea4d29377da9e3295425028f5b9bbdbfe24f58f8bf18f70fc47f  equuleus.dtb      ← 与 dipper 完全相同
2b6eb2a33bbc3426ed92afb7cb3eacb031b1fe79f2a185bad9eb744740b10c7d  polaris.dtb
2b6eb2a33bbc3426ed92afb7cb3eacb031b1fe79f2a185bad9eb744740b10c7d  polaris-8g.dtb
dad59a3de58eca0cd1d166133aaf0ef4956cc8164bdc079dde35b5e73074da10  enchilada.dtb
dad59a3de58eca0cd1d166133aaf0ef4956cc8164bdc079dde35b5e73074da10  enchilada-8g.dtb
9a5c832508fe5e349d39e2765c5908dde182b66381fc8801a6ced432a29b9f04  fajita.dtb
9a5c832508fe5e349d39e2765c5908dde182b66381fc8801a6ced432a29b9f04  fajita-8g.dtb
（其余 17 个互不相同）
```

### 1.2 FDT 语义解析（model / compatible / board-id）

```
# KCXT equuleus.dtb（= dipper）
magic=0xd00dfeed totalsize=494189 version=17 last_comp=16
/model  model       = "Xiaomi Technologies, Inc. Dipper new P1 v2.1 cn"
/model  compatible  = "qcom,sdm845-mtp" "qcom,sdm845" "qcom,mtp"
/model  qcom,board-id = 00 00 00 33 00 00 00 00   → 0x33 = 51
/model  qcom,msm-id   = <321 0x20001>

# OURS equuleus-real.dtb（从设备 /proc/device-tree 用 dtc -I fs 回编）
sha256=51f75a8699ab2cb6a40efd029bcc0ae01b82e6b986ad2e218a1b357919beffa4  size=480677
/model  model       = "Xiaomi Technologies, Inc. Equuleus MP v2.1"
/model  compatible  = "qcom,sdm845-mtp" "qcom,sdm845" "qcom,mtp"
/model  qcom,board-id = 00 00 00 4f 00 00 00 00   → 0x4f = 79
```

### 1.3 三者对照表（关键交付物）

| 文件 | sha256 | 大小 | FDT ver | model | qcom,board-id | 节点数 | 属性数 | 判定 |
|---|---|---|---|---|---|---|---|---|
| KCXT `device_specific/equuleus.dtb` | `54dac879…c47f` | 494189 | 17 | **Dipper new P1 v2.1 cn** | **0x33 (51)** | 3223 | 16414 | **dipper 副本，假的** |
| KCXT `device_specific/dipper.dtb` | `54dac879…c47f` | 494189 | 17 | Dipper new P1 v2.1 cn | 0x33 | 3223 | 16414 | 与 equuleus 逐字节相同 |
| OURS `FdtBlob_compat/equuleus.dtb`（HEAD@e1952621 原始内容） | `54dac879…c47f` | 494189 | 17 | Dipper new P1 v2.1 cn | 0x33 | 3223 | 16414 | 同一个 dipper 副本 |
| OURS `8ud-baseline/equuleus.dtb.bak-dipper-copy`（替换前备份） | `54dac879…c47f` | 494189 | 17 | Dipper new P1 v2.1 cn | 0x33 | 3223 | 16414 | 同上 |
| OURS `8ud-baseline/equuleus-real.dtb`（`/proc/device-tree` 回编） | `51f75a86…ffa4` | 480677 | 17 | **Equuleus MP v2.1** | **0x4f (79)** | 3237 | 15526 | 真 equuleus |

```
$ git -C <OURS> show HEAD:Platform/Xiaomi/sdm845/FdtBlob_compat/equuleus.dtb | sha256sum
54dac87914edea4d29377da9e3295425028f5b9bbdbfe24f58f8bf18f70fc47f   ← 上游仓库本身就是错的
$ git -C <OURS> show HEAD:Platform/Xiaomi/sdm845/FdtBlob_compat/dipper.dtb | sha256sum
54dac87914edea4d29377da9e3295425028f5b9bbdbfe24f58f8bf18f70fc47f
```

### 1.4 「kcxt 这份是否与我们回编的一致」——不一致，差异在哪

**结论：KCXT 的这份 = 我们的 dipper 副本（`54dac879`），与我们的真实回编件（`51f75a86`）不一致。**

差异不是「`dtc -I fs` 丢节点」，而是**两台不同机器**。结构对比（`/tmp/fdtnodes.py`）：

```
A = KCXT equuleus.dtb (= dipper)   nodes=3223  props=16414
B = OURS equuleus-real.dtb         nodes=3237  props=15526
只出现在 A(dipper) 的节点（22 个）：/soc/fingerprint_fpc、/soc/i2c@a98000/atmel_mxt_ts_640u@4a（Atmel 触摸）…
只出现在 B(equuleus) 的节点（36 个）：/soc/fingerprint_synaptics、/soc/i2c@a98000/ndt@50、/soc/i2c@a98000/ndt@72、
                                    /soc/i2c@a88000/rtmv20@34、/soc/pinctrl@03400000/rtmv20/…、/soc/force_vdd_vreg …
属性集不同的节点：916 个
  典型：/chosen        A-only: []      B-only: kaslr-seed, linux,initrd-start/end, pureason   ← 运行时属性，正常
        /cpus/cpu@N    A-only: linux,phandle  B-only: clock-frequency                        ← dtc 重编语义差异，正常
```

- `rtmv20`（显示桥）、`ndt`（Novatek 触摸）、`fingerprint_synaptics` 正是 **Mi 8 Pro / UD（equuleus）** 的器件；`atmel_mxt_ts_640u`、`fingerprint_fpc` 正是 **Mi 8（dipper）** 的器件。⇒ `51f75a86` 是**真 equuleus**，`54dac879` 是**真 dipper**，判断无歧义。
- `dtc -I fs` 回编**没有丢节点**（3237 ≥ 3223，仅少了 `linux,phandle` 这类由 dtc 重新分配 phandle 的冗余属性，多了 `/chosen` 运行时属性）；`/memory` 也从「设备实际、已被 bootloader 打补丁」的状态完整回编出来（见 §4.3 第 3 条，这条很重要）。
- **KCXT 并没有提供「原始 dtb」这件稀缺品**——它提供的还是那份 dipper 副本。因此「kcxt 有真 equuleus dtb」这个前提**不成立**。

### 1.5 Q1 判定

| 问题 | 答案 |
|---|---|
| KCXT equuleus.dtb 是真的吗 | **否**（model=Dipper、board-id=0x33、与 dipper.dtb 同 sha256） |
| 与我们的两份比 | 与 `54dac879` **完全一致**；与 `51f75a86` 不一致（不同的机器） |
| 差异原因 | 是 dipper 的 DTB，不是 `dtc -I fs` 丢节点 |

### 1.6 意外收获：厂商 boot img 里有一份「原厂 equuleus DTB 表」（间接证实 §1.3 的判断）

`work/8ud-baseline/boot-backup.img`（可用 Android 出厂 boot 分区备份）的 kernel 段（gzip 内核）尾部是 **18 份串联 DTB**（多板型选择表），逐份解析结果：

```
idx offset    len     model                                    board-id    msm-id
  0 15162561 337905  Qualcomm … SDM845 SIM                    0x10        0x141/0x10000
  1 15500466 339156  Qualcomm … SDM845 RUMI                   0x0f        0x141/0x10000
  2 15839622 411919  Qualcomm … MSM sdm845 v1 MTP             0x08        0x141/0x10000
  3 16251541 408628  Qualcomm … MSM sdm845 v1 CDP             0x01        0x141/0x10000
  4 16660169 343013  Qualcomm … SDM845 V2 RUMI                 0x0f        0x141/0x20000
  5 17003182 422106  Qualcomm … MSM sdm845 V2 MTP             0x08        0x141/0x20000
  6 17425288 412505  Qualcomm … MSM sdm845 V2 CDP             0x01        0x141/0x20000
  7 17837793 407213  Qualcomm … SDM845 QRD                    0x0b        0x141/0x10000
  8 18245006 411094  Qualcomm … SDM845 V2 QRD                 0x0b        0x141/0x20000
  9 18656100 412271  Qualcomm … sdm845 4K Display Panel MTP   0x08/0x01   0x141/0x10000
 10 19068371 408960  Qualcomm … sdm845 4K Display Panel CDP   0x01/0x01   0x141/0x10000
 11 19477331 407605  Qualcomm … sdm845 4K Display Panel QRD   0x0b/0x01   0x141/0x10000
 12 19884936 479275  Xiaomi … Equuleus P0 v2                   0x46        0x141/0x20000
 13 20364211 479564  Xiaomi … Equuleus P0 v2.1                 0x46        0x141/0x20001
 14 20843775 479275  Xiaomi … Equuleus P1 v2                   0x47        0x141/0x20000
 15 21323050 479564  Xiaomi … Equuleus P1 v2.1                 0x47        0x141/0x20001
 16 21802614 479275  Xiaomi … Equuleus MP v2                   0x4f        0x141/0x20000
 17 22281889 479564  Xiaomi … Equuleus MP v2.1                 0x4f        0x141/0x20001   ← 与本机一致
```

三点价值：

1. **交叉验证 §1.3**：本机型号是「Equuleus MP v2.1」→ idx17（board-id **0x4f**、msm-id 0x141/0x20001）与我们 `51f75a86` 回编件的 model/board-id **完全一致**，说明「真 DTB」判断正确，而 KCXT/上游那份 `54dac879`（0x33）**不对应本机任一板型**。
2. **原厂 DTB 可直接取**（比 `/proc/device-tree` 回编件更「原厂」）；配方（本轮**未执行**，需授权）：
   ```bash
   dd if=work/8ud-baseline/boot-backup.img bs=1 skip=$((4096+22281889)) count=479564 of=<factory-equuleus-mp-v2.1>.dtb
   ```
3. **形态差异是硬事实**：厂商 append 的是「18 份多板型表」，我们只 append「1 份」，且历史上那份还是 board-id=0x33（本机 0x4f 无一匹配）。⇒ 若怀疑 ABL 的 DT 选择器，最直接的替代方案是**把这份 18 份原厂表整体 append**（形态与厂商 100% 一致）。

---

## 2. Q2：KCXT 的 `equuleus.dsc` 与我们的差在哪

### 2.1 KCXT `sdm845Pkg/Devices/equuleus.dsc` 全文（共 26 行，与 `dipper.dsc` 同为 26 行，全文贴出）

```ini
[Defines]
  PLATFORM_NAME                  = sdm845Pkg
  PLATFORM_GUID                  = 28f1a3bf-193a-47e3-a7b9-5a435eaab2ee
  PLATFORM_VERSION               = 0.1
  DSC_SPECIFICATION              = 0x00010019
  OUTPUT_DIRECTORY               = Build/$(PLATFORM_NAME)
  SUPPORTED_ARCHITECTURES        = AARCH64
  BUILD_TARGETS                  = DEBUG|RELEASE
  SKUID_IDENTIFIER               = DEFAULT
  FLASH_DEFINITION               = sdm845Pkg/Devices/dipper.fdf        ← 仍是 dipper 的 FDF

!include sdm845Pkg/sdm845Pkg.dsc

[BuildOptions.common]
  GCC:*_*_AARCH64_CC_FLAGS = -DXIAOMI_PIL_FIXED=1

[PcdsFixedAtBuild.common]
  # System Memory (5GB)
  gArmTokenSpaceGuid.PcdSystemMemorySize|0x15AE00000

  gsdm845PkgTokenSpaceGuid.PcdMipiFrameBufferWidth|1080
  gsdm845PkgTokenSpaceGuid.PcdMipiFrameBufferHeight|2248

  gsdm845PkgTokenSpaceGuid.PcdDeviceVendor|"Xiaomi"
  gsdm845PkgTokenSpaceGuid.PcdDeviceProduct|"MI 8 UD"
  gsdm845PkgTokenSpaceGuid.PcdDeviceCodeName|"equuleus"
```

### 2.2 KCXT `dipper.dsc` → `equuleus.dsc` 差异（全量，仅 3 处）

```
$ diff -u sdm845Pkg/Devices/dipper.dsc sdm845Pkg/Devices/equuleus.dsc
@@ -12,7 +12,7 @@
 [BuildOptions.common]
-  GCC:*_*_AARCH64_CC_FLAGS = -DXIAOMI_PIL_FIXED=1 -DDISPLAY_DPI=410 -DENABLE_SIMPLE_INIT
+  GCC:*_*_AARCH64_CC_FLAGS = -DXIAOMI_PIL_FIXED=1
@@ -22,5 +22,5 @@
-  gsdm845PkgTokenSpaceGuid.PcdDeviceProduct|"MI 8"
-  gsdm845PkgTokenSpaceGuid.PcdDeviceCodeName|"dipper"
+  gsdm845PkgTokenSpaceGuid.PcdDeviceProduct|"MI 8 UD"
+  gsdm845PkgTokenSpaceGuid.PcdDeviceCodeName|"equuleus"
```

即：**只改了两个 SMBIOS 字符串，并把 `-DENABLE_SIMPLE_INIT` / `-DDISPLAY_DPI=410` 拿掉**（等于 KCXT 的 equuleus 连 SimpleInit UI 都不编，只有文本控制台）。`FLASH_DEFINITION` **没有**改成 equuleus 自己的 fdf，仓库里也**根本不存在** `equuleus.fdf`（`sdm845Pkg/Devices/` 下只有 dipper/enchilada/fajita/perseus/polaris/m1892/odin/845 等 fdf）。⇒ KCXT 的 equuleus = dipper 的完整 DXE 集合 + 两个字符串。

### 2.3 与 OURS `Platform/Xiaomi/sdm845/equuleus.dsc` 的结构性差异

两者属于**不同代码代**（`sdm845Pkg/` vs `Platform/Qualcomm/sdm845/ + Silicon/Qualcomm/`），逐行 `diff` 无意义，按要素对照：

| 要素 | KCXT（2021 代，`sdm845Pkg/`） | OURS（e1952621，`edk2-msm` 式布局） |
|---|---|---|
| 平台公共 DSC | `!include sdm845Pkg/sdm845Pkg.dsc` + `CommonDsc.dsc.inc` | `!include Platform/Qualcomm/sdm845/sdm845.dsc` |
| FDF / 设备 BSP 卷 | `FLASH_DEFINITION = sdm845Pkg/Devices/dipper.fdf`（整份设备 FDF，含全部高通预编译 DXE） | `FLASH_DEFINITION = Platform/Qualcomm/sdm845/sdm845.fdf` + `DEVICE_DXE_FV_COMPONENTS = Platform/Xiaomi/sdm845/dipper.fdf.inc` |
| 设备专有二进制 | `sdm845Pkg/Binary/845/…`（老 submodule） | `Platform/EFI_Binaries/Drivers/sdm845/…`（新 submodule `edk2-msm-binary`） |
| 帧缓冲 | 1080 × 2248 | 1080 × 2248（一致） |
| 设备身份 PCD | `PcdDeviceVendor` / `PcdDeviceProduct` / `PcdDeviceCodeName`（`gsdm845PkgTokenSpaceGuid`，见 2.5） | `PcdDeviceVendor` / `PcdDeviceProduct` / `PcdDeviceCodeName`（`gRenegadePkgTokenSpaceGuid`，`"equuleus"`） |
| SimpleInit | `-DENABLE_SIMPLE_INIT`（dipper 有，equuleus 被去掉） | `-DENABLE_SIMPLE_INIT -DENABLE_LINUX_SIMPLE_MASS_STORAGE`（我们补的 `-I`/`--no-relax` 见 2.4） |
| XnuLoader / UniXNU / DarwinBoot | **完全没有**（见 2.4） | 有（HackiOS 路线） |

### 2.4 KCXT 是否自带 `XnuLoaderDxe`？与我们补的三块冲突吗？

```
$ grep -rn -i 'xnuloader\|darwin\|hackios' --include='*.dsc' --include='*.inc' --include='*.sh' --include='*.md' <KCXT>
（无任何命中）
```

- **KCXT 不自带 `XnuLoaderDxe`**，也没有 `UniXNULib`、没有 `XnuLoaderPkg/DarwinBootPkg`、没有任何 `XNU_PAYLOAD` 概念。它就是纯 WoA/通用 UEFI（BDS + SimpleInit UI）。
- **不存在「冲突」问题，因为根本不同源**：我们补的三块里，`-I$(MI8_ROOT)/bootloader/uefi-compat`、`UniXNULib|UniXNUPkg/...`、`XnuLoaderPkg/Driver/XnuLoaderDxe/XnuLoaderDxe.inf` 引用的包/路径在 KCXT 树里都不存在，任何形式的「只 copy dsc 片段」都会直接构建失败（Package 找不到）。要移植 XnuLoader 层，等于把 `UniXNUPkg/ + XnuLoaderPkg/ + DarwinBootPkg/ + bootloader/uefi-compat/ + fdf 的 FILE APPLICATION 段 + 我们的 `-I` 标志` 整套搬过去——那是「换构建树」而不是「借片段」。
- 反过来，KCXT 的 `equuleus.dsc` 也**没有**任何我们能用的新东西：`PcdDeviceCodeName|"equuleus"`、`PcdDeviceProduct|"MI 8 UD"`、1080×2248 我们**早就有**。

### 2.5 KCXT 是否用 `PcdDeviceCodeName` 等设备身份 PCD？值是什么？

```
sdm845Pkg/sdm845Pkg.dec:65:  gsdm845PkgTokenSpaceGuid.PcdDeviceCodeName|"sdm845"|VOID*|0x0000a303
sdm845Pkg/Devices/equuleus.dsc:  gsdm845PkgTokenSpaceGuid.PcdDeviceCodeName|"equuleus"
sdm845Pkg/Drivers/PlatformSmbiosDxe/PlatformSmbiosDxe.c:988,991 → 只用于 SMBIOS 字符串（Product / CodeName）
```

- 有。值 = `"equuleus"`（`PcdDeviceProduct = "MI 8 UD"`、`PcdDeviceVendor = "Xiaomi"`）。
- **用途仅限 SMBIOS**：全仓库只有 `PlatformSmbiosDxe` 读它，写进 SMBIOS Type1 的 Version/Product 字段。**它不参与任何设备选择、不参与 DTB 选择、不参与 USB/显示初始化**。（OURS 侧同样：`grep -rn PcdDeviceCodeName --include=*.c` 只命中 `Platform/RenegadePkg/Drivers/PlatformSmbiosDxe/PlatformSmbiosDxe.c`。）
- ⇒ 「设备身份 PCD」不是我们失败的杠杆点，改它不会有任何运行时效果（除了 SMBIOS 字符串）。

### 2.6 KCXT 版引用的 DTB 路径是什么（`device_specific/equuleus.dtb` 怎么被拼进去）

**关键：不在 DSC 里，也不进 FD；由 `build.sh` 在打包阶段拼到 boot img 的 kernel 段尾部。**

- `sdm845Pkg/CommonDsc.dsc.inc` / `sdm845Pkg/Devices/845.fdf` / `dipper.fdf` 里**没有任何 `.dtb` 引用**（`grep -n 'dtb\|FdtBlob'` 无命中，只有 FdtLib / DtPlatformDtbLoaderLib 的库类名）。
- `sdm845Pkg/FdtBlob/` 只有 4 个**内核 mainline DTB**（enchilada/fajita/beryllium/polaris，94–96 KB）；**没有 dipper、没有 equuleus**（和 OURS 的 `FdtBlob/` 完全同源的局限）。
- 真正拼接处（`build.sh` `_build()`）：

```bash
gzip -c < workspace/Build/sdm845Pkg/${_MODE}_GCC5/FV/SDM845PKG_UEFI.fd > workspace/uefi-${DEVICE}.img.gz
cat workspace/uefi-${DEVICE}.img.gz  device_specific/${DEVICE}.dtb > workspace/uefi-${DEVICE}.img.gz-dtb
abootimg --create ${OUTDIR}/boot-${DEVICE}.img -k workspace/uefi-${DEVICE}.img.gz-dtb -r ramdisk
```

即 `boot-<dev>.img` 的 kernel 段 = `gzip(FD) ‖ 裸 dtb`，**DTB 从未被编进 FD**。

### 2.7 Q2 小结

| 问题 | 答案 |
|---|---|
| KCXT 自带 XnuLoaderDxe | 否 |
| KCXT 的 DTB 注入机制 | `build.sh` 把 `device_specific/<dev>.dtb` **拼在 gzip(FD) 之后**作为 boot img kernel 的尾部（append-DTB），不编进 FD；DSC/FDF 完全不引用 dtb |
| 与我们三块补充冲突 | 不冲突也不可能共存（包/路径不存在）；无「借片段」可行性 |
| 设备身份 PCD | `PcdDeviceCodeName="equuleus"`，**仅 SMBIOS 用途**，不改任何硬件行为 |

---

## 3. Q3：KCXT `build.sh` / `Dockerfile` 与官方版的差异（构建方式）

### 3.1 `build.sh` 关键流程（KCXT，`sdm845Pkg` 代）

```bash
DEVICES=( dipper enchilada … odin-base akershus equuleus )        # 21 个，README 设备表同序

_build(){  # 每个设备
  source "${_EDK2}/edksetup.sh"
  make -C "${_EDK2}/BaseTools"                                    # ① 现场编 BaseTools（含 GenFw/GenFv）
  [ GEN_ACPI ] && iasl -ve sdm845Pkg/AcpiTables/${DEVICE}/Dsdt.asl # 可选，默认 false（未实现）
  build -s -n 0 -a AARCH64 -t GCC5 \
        -p "sdm845Pkg/Devices/${DEVICE}.dsc" -b ${_MODE} -D FIRMWARE_VER=${GITCOMMIT}
  gzip -c < workspace/Build/sdm845Pkg/${_MODE}_GCC5/FV/SDM845PKG_UEFI.fd > workspace/uefi-${DEVICE}.img.gz
  cat workspace/uefi-${DEVICE}.img.gz device_specific/${DEVICE}.dtb > …img.gz-dtb
  abootimg --create ${OUTDIR}/boot-${DEVICE}.img -k …img.gz-dtb -r ramdisk
}

# 环境
export CROSS_COMPILE="${CROSS_COMPILE:-aarch64-linux-gnu-}"
export GCC5_AARCH64_PREFIX="${CROSS_COMPILE}"
export PACKAGES_PATH="${_EDK2}:${_EDK2_PLATFORMS}:${_EDK2_LIBC}:${_SIMPLE_INIT}:${PWD}"
export WORKSPACE="${PWD}/workspace"
echo > ramdisk                     # ramdisk = 1 字节文件
python3 assets/generate-logo.py "${GITCOMMIT}"
bash "${_SIMPLE_INIT}/scripts/gen-rootfs-source.sh" …   # SimpleInit 根文件系统（**无条件**生成）
```

### 3.2 逐项回答

| 问题 | 答案（证据） |
|---|---|
| 如何选 DTB / 拼到哪 | `cat gzip(FD) device_specific/<dev>.dtb`，再 `abootimg -k` 打包；**DTB 是 boot img kernel 的尾部 append-DTB，不进 FD**（与 OURS 的 `Silicon/platform.sh.inc:platform_build_kernel` 机制**完全同构**，差别只在 OURS 还在前面多拼了 `BootShim.bin`） |
| 编译器 | **`-t GCC5` + `CROSS_COMPILE=aarch64-linux-gnu-`**（aarch64 GCC 交叉编译器），不是 clang，没有 CLANG38 选项，也没有 `--toolchain` 开关 |
| 是否调用 GenFw / 哪个 BaseTools | 是：`make -C edk2/BaseTools` 现场编译，用 **`edk2` 子模块 `fea7901d`** 那一代的 BaseTools（GenFw/GenFv 均为 2021 原版，**无任何本地补丁**） |
| 产物名与结构 | `boot-<dev>.img`（Android boot img，header_version=1，page_size=2048 由 abootimg 定）；kernel = `gzip(FD)‖dtb`；**不含 BootShim**（FD 自带 ARM64 Linux Image 头：`sdm845Pkg/Devices/dipper.fdf`/`845.fdf` 的 `0x00000000|0x00008000 DATA = {…"ARM\x64"…}`，并由 ABL 直接当 Image 引导）；ramdisk = 1 字节占位 |
| FD 基址/大小 | `BaseAddress = 0xd0000000`、`Size = 0x00600000`（6 MB，`BlockSize 0x1000 × 0x600`） |
| 是否用 `abootimg` | **是**（`abootimg --create … -k … -r ramdisk`），依赖里明确列了 `abootimg` |
| 与我们官方版（OURS）的差异 | OURS `build.sh` 是 `edk2-msm` 代：`--toolchain`（默认 **CLANG38**）、`configs/<soc>.conf` + `configs/devices/<dev>.conf` 驱动（`FD_BASE=0xCE000000`、`FD_SIZE=0x700000`）、`platform.sh.inc` 钩子链、**先编 `tools/BootShim` 并把 `BootShim.bin` 拼在 FD 前**、`mkbootimg.py`（自带 python 打包，不用 abootimg）、`--uart/--installer-zip` 等 |

### 3.3 `Dockerfile` / `docker-compose.yml`（构建环境 = 「能成功构建」的关键信息）

```dockerfile
FROM ubuntu:20.04
ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get -y install build-essential uuid-dev iasl nasm gcc-aarch64-linux-gnu \
      abootimg python3-distutils python3-pil python3-git gettext locales \
    && rm -rf /var/lib/apt/lists/* && locale-gen en_US.UTF-8
ENV LANG en_US.utf8
WORKDIR /build
COPY . .
CMD ["/bin/bash"]
```

```yaml
services: { edk2: { build: . , volumes: [ ".:/build" ] } }
```

- 发行版：**Ubuntu 20.04**；GCC：`gcc-aarch64-linux-gnu` = **9.4.0**（20.04 仓库版本）；`iasl`（ACPI 编译器）、`nasm`（x86 侧）、`abootimg`（打包）、`python3-distutils`（edk2 BaseTools 的 python 脚本要 `distutils`，Python 3.12 起已移除）、`python3-pil`（generate-logo）、`python3-git`、`gettext`（`msgfmt` 译 SimpleInit 的 .po）。
- **edk2 / edk2-platforms 子模块 commit**：见 §5。
- ⇒ 这是一个「**2021 年 GCC 交叉编译 + 老 BaseTools + 老 python**」的封闭环境，正是它当年能构建成功的原因；它**不使用** clang，因此我们踩到的 `LLVM ≥ 20 + --emit-relocs + LTO → GenFw 报 ERROR 3000 / identical offsets 检查失败` 那一整类问题在 KCXT 环境里**不存在**。

---

## 4. Q4：能不能用这个 fork 解决问题

### 4.1 三选一：**B**

> **B. 只借它的 `device_specific/equuleus.dtb` 与 `equuleus.dsc` 片段，仍用我们现有构建链。**

但要说得更准确：**这个 fork 的可借项实际为「零」**——
- 它的 `equuleus.dtb` **不能借**：那是 dipper 副本（`54dac879`），借过来等于把我们刚修好的 `51f75a86` 又退回错误状态；
- 它的 `equuleus.dsc` 片段**没有新信息**：`PcdDeviceCodeName="equuleus"` / `"MI 8 UD"` / 1080×2248 我们已有；它「证明」的只是「equuleus 是 dipper 的派生设备」，这一点我们已从 `diff dipper.dsc equuleus.dsc`（见 4.4）自行得出；
- 它唯一的**正面价值是「负证据」**：它把「换 DTB / 换仓库 / 换 PCD 身份」这一整条假设链**证伪**了（21 个设备里 equuleus 也是 dipper 复制品，而同一份代码在 dipper 上被公认可用）。

**为什么不是 A（用 KCXT 构建 boot_equuleus.img 再加 XnuLoader 层）**
1. 需要把 `UniXNUPkg/ + XnuLoaderPkg/ + DarwinBootPkg/ + bootloader/uefi-compat/` 全套搬到 `sdm845Pkg` 代代码树上，并重写 fdf 的 `FILE APPLICATION` 段与 `[LibraryClasses]`——跨代移植工作量 ≥ 重做一个新平台，且要在 2021 年代码上重打一遍 `LLVM20/GenFw` 类补丁；
2. KCXT 的 equuleus 连 `-DENABLE_SIMPLE_INIT` 都被去掉，等于没有 UI 的裸 BDS，HackiOS 交互层等于从零开始；
3. 更要命：**它连 2021 年的 equuleus 都没验证过**（DTB 是 dipper 副本），我们搬过去只会把「未验证的旧代码」叠加在「未验证的新代码」上，故障定位自由度归零。

**为什么不是 C（整体换到 Docker + gcc 流程）**
1. 主机实测：`gcc-aarch64-linux-gnu`、`clang`、`nasm`、`iasl`、`docker`、`podman`、`abootimg` **全部 missing**（§0），换流程 = 必须装包（本轮禁止）且要联网拉 5 个 submodule + Ubuntu 20.04 镜像；
2. 换来的是**2011→2021 年的代码代**，把 4 年的 sdm845 USB/显示/UFS 修复、`Platform/EFI_Binaries` 新二进制全部丢掉；
3. 代价与收益完全倒挂（见 4.5）。

### 4.2 若坚持要走 B 的「最小动作」清单

| # | 动作 | 结论 |
|---|---|---|
| 1 | 用 KCXT `device_specific/equuleus.dtb` 替换我们的 `FdtBlob_compat/equuleus.dtb` | **禁止**（= 回退到 dipper 副本） |
| 2 | 借用 KCXT `equuleus.dsc` 的 `PcdDeviceCodeName|"equuleus"` / `PcdDeviceProduct|"MI 8 UD"` | **已具备**，无需动作（且仅 SMBIOS 效果） |
| 3 | 参照 KCXT 在 `CommonDsc.dsc.inc` 用 `DxeDtPlatformDtbLoaderLibDefault` | **已具备**（同名库，见 OURS `Silicon/Qualcomm/QcomPkg/QcomCommonDsc.inc` 链） |
| 4 | 参照 KCXT 的「DTB 只在 build.sh 拼、不编进 FD」 | **已同构**（OURS `Silicon/platform.sh.inc`），且 OURS 额外做了 `FD 内嵌 FdtBlob`（见 4.3 第 2 条），这是我们比它**多**的东西 |

⇒ **B 的实际交付物 = 「不动仓库，只更新认知」**。

### 4.3 「我们失败的原因」更可能是哪一个（排序 + 证据）

先给出三条**新发现的硬事实**（本轮读源码得到，均只读可复核）：

1. **`PrePi` 确实会保存 bootloader 传进来的 DT 指针（x0）**：
   `Silicon/Qualcomm/QcomPkg/PrePi/ModuleEntryPoint.S:29-31`
   ```asm
   _ModuleEntryPoint:
     mov x10, FixedPcdGet64 (PcdDeviceTreeStore)
     str x0, [x10]        // oh my fdt
   ```
   `PcdDeviceTreeStore = 0x83300000`（`Platform/Qualcomm/sdm845/sdm845.dsc:51`）。
   `FdtParserLib.h` 从该地址取指针：`FdtAddress = *(EFI_PHYSICAL_ADDRESS*)FixedPcdGet64(PcdDeviceTreeStore); if (FdtAddress < PcdSystemMemoryBase) return NULL;`
   ⇒ **boot img 尾部的 append-DTB 是 DT 的唯一来源**，不是「摆设」（我一开始以为 BootShim 忽略 x0，读了 `PrePi` 才确认它被使用；BootShim 本身确实不碰 x0，`br x5` 直接跳到 FD 基址）。

2. **`MemoryPeim` 里 `ASSERT(Fdt != NULL)` 在 RELEASE 下不生效**：
   `Silicon/Qualcomm/QcomPkg/Library/MemoryInitPeiLib/MemoryInitPeiLib.c:100-117`
   ```c
   Fdt = GetFdt();
   ASSERT(Fdt != NULL);                                  // RELEASE 下是空操作
   while (fdt_get_memory(Fdt, (int)Node, &MemoryBase, &MemorySize)) { … }
   SIZE_MB_IN (3072, 4608, 4); SIZE_MB_IN (5120, 6656, 6); …
   ```
   我们的构建是 `-b RELEASE`。**如果 x0 无效（NULL/垃圾），这里就是一次裸的空指针解引用 → 在 PEI 阶段死机 → 屏幕停在 bootloader 的米 logo，DXE 全不启动（USB/显示都不会初始化）**。这条路径与「三次 flash 全 OKAY + USB 全程零枚举 + 换 DTB 毫无变化」的现象**完全吻合**。

3. **厂商（可用的）boot img 里 append 的是 18 个串联 DTB，我们只有 1 个裸 DTB**：
   ```
   boot-backup.img（Android 出厂）: kernel_size=22761453 page=4096 gzip=1f8b
     kernel 段内 FDT: 18 个，首尾相接（chained contiguous: True），
     第一个 (off 15162561, len 337905)，最后一个 (off 22281889, len 479564)，末端恰好 = kernel 段末尾
     且该 DTB 有多份（不同 board-id/平台变体），**无 QCDT 表头**
   work/edk2/boot-equuleus.img（我们的）: kernel_size=6549597 page=2048 gzip=1f8b
     kernel 段内 FDT: 1 个 (off 6070963, len 480677)，末尾同样对齐
   ```
   ⇒ 机制**同类**（gzip ‖ append-DTB，无 dt_size 字段），但厂商给的是「多变体 DTB 表」，我们只给 1 份。若 ABL 的 DT 匹配器（`dev_tree_appended` 类逻辑）在同一 blob 里找不到 `platform_id/board_id` 匹配项，**要么拒绝引导（卡 logo），要么回落到自己的 DT 或空指针**。这条对我们尤其危险，因为我们的 DTB（dipper，board-id 0x33）与设备的 0x4f 天生不匹配 —— 但换成真 0x4f 后仍失败，说明**匹配器这条也不足以解释**，仍需“上游没交到/没取到”的实证。

**排序（依据强度：现象吻合度 × 被证伪程度）**

| 排名 | 假设 | 支持证据 | 反对/未证 | 评价 |
|---|---|---|---|---|
| **1** | **其它：DT 实际未送达 UEFI（x0 无效/ABL 未取到 append-DTB）→ RELEASE 下 `MemoryPeim` 空指针死机于 PEI** | PrePi 存 x0 至 0x83300000（源码）；`ASSERT` 在 RELEASE 失效（源码）；现象=卡 bootloader logo、DXE 全灭、**换 DTB 内容毫无变化**（f1/i1 两次实测）；厂商 img 与我们的 append 形态不同（18 vs 1） | 需 ABL/LK 源码或 UART 才能定死；但它是**唯一能解释「内容变化零效果」**的假设 | **最可能** |
| **2** | 构建链（CLANG38 + 两个 BaseTools 本地补丁）产出的 FD 不可运行 | OURS 用 `-t CLANG38` + `basetools-genfw-reloc.patch`（跳过 `r_info==0` / `R_AARCH64_NONE` 的 relocation）+ `basetools-lds-arrays.patch`（把 `(.init_array/.fini_array)` 强行并入 `.text`，否则 GenFw 的「identical ELF/PE/COFF offsets」检查失败）；`-Wl,--no-relax` 只为 equuleus 加了、dipper 没有；**至今没有任何一次「同机自证的对照引导”**（连 dipper 镜像都没在这台机上试过） | 若 FD 完全不可运行，理论上可能连 PEI 都进不去——与排名 1 的现象无法区分 | 高度可疑，**成本最低可证伪**（见 4.5 第 1 步） |
| **3** | 仓库版本 `e1952621` 对 equuleus 支持不完整 | `FdtBlob_compat/equuleus.dtb` 在 HEAD 就是 dipper 副本（`git show HEAD` 实测）；没有 `equuleus.fdf.inc`，`DEVICE_DXE_FV_COMPONENTS` 指向 `dipper.fdf.inc` → equuleus 用的是 **dipper 的 DSDT（`AcpiTables/dipper/DSDT.aml`）+ dipper 的 ButtonsDxe + polaris 的内嵌 DTB**；`diff dipper.dsc equuleus.dsc` 只差字符串与 `--no-relax` | **但 USB 相关的 DXE 全部是 sdm845 通用预编译件**（`Platform/EFI_Binaries/Drivers/sdm845/{UsbPwrCtrlDxe,UsbfnDwc3Dxe,UsbConfigDxe,UsbInitDxe,UsbDeviceDxe,UsbMsdDxe,XhciDxe,XhciPciEmulation}`，`Platform/Qualcomm/sdm845/dxe.fdf.inc`），**没有任何设备专有 USB 件**；且我们这份 equuleus 镜像 ≈ dipper 镜像（append-DTB 都同 sha）。若 dipper 在本机能起，则本条不成立 | 「支持不完整」是真的，但**不足以**解释 USB 全灭 |
| **4** | DTB 内容问题（model / board-id / 节点缺失） | 我们的 append-DTB 曾是 dipper 副本 | **已被实测否证**：换成真 equuleus DTB（`51f75a86`，model/board-id 均正确，i1 报告已从镜像本体反向解析复核）后行为**完全不变**；且 DT 在 UEFI 里只被 `MemoryPeim` / `FdtParserLib` 读取（`grep FdtParserLib` 只命中 `MemoryInitPeiLib`），`board-id` **不参与**任何 UEFI 判定 | **基本排除**（作为「根因」；作为「潜在后续坑」仍要修） |

> 补充（不是根因，但要记住）：equuleus 镜像里的**内嵌** FDT 仍是 polaris 的（`dipper.fdf.inc:22 → FdtBlob/sdm845-xiaomi-polaris.dtb`，FDF GUID `25462CDA-…`），由 `DtPlatformDxe` + `DxeDtPlatformDtbLoaderLibDefault` 只从 FV 取（该库只调 `GetSectionFromAnyFv(&gDtPlatformDefaultDtbFileGuid,…)`），**DXE 阶段的 DT 是 polaris 的、且与我们改的 append-DTB 完全无关**。dipper 也用同一份 polaris，所以这不是我们独有故障点。

### 4.4 顶上的一条关键同构性证据（支撑「不是 equuleus 支持问题」）

```
$ diff Platform/Xiaomi/sdm845/dipper.dsc Platform/Xiaomi/sdm845/equuleus.dsc     # OURS
3c3   PLATFORM_NAME   dipper → equuleus
20a21 >   GCC:*_*_AARCH64_DLINK_FLAGS = -Wl,--no-relax          ← 只有 equuleus 有
27d27 <  # Simple Init
31,32c31,32  PcdDeviceProduct "MI 8"→"MI 8 UD"；PcdDeviceCodeName "dipper"→"equuleus"
38,41d37 <  (removed, HackiOS route) UniXNU/DarwinBoot 三行注释
```
且 `FdtBlob_compat/{dipper,equuleus}.dtb` **同 sha256**、`DEVICE_DXE_FV_COMPONENTS` 同为 `dipper.fdf.inc`。
⇒ 我们的 equuleus 镜像与 dipper 镜像在「影响运行的实体内容」上几乎逐字节等价。**若同一构建链的 dipper 镜像能在这台机器上跑起来，则「equuleus 支持不完整」这一整类假设立即全部出局。**

### 4.5 推荐动作（按信息增益/成本排序，均需另行授权）

1. **（首选，成本最低、信息量最大）做对照实验：构建 `dipper` 镜像（`./build.sh -d dipper`，不加 HackiOS/XnuLoader，不改任何 config），`fastboot boot` 试一次。**
   - dipper 也卡米 logo ⇒ 故障在**构建链/BootShim/DT 交付**（排名 1、2），与设备、DTB 内容无关 → 直接转向「让 DT 真正送达」；
   - dipper 能起（哪怕只到 UEFI 菜单/SimpleInit） ⇒ 故障在 **equuleus 特有部分**（排名 3），再回去查 `PLATFORM_NAME` 相关差异。
2. **把 DT 交付做成可观测**：`./build.sh -d equuleus -u`（`-D USE_UART=1`）产出串口日志镜像；若无机内 UART 引出点，则退而求其次用「**RELEASE→DEBUG**」+ `ASSERT(Fdt!=NULL)` 生效版本（DEBUG 版会 `CpuDeadLoop`/打印，而不是裸空指针），同类信息。**没有这一步，排名 1 与排名 3 永远无法区分。**
3. **append-DTB 形态对齐厂商**：保持「1 份 DTB」不变的前提下，先验证 `kernel_size` 尾部的单 FDT 是否被 ABL 接受；若怀疑匹配器，可按厂商形态把**多份 DTB（dipper + equuleus + polaris）串联**追加（成本极低，改 `Silicon/platform.sh.inc` 的 `cat` 行即可，另需授权改仓库）。
4. **不要**换 KCXT 树、**不要**用 KCXT 的 equuleus.dtb、**不要**装 Docker/gcc（§4.1 已论证）。

**执行顺序建议（含零风险第 0 步）**：

- **第 0 步（零风险，纯主机）**：按 §1.6 配方从 `boot-backup.img` 抽出原厂 equuleus MP v2.1 DTB（idx17，479564 B），与 `8ud-baseline/equuleus-real.dtb` 做结构/属性比对；若一致度极高，后续统一改用「原厂件」，消除「回编件与 ABL/内存补丁不兼容」的最后一点疑虑。
- 第 1 步 = §4.5 第 1 条（dipper 对照实验）；第 2 步 = §4.5 第 2 条（可观测化）；第 3 步 = §4.5 第 3 条（整表 append）。

---

## 5. Q5：KCXT 仓库的基线 commit 与我们的差距

```
$ cd <KCXT> && git log --format='%H %ci %s' -1
d7fa8bd432be45048bde0ea8f945514b0d05a347  2021-12-16 19:00:10 +0800  library: Make sdm845lib's include the memorymap last
  author=Gustave Monce <<UPSTREAM_AUTHOR_EMAIL>>  committer=BigfootACA <<UPSTREAM_COMMITTER_EMAIL>>
$ ls .git/shallow → d7fa8bd432be45048bde0ea8f945514b0d05a347        # 单 commit 浅克隆
$ git remote -v → origin https://github.com/kcxt/edk2-sdm845.git

$ git ls-tree HEAD | grep commit                                   # 子模块指针
160000 commit fea7901dba72eeac526f3ef12a4ad4c539622373  edk2
160000 commit 086a3a3ce6c42c859ee5943eb2c4b6edcefdc241  edk2-platforms
$ ls -la edk2 edk2-platforms → 两个目录**均为空**（子模块未 checkout，无法 `git log` 进目录）
$ cat .gitmodules
  sdm845Pkg/Binary        → edk2-porting/edk2-sdm845-binary.git
  edk2                    → tianocore/edk2.git
  edk2-platforms          → tianocore/edk2-platforms.git
  sdm845Pkg/AcpiTables    → git.renegade-project.org/edk2-sdm845-acpi.git
  sdm845Pkg/Library/StdLib→ tianocore/edk2-libc.git
  sdm845Pkg/Library/SimpleInit → BigfootACA/simple-init.git
```

| 项 | KCXT | OURS (`work/edk2`) |
|---|---|---|
| 仓库 HEAD | `d7fa8bd`（2021-12-16，单 commit 浅克隆） | `e1952621`（Merge PR #440 `nabu-202511`） |
| 远程 URL | `github.com/kcxt/edk2-sdm845.git` | `github.com/edk2-porting/edk2-sdm845.git`（GitHub 现已重定向到 edk2-msm 代码库） |
| edk2 子模块 | **`fea7901dba72eeac526f3ef12a4ad4c539622373`** | `e7aac7fc137e247edad22f7ee53b9a1fba227397` |
| edk2-platforms 子模块 | **`086a3a3ce6c42c859ee5943eb2c4b6edcefdc241`** | `982212662c71b6c734b7578526071d6b78da3bcc` |
| 其它子模块 | `sdm845Pkg/Binary`、`StdLib`、`SimpleInit`、`AcpiTables` | `Platform/EFI_Binaries`、`GPLDrivers/Library/SimpleInit`、`tools/Installer` |
| 代码布局 | `sdm845Pkg/`（`Devices/`、`Drivers/`、`Library/`、`FdtBlob/`） | `Silicon/Qualcomm/sdm845` + `Platform/{Qualcomm,Xiaomi}/sdm845` + `GPLDrivers` + `configs/` |
| 构建工具链 | `GCC5` + `aarch64-linux-gnu-gcc` + BaseTools(2021) + abootimg | `CLANG38` + `aarch64-linux-gnu-` binutils + BaseTools(2025，带 2 个本地补丁) + `mkbootimg.py` + BootShim |
| 设备数 | 21（README 列表，含 equuleus #21） | ~87（`configs/devices/*.conf` 实测 87 个，含 equuleus） |

**差多少 / 换仓库的代价**

- 两个 submodule commit 分属 **2021-12** 与 **2025-11** 两个时代，**相差约 4 年**；两边仓库都是**浅克隆（depth-1）**，本地无共同历史对象，**无法离线计算 `git rev-list --count`**（需要网络 `git fetch`，本轮禁止）。
- 「换仓库」不是「回退一个 commit」，而是**换一整代代码库**：需要重拉 4 个 submodule（含 `edk2`/`edk2-libc`/`simple-init`/`edk2-sdm845-binary`）、装 Ubuntu 20.04 的 gcc-9 交叉工具链与 abootimg、并把我们的 `UniXNUPkg/XnuLoaderPkg/DarwinBootPkg/bootloader/uefi-compat` 整套跨代重接。**代价 ≥ 一次全新平台移植，收益 = 0**（§1、§2 已证明其 equuleus 支持是假的）。

---

## 6. 交付物清单 / 复现命令

本轮无仓库改动（`work/8ud-baseline/kcxt-fork-analysis.md` 为唯一新增文件）。关键复现命令：

```bash
KCXT=<WORKSPACE>/tmp/pi-github-repos/runtime-m46R4x/63879cba3e42c00951ffd4cb9534a2c133f06136f0fe2da0758d110c182c9632
W=<WORKSPACE>/work
sha256sum $KCXT/device_specific/equuleus.dtb $KCXT/device_specific/dipper.dtb \
          $W/edk2/Platform/Xiaomi/sdm845/FdtBlob_compat/equuleus.dtb \
          $W/8ud-baseline/equuleus-real.dtb
python3 /tmp/fdt2.py  $KCXT/device_specific/equuleus.dtb $W/8ud-baseline/equuleus-real.dtb   # header/model/board-id
python3 /tmp/fdtnodes.py $KCXT/device_specific/equuleus.dtb $W/8ud-baseline/equuleus-real.dtb  # 节点/属性差异
diff -u $KCXT/sdm845Pkg/Devices/dipper.dsc $KCXT/sdm845Pkg/Devices/equuleus.dsc
diff -u $W/edk2/Platform/Xiaomi/sdm845/dipper.dsc $W/edk2/Platform/Xiaomi/sdm845/equuleus.dsc
grep -rn -i 'xnuloader\|darwin\|hackios' --include='*.dsc' --include='*.inc' --include='*.sh' $KCXT   # → 无命中
sed -n '25,35p' $W/edk2/Silicon/Qualcomm/QcomPkg/PrePi/ModuleEntryPoint.S                              # str x0, [x10] // oh my fdt
sed -n '86,120p' $W/edk2/Silicon/Qualcomm/QcomPkg/Library/MemoryInitPeiLib/MemoryInitPeiLib.c          # ASSERT(Fdt!=NULL) + fdt_get_memory
```

## 7. 未解 / 需下一步（unknowns）

1. **ABL 到底有没有把 append-DTB 交给 `x0`**——需要 ABL/LK 源码（`dev_tree_appended`/`boot_linux` 的 dtb 选择逻辑）或 UART/DEBUG 实测才能定死；这是排名 1 假设的最后一环。
2. **KCXT 与 edk2-porting 官方 2021 版的距离**——两边浅克隆、离线无法计算（需 fetch）；`d7fa8bd` 的 author 是 Gustave Monce、committer 是 BigfootACA，看起来像官方 commit 而非私有改动，但无法离线比对。
3. 厂商 18-DTB 串联 blob 已逐份解析（§1.6）：**存在 board-id = 0x4f 的 equuleus 条目**（MP v2.1，idx17，479564 B）；下一步（需授权）即抽出作 append-DTB，或整表 append。
4. OURS 的 `basetools-lds-arrays.patch` 是否改变了 FD 的段布局/入口（可离线比对 `BootShim` 期望的 FD 基址与 FD 内 `PrePi` PE 的 `ImageBase`/`EntryPoint`，本轮未做）。
5. 厂商 18 份 DTB 的**排列顺序**与 ABL 的选择规则（msm-id 主序？board-id 次序？取最后一个匹配？）——需 ABL 源码才能确认「整表 append」是否安全。