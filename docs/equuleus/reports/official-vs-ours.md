# 官方 boot-equuleus.img vs 我们的 boot-equuleus-fmtfix.img —— 结构对比与结论

- 官方：`work/8ud-baseline/official/boot-equuleus.img`，tag **2301.1**，6,660,096 B，
  sha256 `335361f97a7a7076790db1c2d10e389486f59b2bb8f91229e2a34a20d1c02e8a`
- 官方备选：`boot-equuleus-v2.0rc2.img`（5,945,344 B）
- 我们：`work/runs/m1-dtb-format-fix/boot-equuleus-fmtfix.img`，15,478,784 B
- 参考（设备现用 ROM boot）：`work/8ud-baseline/boot-backup.img`，67,108,864 B（64 MiB 分区转储）
- 全部结论来自 `official/analyze_official.py`（`official/analysis.json`），命令与输出见本文件末尾
- **本轮没刷写、没动 adb/fastboot、没改任何已有镜像**

---

## 1. boot header 对比（`unpack_bootimg` + 脚本双读）

| 项 | 官方 2301.1 | 官方 v2.0rc2 | 我们 fmtfix | ROM boot-backup（参考） |
|---|---|---|---|---|
| 文件大小 | 6,660,096 | 5,945,344 | 15,478,784 | 67,108,864（分区） |
| magic | `ANDROID!` | `ANDROID!` | `ANDROID!` | `ANDROID!` |
| header_version | **1** | 1 | **1** | 1 |
| page_size | **2048** | **2048** | **4096** | **4096** |
| kernel_size | **6,655,798** | 5,940,902 | **13,667,812** | 22,761,453 |
| ramdisk_size | **1**（占位 1 字节） | 1 | **1,802,539**（真 ramdisk） | 1,802,539 |
| kernel_addr | **0x10000000** | 0x10000000 | **0x00008000** | 0x00008000 |
| ramdisk_addr | 0x10000000 | 0x10000000 | 0x01000000 | 0x01000000 |
| tags_addr | 0x10000000 | 0x10000000 | 0x00000100 | 0x00000100 |
| second_size | 0 | 0 | 0 | 0 |
| cmdline | **空** | 空 | **ROM 的整串 Android cmdline** | 同左 |
| os_version / patch | **9.0.0 / 2020-09** | 12.0.0 / 2022-05 | **17.0.0 / 2026-11** | 17.0.0 / 2026-11 |

要点：
- 官方 header 里的 2048 / 0x10000000 / 空 cmdline / 1 字节 ramdisk 是 **edk2-msm build.sh + mkbootimg 的默认形状**；我们的 4096 / 0x8000 / 长 cmdline / 真 ramdisk 是**照抄 ROM boot.img 的形状**（`work/runs/m1-dtb-format-fix/prepare_inputs.py` 里明确校验 `ps != 4096 -> fail`）。
- 设备上现用的 ROM boot.img 自己就是 4096/0x8000（`work/8ud-baseline/boot-backup.img` 读出来的），说明 abl 对这套值本身并不排斥；但**只有官方那套形状是被上游发布件验证过的 UEFI 形状**。
- 官方 os_version 9.0.0/2020-09 与 `configs/devices/equuleus.conf`（`BOOTIMG_OS_VERSION=9.0.0`、`BOOTIMG_OS_PATCH_LEVEL=2020-09`）完全一致 → 可以确认这确实是 equuleus 官方构建产物。

---

## 2. kernel 段解剖（官方 vs 我们）

两者**同构**：`kernel 段 = gzip 流 + 追加的 DTB（不压缩）`，gzip 流里是 `ARM64 Linux Image header(64B) + BootShim + UEFI FV`。

