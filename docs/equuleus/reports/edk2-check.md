# G1 核查：edk2-sdm845 上游是否存在 equuleus / sdm845-generic port

- 核查时间：2026-12-01
- 来源：**浅克隆上游** `https://github.com/edk2-porting/edk2-sdm845` → `tmp/edk2-sdm845-check/repo`（`git clone --depth 1`，退出码 0）
- HEAD：**`e195262` "Merge pull request #440 from J0SH1X/nabu-202511"** —— 与 `dipper-xnu` 的 `upstream.lock.json` 锁定的 `edk2-sdm845 e1952621` **同一提交**
- 本地既有克隆中**没有** edk2-sdm845 源码（只有 `dipper-xnu/LICENSES/edk2-sdm845.txt`、`patches/edk2-sdm845.patch` 与 `/tmp/mi8-dualboot-lab` 的文档引用），故走了浅克隆

## 结论（一句话）

**有 equuleus port，但只是"半成品骨架"**：`Platform/Xiaomi/sdm845/equuleus.dsc` + `configs/devices/equuleus.conf` 存在（`PcdDeviceProduct="MI 8 UD"`、`PcdDeviceCodeName="equuleus"`），**无需从零新建 platform 目录**；但它的 FDT、ACPI、FDF 组件全部继承 **dipper**，其中 `FdtBlob_compat/equuleus.dtb` 与 `dipper.dtb` **md5 完全相同**（等于占位/误拷），且没有 `AcpiTables/equuleus`、没有 `equuleus.fdf.inc`。

## 1. 是否存在 equuleus port

| 证据 | 内容 |
|---|---|
| `Platform/Xiaomi/sdm845/equuleus.dsc` | 存在 |
| `configs/devices/equuleus.conf` | 存在：`SOC_PLATFORM="SDM845"` / `VENDOR_NAME="Xiaomi"` / `PLATFORM_NAME="equuleus"` / `BOOTIMG_OS_PATCH_LEVEL="2020-09"` / `BOOTIMG_OS_VERSION=9.0.0` / `BOOTIMG_HEADER_VERSION=1`（本例设备 boot header 也是 v1，一致） |
| `PcdDeviceCodeName` 位置 | `Platform/Xiaomi/sdm845/equuleus.dsc:28` → `gRenegadePkgTokenSpaceGuid.PcdDeviceCodeName\|"equuleus"`；同文件 `:27` `PcdDeviceProduct\|"MI 8 UD"`；`:3` `PLATFORM_NAME = equuleus` |
| 全仓库 `equuleus` 出现处 | 只有 3 处：`equuleus.dsc`(3 处字符串)、`configs/devices/equuleus.conf`(2 处)。**没有任何 equuleus 专属的 .fdf.inc / AcpiTables / sh.inc / 驱动目录** |

### equuleus.dsc 与 dipper.dsc 的**全部**差异（`diff` 实测，只有 4 行）

```
3c3     PLATFORM_NAME = dipper → equuleus
24d23   （dipper 独有的 "# Simple Init" 注释）
28,29c27,28  PcdDeviceProduct "MI 8" → "MI 8 UD"；PcdDeviceCodeName "dipper" → "equuleus"
```
其余（`FLASH_DEFINITION`、`DEVICE_DXE_FV_COMPONENTS`、所有 PCD/库/驱动）**与 dipper 逐行相同**。

## 2. 现有 platform 目录清单（顶层）

`Platform/`：Asus, AYN, Bbkedu, EFI_Binaries, Essential, Google, legacy, Lenovo, LG, Meizu, Nubia, Oneplus, OPPO, Qualcomm, Razer, RenegadePkg, Samsung, SHIFT, Smartisan, Xiaomi

- **没有名为 `sdm845-generic` 的目录**。所谓"generic"在 sdm845 上对应 **`Platform/Qualcomm/sdm845/`**（内含 `sdm845.dsc`、`sdm845.fdf`、`Apriori.fdf.inc`、`dxe.fdf.inc`、`AcpiTables/`、`FdtBlob/`），所有厂商的 sdm845 设备共用它（equuleus.dsc 的 `FLASH_DEFINITION` 就指向这里的 `sdm845.fdf`）
- `Platform/Xiaomi/sdm845/` 下 6 个设备 dsc：`beryllium / dipper / equuleus / perseus / polaris / skr-a0`
- 其它 sdm845 厂商 dsc（部分）：`Asus/sdm845/{draco,zs600kl}.dsc`、`LG/sdm845/{judyln,judyp,judypn}.dsc`、`Oneplus/sdm845/{enchilada,fajita}.dsc`、`Meizu/sdm845/{m1882,m1892}.dsc`、`Nubia/sdm845/{nx606j,nx616j,nx619j}.dsc`、`OPPO/sdm845/pafm00.dsc`、`AYN/sdm845/ayn-odin.dsc`

## 3. dipper 平台文件清单（作为 8UD 的模板基线）

`Platform/Xiaomi/sdm845/`：

| 文件 | 作用 | equuleus 是否复用 |
|---|---|---|
| `dipper.dsc` | platform 描述 + PCD 集合 | —（equuleus.dsc 是它的 4 行改动副本） |
| `dipper.fdf.inc` | **per-device FV 组件清单**：ButtonsDxe（`Platform/EFI_Binaries/Drivers/Devices/dipper/ButtonsDxe/*`）、ACPI 表（`AcpiTables/dipper/DSDT.aml`）、`FdtBlob/sdm845-xiaomi-polaris.dtb` | **是**：`equuleus.dsc:12` `DEVICE_DXE_FV_COMPONENTS = Platform/Xiaomi/sdm845/dipper.fdf.inc` |
| `FdtBlob/sdm845-xiaomi-beryllium.dtb`、`FdtBlob/sdm845-xiaomi-polaris.dtb` | FDF 里真正打包的 FDT（**注意：dipper 打包的是 polaris.dtb** ，见 `dipper.fdf.inc:22`） | 间接复用（同一个 fdf.inc） |
| `FdtBlob_compat/{beryllium,dipper,equuleus,perseus,polaris,skr-a0}.dtb` | 按机型命名的"兼容"DT 集合 | `equuleus.dtb` **md5 == dipper.dtb**（`2b1b016a935331c965be421ec9025f23`，尺寸同为 494,189 B）→ **占位文件，不是真 equuleus DT** |
| `AcpiTables/{beryllium,dipper,perseus,polaris}/DSDT.aml` | 每机型的 DSDT | **没有 `AcpiTables/equuleus`** → equuleus 用的仍是 **dipper 的 DSDT** |
| `perseus.fdf.inc`、`polaris.fdf.inc`、`beryllium.fdf.inc`、`skr-a0.fdf.inc` | 其它机型 | — |
| `*-ebbg.sh.inc`、`*-tianma.sh.inc` | 面板变体 hook | equuleus **没有** `.sh.inc` |

构建侧选择逻辑（`build.sh`）：`--device <DEV>` → 必须有 `configs/devices/${DEVICE}.conf`（**equuleus 有，所以 `./build.sh --device equuleus` 名义上可跑**）→ 再按 `PLATFORM_NAME` 加载 `Platform/${VENDOR}/${SOC}/${DEVICE}.sh.inc`（equuleus **缺这个可选的 hook**，缺失不致命）。

## 4. 对 8UD 移植的结论与风险

1. **好消息**：不需要新建 platform 目录；`equuleus` 已被上游接受，`build.sh --device equuleus` 是现成入口，能拿到 `boot-equuleus.img` 形态的 UEFI 镜像。
2. **坏消息（必须自己补）**：
   - `equuleus.dsc` 指向 `dipper.fdf.inc` → 打进去的是 **dipper 的 ButtonsDxe + dipper 的 DSDT + polaris 的 DT**。对 8UD 至少要新建 `equuleus.fdf.inc`，把 DSDT/FDT 换成 8UD 的（或改为纯 FDT、不装 ACPI 表）。
   - `FdtBlob_compat/equuleus.dtb` 与 dipper.dtb 二进制相同 → **不能**当 8UD 的 mainline DT 用；需从 Linux mainline/自建获取 8UD DT，或按 dipper-xnu 的 "FDT 而非 ACPI" 路线内嵌自己的 DT。
   - `AcpiTables/equuleus` 缺失 → 若走 ACPI 路线必须先产出 8UD DSDT（工作量大，dipper-xnu 的选择正是绕开它）。
   - ButtonsDxe 二进制目录 `Platform/EFI_Binaries/Drivers/Devices/` 在浅克隆里为**空**（二进制由 CI/子模块填充）→ 本地要另取，否则 FDF 里 `SECTION PE32 = …/dipper/ButtonsDxe/ButtonsDxe.efi` 找不到文件。
3. 与 `dipper-xnu` 的关系：`dipper-xnu/patches/edk2-sdm845.patch` 针对的正是 `Platform/Xiaomi/sdm845/dipper.dsc`、`dipper.fdf.inc`、`tools/BootShim/BootShim.S`；本上游已有 equuleus.dsc，**该 patch 不能整包套用**，需要把 patch 的意图（`PcdDeviceCodeName`、FDT 注入、XNUP payload 约定）移植到 `equuleus.dsc`/新建的 `equuleus.fdf.inc` 上。
4. 上游 HEAD 与 `dipper-xnu` 锁定版本一致（`e195262`）→ patch 的上下文行可直接对得上，降低改造成本。

## 5. 未查 / UNKNOWN

- `Platform/EFI_Binaries/**` 二进制实体：浅克隆为空目录，**未查**其实际内容（需要 CI 产物或 `--recurse-submodules`，本轮未追）。
- 上游是否有 8UD 的现成 release 镜像（`Actions` 产物）：**未查**（不建议为只读基线去爬 CI）。
- `configs/devices/*.conf` 全量清单：未逐条列举，仅确认 equuleus 存在。