| 项 | 官方 2301.1 | 我们 fmtfix |
|---|---|---|
| kernel 段总长 | 6,655,798 | 13,667,812 |
| gzip magic | `1f 8b 08`（是 gzip） | `1f 8b 08` |
| gzip 流长度 | 6,161,609 | 6,068,920 |
| gunzip 后大小 | **33,554,560 B（32.00 MiB + 128）** | **7,340,296 B（7.00 MiB + 264）** |
| payload 组成 | 128 B shim + 32 MiB FV + 0 B 尾 | 192 B shim + 7 MiB FV + **72 B XNUP 尾** |
| payload sha256 | `17efebcd55eca000…` | — |
| 前 200 字节是什么 | Linux `ARMd` Image 头（`0x38` 处 `ARM d`）+ `0x40` 处 ASCII **`EDK2-MSM`** + ARM64 指令（`…1f 20 03 d5` = NOP、`a0 00 1f d6` = BR）→ **BootShim，不是内核** | 同构：`ARMd` + `EDK2-MSM` + ARM64 指令 |
| `_FVH`（UEFI FV 签名） | **1 个** | **1 个** |
| FV 长度 / 块 | `0x02000000` = **32 MiB**（8192 × 4096） | `0x00700000` = **7 MiB**（1792 × 4096） |
| FV 基址（shim 里的参数） | FV 紧贴 shim（无显式参数） | shim 里显式带 `0xCE000000` / `0x00700000` |
| `XNUP`（XNU payload 标记） | **0 次**（纯 UEFI 镜像，无 XNU 机制） | **1 次**（payload 尾部 72 B：`XNUP` + 长度 + `usb`…） |

FV/FFS 层（外层 compact FV）：

| 项 | 官方 2301.1 | 我们 fmtfix |
|---|---|---|
| FFS 起点 | FV+0xFE8（4 KiB 块对齐前的 GenFds 填充） | FV+0xFE8（相同） |
| PrePi/Sec 文件 | `8AF09F13-…`，**65,240 B** | `8AF09F13-…`，**45,528 B** |
| FVMAIN_COMPACT 文件 | `9E21FD93-…`，6,100,962 B @FV+0x10EC0 | 6,040,767 B @FV+0xC1C0 |
| 已用空间 / 空闲起点 | 6,170,280 / 0x5E26A8 | 6,090,368 / 0x5CEE80 |
| 内层 FVMAIN（LZMA，GUID `EE4E5898-…`） | **31,349,568 B（29.90 MiB），83 个 FFS 文件** | **30,590,720 B（29.17 MiB），85 个 FFS 文件** |

内层 FFS 文件集合 diff（GUID 级，官方 83 vs 我们 85）：
- **83 个完全相同**（GUID 集合一致）
- **仅我们有 2 个**：`D82F808B-…` = **XnuLoader**（72,756 B）、`DB99A07E-…` = **XnuLoaderDxe**（20,598 B）—— 这是我们 XNU 路线的自有件
- **官方没有而我们缺的：0 个**

USB 相关 DXE 驱动（两侧都存在，GUID 相同）：

| 文件 | 官方 | 我们 |
|---|---|---|
| XhciDxe `B7F50E91-…` | 90,160 | **90,160（完全一致）** |
| UsbBusDxe `240612B7-…` | 61,492 | 41,012 |
| UsbConfigDxe `CD823A4D-…` | 90,246 | 90,246 |
| UsbInitDxe / UsbPwrCtrlDxe / UsbDeviceDxe / UsbMsdDxe / UsbfnDwc3Dxe / UsbKbDxe / XhciPciEmulation | 全部存在，多数与官方**逐字节大小相同** | 同左 |
| UsbMouseDxe / UsbMassStorageDxe | 36,920 / 45,124 | 24,632 / 32,836 |
| gLinuxSimpleMassStorageGuid | 8,565,342 | 8,565,342 |

差异规律：很多文件差 **正好 4096 的整数倍**（-24576 = -6×4096、-65536 = -16×4096），XhciDxe 等则完全相同 → 更像**两个 edk2 版本/构建配置的 PE/COFF padding & 版本差异**，不是"驱动缺失"。

### 2.1 上游打包管线的源码证据（`work/edk2` 与官方发布件互相印证）

`work/edk2/Silicon/platform.sh.inc` 就是上游的打包入口，逐行对得上上面的实测值：

```
1  platform_build_kernel(){
2      cat BootShim.bin  ${FV}/${SOC}_UEFI.fd  ${XNU_PAYLOAD:+XNU_PAYLOAD}  > ...fd-bootshim
9      gzip -c < ...fd-bootshim > ...uefi-${DEVICE}.img.gz
13     cat ...uefi-${DEVICE}.img.gz  Platform/.../FdtBlob_compat/${PLATFORM_NAME}.dtb > ...-kernel
20 platform_build_bootimg(){
21     python3 tools/mkbootimg.py --kernel ...-kernel --ramdisk ramdisk \
22         --kernel_offset 0x00000000 --ramdisk_offset 0x00000000 --tags_offset 0x00000000 \
23         --os_version ${BOOTIMG_OS_VERSION} --os_patch_level ${BOOTIMG_OS_PATCH_LEVEL} \
24         --header_version ${BOOTIMG_HEADER_VERSION} -o boot-${DEVICE}.img
```

- **DTB 只追加 1 份**（第 13 行 `cat` 的是 `FdtBlob_compat/equuleus.dtb` 单文件）→ 与官方实测 1 份一致；我们的 18 份是 M1 里手工用 ROM 的 `Image.gz-dtb` 尾巴替换掉这一步的结果（`work/runs/m1-dtb-format-fix/prepare_inputs.py` 第 3 步）。
- `mkbootimg.py` 的默认值 `--base 0x10000000` + 三个 offset `0x00000000` + 默认 `--pagesize 2048` → 官方 header 里 kernel/ramdisk/tags 全为 `0x10000000`、page 2048 的来源，**完全对上**。
- `--ramdisk ramdisk` 指向树根那个 **1 字节的 `ramdisk` 占位文件**（`work/edk2/ramdisk`，实测 `-rw-r--r-- 1`）→ 官方 `ramdisk_size = 1` 的来源。
- `work/edk2/tools/BootShim/BootShim.bin` 实测 **192 B**，官方 128 B → **我们的 BootShim 是被改造过的版本**（多了 FV base/size 参数与 XNU 支持）；`${XNU_PAYLOAD:+...}` 这个变量上游没有，是我们 fork 加的，它被 `cat` 在 FD 之后、gzip 之内 → 就是 payload 末尾那 72 B `XNUP` 块。
- 因此"官方 vs 我们"的差异全部可以定位到**打包参数（1 份 DTB / page 2048 / 0x10000000 / 空 cmdline / 1 字节 ramdisk）**和 **我们自己的 shim+XNU 改造**，而不是 UEFI 驱动内容。

---

## 3. kernel 段尾部 DTB 对比（关键差异）

| 项 | 官方 2301.1 | 官方 v2.0rc2 | 我们 fmtfix |
|---|---|---|---|
| DTB 份数 | **1** | **1** | **18** |
| 尾部长 | 494,189 B | 494,189 B | **7,598,892 B** |
| 内容 | model=`Xiaomi … Dipper new P1 v2.1 cn`，compatible=`qcom,sdm845-mtp,qcom,sdm845,qcom,mtp`，board-id=`[51,0]`，msm-id=`[321,131073]` | **与 2301.1 逐字节相同**（sha256 `54dac87914edea4d…`） | 18 份，见下表 |

**官方 equuleus 镜像里装的 DTB 其实是 dipper 的**：sha256 `54dac87914edea4d29377da9e3295425028f5b9bbdbfe24f58f8bf18f70fc47f`
= 与 `work/8ud-baseline/equuleus.dtb.bak-dipper-copy`（494,189 B）**逐字节相同** → 印证 G1 结论：上游 `FdtBlob_compat/equuleus.dtb` 就是 dipper.dtb 的占位拷贝。
（注意：我们仓库里 `work/edk2/Platform/Xiaomi/sdm845/FdtBlob_compat/equuleus.dtb` 现在已是 480,677 B 的真 8UD DT，是被我们替换过的。）

我们尾巴里的 18 份（前 12 份是 ROM 内核里的 sdm845 公版 DT，后 6 份是 8UD）：

| # | model | board-id | size |
|---|---|---|---|
| 1 | Qualcomm … SDM845 **SIM** | [16,0] | 337,905 |
| 2 | Qualcomm … SDM845 RUMI | [15,0] | 339,156 |
| 3 | Qualcomm … v1 MTP | [8,0] | 411,919 |
| 4 | Qualcomm … v1 CDP | [1,0] | 408,628 |
| 5 | Qualcomm … V2 RUMI | [15,0] | 343,013 |
| 6 | Qualcomm … V2 MTP | [8,0] | 422,106 |
| 7 | Qualcomm … V2 CDP | [1,0] | 412,505 |
| 8 | Qualcomm … QRD | [11,0] | 407,213 |
| 9 | Qualcomm … V2 QRD | [11,0] | 411,094 |
| 10 | Qualcomm … 4K MTP | [8,1] | 412,271 |
| 11 | Qualcomm … 4K CDP | [1,1] | 408,960 |
| 12 | Qualcomm … 4K QRD | [11,1] | 407,605 |
| 13 | Xiaomi **Equuleus P0 v2** | [70,0] | 479,275 |
| 14 | Xiaomi **Equuleus P0 v2.1** | [70,0] | 479,564 |
| 15 | Xiaomi **Equuleus P1 v2** | [71,0] | 479,275 |
| 16 | Xiaomi **Equuleus P1 v2.1** | [71,0] | 479,564 |
| 17 | Xiaomi **Equuleus MP v2** | [79,0] | 479,275 |
| 18 | Xiaomi **Equuleus MP v2.1** | [79,0] | 479,564 |

---

## 4. 差异结论（一句话版）

> **官方镜像就是 `gzip(Linux Image 头 + 128 B BootShim + 32 MiB UEFI FV) + 1 份 494,189 B 的 DTB`，page_size 2048、kernel/ramdisk/tags 全部 0x10000000、cmdline 为空、ramdisk 只有 1 字节占位、没有 XNUP、没有 XnuLoader。**
> **我们的镜像是 `gzip(Linux Image 头 + 192 B 带参数的 BootShim + 7 MiB UEFI FV + 72 B XNUP 尾) + 18 份 DTB`，page_size 4096、kernel 载入地址 0x8000、带 ROM 的整串 cmdline、1.8 MB 真 ramdisk。**

因此：
1. **"我们的 UEFI 少了 USB 驱动"这个假设可以排除** —— 内层 FV 里 83 个文件逐个 GUID 比对完全一致，`XhciDxe` 连大小都一样（90,160），`UsbBusDxe/UsbConfigDxe/UsbKbDxe/UsbPwrCtrlDxe/UsbDeviceDxe/UsbMsdDxe/UsbfnDwc3Dxe` 全在。我们的 FV 只多了 `XnuLoader` + `XnuLoaderDxe` 两个自有件。
2. **"官方只有 1 份 DTB，我们有 18 份"是最显眼、且语义最可疑的差异**：18 份尾巴的第一份是 **SDM845 SIM**（`board-id [16,0]`，机型完全不匹配），equuleus 的 6 份排在第 13–18。BootShim/XNU 一侧若按"第一份 / 不匹配就取第一份"的朴素逻辑取 DT，UEFI 拿到的就是 SIM 的 DT → USB/DW3 PHY、regulator、时钟配置全部对不上 → **USB 全灭而屏幕可能还有输出**，与现象吻合。
3. 其余差异属于"包装层"：page_size、载入地址、cmdline、ramdisk、FV 大小（32 MiB vs 7 MiB，只是 FD 块数 `0x2000` vs `0x700`）、shim 变体（我们多了 base/size 参数 + XNUP 尾）。ROM 自己的 boot.img 用 4096/0x8000 也能开机，所以这些更像**次要嫌疑**，但在 A/B 里必须一次性排除。

---

## 5. 最少改动建议（按性价比排序，都不需要重编 UEFI）

**改动 1（首选，一条 mkbootimg 命令，不重编）——把"形状"改成官方的，DTB 只留 1 份：**
```
python3 work/edk2/tools/mkbootimg.py \
  --kernel    /tmp/ours_gz.bin               # = 现在 fmtfix 里的 6,068,920 B gzip 流（payload 不变）
  --ramdisk   /tmp/onebyte.bin               # 1 字节占位（printf x > …），与官方一致
  --pagesize 2048 \
  --kernel_offset 0x00000000 --ramdisk_offset 0x00000000 --tags_offset 0x00000000 \
  --os_version 17.0.0 --os_patch_level 2026-11 \
  --header_version 1 --cmdline "" \
  -o work/runs/<new>/boot-equuleus-official-shape.img
```
其中 `--kernel` 的内容 = **我们的 gzip 流 + 只追加 1 份 equuleus DTB**（建议先取尾巴里 **#16 `Equuleus P1 v2.1`**，`board-id [71,0]`，479,564 B；ROM 的 18 份里 P0/P1/MP 三代都在，实际机型要按设备真实 `board-id` 定（可从 ROM 侧 `ro.boot.hardware`/`board-id` 或恢复模式的 device-tree 读），P0=`[70,0]`、P1=`[71,0]`、MP=`[79,0]`）。
→ 若这一步能让 USB 活过来，**元凶就是 18 份 DTB 尾巴**（改动最小、代价最低）。

**改动 2（次选，用来隔离 BootShim 变体）——官方便当盒复用：**
把官方 2301.1 的 `extracted/boot-equuleus.kernel.gz`（6,161,609 B，已是完整可用 payload）配官方的 494,189 B DTB + 官方 header 形状直接打包 → 与改动 1 只差 "shim/FV 是谁的"。两者一起跑就能把"我们的 UEFI 构建（shim+XNUP+FV）"与"DTB 份数/包装"彻底分开。

**改动 3（可选，非必需）** FV 块数 `NumBlocks 0x700` vs 官方 `0x2000`：`work/edk2/Platform/Qualcomm/sdm845/sdm845.fdf:34`。只影响镜像体积与空闲 FF 区，与 USB 无关，**除非 A/B 显示改动 1/2 都无效** 再动它。

**不建议**：为了对齐官方而把 `equuleus.dtb` 换回 dipper 的 494,189 B 占位文件 —— 官方能带 dipper DT 跑通，只说明 UEFI 阶段不依赖 equuleus 专属 DT，不构成回退理由。

---

## 6. A/B 判定表（等设备恢复后再执行，本轮不刷）

| 刷入 | 观察到 USB 枚举（host `lsusb` 出现新设备 / 屏上 UEFI 菜单） | 结论 |
|---|---|---|
| 官方 `boot-equuleus.img` | **是** | **我们的镜像构造有问题**（包装形状 / 18 份 DTB / 我们的 shim+FV），UEFI 构建链本身可用 |
| 官方 `boot-equuleus.img` | 否（host 侧连 USB 设备变化都没有） | 与构建无关：查 abl 的 boot 分区语义、AVB/verity、`fastboot flash boot` 是否真的落到 `boot`、以及是否必须走 `fastboot boot` |
| 官方 | 有屏无 USB | 官方带的是 dipper DTB（+ dipper DSDT），说明"屏"与"USB"解耦：USB 侧仍要按改动 1/2 继续二分 |

**判定必须用 host 侧 `lsusb` 或 `dmesg` 看 USB 枚举**，不能只看屏幕 —— 官方镜像的 DT/DSDT 是 dipper 的，面板与 ACPI 都可能不对，屏黑/花不代表 UEFI 没跑起来。

---

## 7. 复现命令与退出码

```
$ curl -sL -m 60 'https://api.github.com/repos/edk2-porting/edk2-sdm845/releases?per_page=100' -o /tmp/releases.json
  -> http=200 size=732690（跟随 301 到 api.github.com/repositories/266800505）
$ curl -sL -m 300 -o work/8ud-baseline/official/boot-equuleus.img \
    'https://github.com/edk2-porting/edk2-msm/releases/download/2301.1/boot-equuleus.img'
  -> http=200 size=6660096 time=8.43s exit=0
$ unpack_bootimg --boot_img work/8ud-baseline/official/boot-equuleus.img --out /tmp/off-2301.1
  -> exit=0; page size 2048; kernel_size 6655798; ramdisk size 1; header version 1
$ unpack_bootimg --boot_img work/runs/m1-dtb-format-fix/boot-equuleus-fmtfix.img --out /tmp/ours
  -> exit=0; page size 4096; kernel_size 13667812; ramdisk size 1802539; header version 1
$ python3 work/8ud-baseline/official/analyze_official.py <三个镜像> > official/analysis.json
  -> exit=0（结果见 analysis.json）
$ sha256sum boot-equuleus.img …   -> 见 SHA256SUMS
```

## 8. 残余风险

- 官方镜像的 DTB 是 **dipper** 的（`board-id [51,0]`），DSDT 也来自 dipper 的 `dipper.fdf.inc`；它在 8UD 上即使"能跑"，也可能面板/电源/触控不对。**不能用"官方能开机"来证明官方为 8UD 完整适配**。
- 官方 2301.1 发布于 2023-01，与本仓库 `upstream.lock.json` 锁定的 `edk2-sdm845 e1952621f419f8db60ed28271264e1b5184c571d` 并非同一版本（树内 `name=edk2`，committed 于 2025 年前后）；driver 版本有明显差异（很多 `.efi` 大小差 4096 的整数倍），**故只能做结构性对比，不能逐字节比对**（已做）。
- `analyze_official.py` 对 EDK2 LZMA 段的处理依赖一个经验事实：解出结果前 8 字节是编码器前缀，`out[8:]` 才是真正的内层 FV。该假设**已用本机构建产物交叉验证**（`out[8:]` 与 `work/edk2/workspace/Build/equuleus/RELEASE_CLANG38/FV/FVMAIN.Fv` 逐字节相同、sha256 一致），但换别的编译器/EDK2 版本时需重新核对。
- 未验证项目：官方镜像是否真的能在这台机器上被 abl 接受（需设备恢复后刷写）；本报告不含任何刷写证据。