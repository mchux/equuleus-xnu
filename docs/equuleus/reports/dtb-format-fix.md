# M1 任务：复刻 boot 镜像的 18 份串联 DTB 格式（生成候选镜像，未刷写）

- 执行时间：2026-12-01 18:45–19:05（主机时钟）
- 范围：**只读分析 + 生成候选镜像文件**。未 adb、未 fastboot、未刷写、未构建 ROM/UEFI、未下载、未安装。
- 输入（全部只读，未修改）：`work/8ud-baseline/boot-backup.img`（sha `0de4cd55…1225559`）、`work/runs/h1-real-dtb/boot-equuleus.img`（sha `abadc77e…`）、`rom/evolution-17/`（源码树，只读）。
- 产物：`work/runs/m1-dtb-format-fix/`（候选镜像 + 可复现脚本 + DTB 清单 + 校验脚本）。

## 0. 结论摘要

| 问题 | 结论（证据见下文） |
|---|---|
| 厂商镜像 header | `header_version=1`、`page_size=4096`、`kernel_size=22,761,453`、`ramdisk_size=1,802,539`、`kernel_addr=0x8000`、`ramdisk_addr=0x01000000`、`tags_addr=0x100`、`os_version=0x220001ab`(17.0.0/2026-11)、`header_size=1648`。**header v1 没有 `dtb_size`/`dtb_addr` 字段**（那是 v2 的），DTB 全部在 kernel 段尾部 |
| DTB 份数 | **18**，紧接在 gzip 流末尾（kernel 段内偏移 15,162,561），总 7,598,892 B，末份收尾正好到 `kernel_size` |
| equuleus DTB | **#17 `/ equuleus-mp-v2.1.dtb`，479,564 B，sha256 `8bfe230a4e5473196a9af917a5f6c011d3933270eb0564e05e056c1786974467`，model=`Xiaomi Technologies, Inc. Equuleus MP v2.1`，board-id `0x4f 0x0`，msm-id `0x141 0x20001`** |
| abl 选择机制 | 按 **(qcom,msm-id 的 SoC 版本, qcom,board-id)** 匹配；**不是**按 `dtb_idx` cmdline 参数、**不是**取第一份。（证据：真机拿到的是 #17 MP v2.1，而 #16 MP v2 的 board-id 完全相同、仅 msm-id 版本 0x20000 不同 → abl 必然同时用 msm-id 判别，且没有取 #0） |
| 「必须 18 份」 | **未被证据支持**：唯一匹配对 (0x4f, 0x20001) 在单份 DTB 里也能表达。但复刻 18 份成本为零且能消除一切变量，故候选镜像采用 18 份 |
| dipper 方案 | `compose_dipper_boot.py`：**page_size 必须 4096**、header **v0**，且它**原样保留原厂 append-DTB 字节（`dec.unused_data` 整段）**，并没有缩成 1 份 → 和本任务结论一致：不要动 DTB 尾部 |
| 新候选镜像 | `work/runs/m1-dtb-format-fix/boot-equuleus-fmtfix.img`，**15,478,784 B**，sha256 **`06c21423dea3ed99bef420d4a4b8163d0a321b5cf4d99076265e36fe63874d31`**；header 除 `kernel_size`/`id` 外与厂商**逐字节相同**；18 份 DTB 逐份 sha256 与构建产物**零差异** |
| A vs B | **先 A**（候选镜像已就绪、零代码风险、一次刷写即知）；**B 作为兜底**，且 B 的第一步应是「把 x0 打出来」而不是直接改引导逻辑。理由与源码行见 §8 |

## 1. 素材来源更正（重要）

`work/8ud-baseline/boot-backup.img` **不是厂商 MIUI 镜像，而是用户自编译 Evolution X 17 的 boot 分区回读**。实测证据（三点独立吻合）：

1. **kernel 段与 ROM 构建产物逐字节相同**：
   `cmp work/8ud-baseline/boot-backup.img 的 kernel 段(ks=22,761,453) rom/evolution-17/out/target/product/equuleus/obj/KERNEL_OBJ/arch/arm64/boot/Image.gz-dtb` → `IDENTICAL`；
   两者 sha256 均 = `3965dfdd1e93f8349e77095414cbf49fb481453411a639494e57b87141d69869`。
2. **header 与 `out/…/boot.img` 完全相同**：header 前 1648 B 的 sha256 两者都是 `caccafa62469a45b…`，`ramdisk` sha 都是 `32d0685744de8c66…`。区别只是 `boot-backup.img` 被补齐到 67,108,864 B（=`BOARD_RECOVERYIMAGE_PARTITION_SIZE`，`device/xiaomi/equuleus/BoardConfig.mk:24`）。
3. `out/…/boot.img` 尾部有 AVB footer（`AVBf` @ 67,092,416），`boot-backup.img` 尾部同样有（`AVBf` @ 67,108,800）→ 是同一镜像的「分区对齐版」。

因此那 18 份 DTB **不是厂商私有格式**，而是 Android/Qualcomm 标准的 `Image.gz-dtb` append-DTB 机制产物 → 可以直接从构建系统取全部参数与列表（下面即如此做），不需要逆向猜。

## 2. S-1 打包参数（源码，非逆向）

`rom/evolution-17/device/xiaomi/sdm845-common/BoardConfigCommon.mk`：

| 行 | 变量 | 值 |
|---|---|---|
| 29 | `BOARD_BOOT_HEADER_VERSION` | **1** |
| 30 | `BOARD_KERNEL_BASE` | **0x00000000** |
| 31–33 | `BOARD_KERNEL_CMDLINE` (+ `+=` 两行) | 443 B 长串（见 §6 打包命令） |
| 34 | `BOARD_KERNEL_IMAGE_NAME` | **Image.gz-dtb** |
| 35 | `BOARD_KERNEL_PAGESIZE` | **4096** ← 【关键】我们旧镜像用了 2048 |
| 36 | `BOARD_MKBOOTIMG_ARGS += --header_version $(BOARD_BOOT_HEADER_VERSION)` | 1 |
| 83 | `BOARD_FLASH_BLOCK_SIZE := 262144 # (BOARD_KERNEL_PAGESIZE * 64)` | 旁证 page 4096 |

`device/xiaomi/equuleus/BoardConfig.mk`：第 24 行 `BOARD_RECOVERYIMAGE_PARTITION_SIZE := 67108864`（= boot 分区尺寸，也解释 `boot-backup.img` 的 67,108,864 B）；**未覆盖**任何 kernel/page 参数（`include …/BoardConfigCommon.mk` 在第 9 行）。

`rom/evolution-17/out/target/product/equuleus/obj/KERNEL_OBJ/.config`：

```
583: CONFIG_BUILD_ARM64_APPENDED_DTB_IMAGE=y
586: CONFIG_BUILD_ARM64_APPENDED_KERNEL_IMAGE_NAME="Image.gz-dtb"
587: CONFIG_BUILD_ARM64_APPENDED_DTB_IMAGE_NAMES=""          ← 空 → 用 find 顺序
588: CONFIG_BUILD_ARM64_KERNEL_COMPRESSION_GZIP=y
590: # CONFIG_BUILD_ARM64_DT_OVERLAY is not set              ← 不用 dtbo，走 append-DTB
```

**没有** `BOARD_DTB_OFFSET` / `BOARD_DTB_SIZE` / `BOARD_INCLUDE_DTB_IN_BOOTIMG` / `BOARD_KERNEL_OFFSET` / `BOARD_RAMDISK_OFFSET` / `BOARD_KERNEL_TAGS_OFFSET`（全树 grep 0 命中）→ 全部走 `mkbootimg` 默认偏移（`system/tools/mkbootimg/mkbootimg.py:517-537`：`base=0x10000000`、`kernel_offset=0x8000`、`ramdisk_offset=0x01000000`、`tags_offset=0x100`、`pagesize=2048`）。

代入 `--base 0` 后（本构建传了 `--base 0x00000000`）得到 header 里的 `kernel_addr=0x8000 / ramdisk_addr=0x01000000 / tags_addr=0x100` —— 与实测 header 完全一致，**参数链闭合**。

> 未找到构建当时的 `mkbootimg` 命令行（`out/target/product/equuleus/obj/PACKAGING/boot.img_intermediates/` 已被清理，`out/` 内无 `.mk` 记录）。但 header 字段 + BoardConfig + mkbootimg 默认值三者交叉一致，已足够确定参数（且新镜像正是按这些值打包并通过逐字段比对，见 §6）。

## 3. S-2 18 份 DTB 明细（交叉验证：构建产物 = 镜像内）

**列表与顺序来源**：`arch/arm64/boot/Makefile:25-29` + `:67-68`

```make
DTB_NAMES := $(subst $\",,$(CONFIG_BUILD_ARM64_APPENDED_DTB_IMAGE_NAMES))
ifneq ($(DTB_NAMES),)
  DTB_OBJS := $(addprefix $(obj)/dts/,$(DTB_LIST))
else
  DTB_OBJS := $(shell find $(obj)/dts/ -name \*.dtb)     ← 本构建走这里
endif
$(obj)/Image.gz-dtb: $(obj)/Image.gz $(DTB_OBJS) FORCE
	$(call if_changed,cat)                                 ← 纯 cat 拼接
```

`CONFIG_…_NAMES=""` → 顺序 = `find out/…/obj/KERNEL_OBJ/arch/arm64/boot/dts/` 的目录顺序；实测评出的顺序与 `dts/qcom/Makefile` 里 `dtb-$(CONFIG_ARCH_SDM845)`/`dtb-$(CONFIG_MACH_XIAOMI_E10)` 的相对次序一致（未生成的条目被跳过）。**构建期没有任何「选哪一份」的逻辑**，选择完全在 abl。

`ls -l out/…/arch/arm64/boot/dts/qcom/*.dtb` → 18 个文件；`Image.gz-dtb` 尾部切出 18 段，**逐段 sha256 与这 18 个文件全部相同**（`prepare_inputs.py` / `verify_fmtfix.py` 实测，mismatch 列表为空）。完整表格见 `work/runs/m1-dtb-format-fix/dtb-list.tsv`，摘录：

| idx | 段内偏移 | 大小 | build .dtb | model | qcom,board-id | qcom,msm-id |
|---|---|---|---|---|---|---|
| 0 | 15,162,561 | 337,905 | sdm845-sim.dtb | SDM845 SIM | 0x10 0x0 | 0x141 0x10000 |
| 1 | 15,500,466 | 339,156 | sdm845-rumi.dtb | SDM845 RUMI | 0xf 0x0 | 0x141 0x10000 |
| 2 | 15,839,622 | 411,919 | sdm845-mtp.dtb | MSM sdm845 v1 MTP | 0x8 0x0 | 0x141 0x10000 |
| 3 | 16,251,541 | 408,628 | sdm845-cdp.dtb | MSM sdm845 v1 CDP | 0x1 0x0 | 0x141 0x10000 |
| 4 | 16,660,169 | 343,013 | sdm845-v2-rumi.dtb | SDM845 V2 RUMI | 0xf 0x0 | 0x141 0x20000 |
| 5 | 17,003,182 | 422,106 | sdm845-v2-mtp.dtb | MSM sdm845 V2 MTP | 0x8 0x0 | 0x141 0x20000 |
| 6 | 17,425,288 | 412,505 | sdm845-v2-cdp.dtb | MSM sdm845 V2 CDP | 0x1 0x0 | 0x141 0x20000 |
| 7 | 17,837,793 | 407,213 | sdm845-qrd.dtb | SDM845 QRD | 0xb 0x0 | 0x141 0x10000 |
| 8 | 18,245,006 | 411,094 | sdm845-v2-qrd.dtb | SDM845 V2 QRD | 0xb 0x0 | 0x141 0x20000 |
| 9 | 18,656,100 | 412,271 | sdm845-4k-panel-mtp.dtb | sdm845 4K MTP | 0x8 0x1 | 0x141 0x10000 |
| 10 | 19,068,371 | 408,960 | sdm845-4k-panel-cdp.dtb | sdm845 4K CDP | 0x1 0x1 | 0x141 0x10000 |
| 11 | 19,477,331 | 407,605 | sdm845-4k-panel-qrd.dtb | sdm845 4K QRD | 0xb 0x1 | 0x141 0x10000 |
| 12 | 19,884,936 | 479,275 | equuleus-p0-v2.dtb | Equuleus P0 v2 | 0x46 0x0 | 0x141 0x20000 |
| 13 | 20,364,211 | 479,564 | equuleus-p0-v2.1.dtb | Equuleus P0 v2.1 | 0x46 0x0 | 0x141 0x20001 |
| 14 | 20,843,775 | 479,275 | equuleus-p1-v2.dtb | Equuleus P1 v2 | 0x47 0x0 | 0x141 0x20000 |
| 15 | 21,323,050 | 479,564 | equuleus-p1-v2.1.dtb | Equuleus P1 v2.1 | 0x47 0x0 | 0x141 0x20001 |
| 16 | 21,802,614 | 479,275 | equuleus-mp-v2.dtb | Equuleus MP v2 | 0x4f 0x0 | 0x141 0x20000 |
| **17** | **22,281,889** | **479,564** | **equuleus-mp-v2.1.dtb** | **Equuleus MP v2.1** | **0x4f 0x0** | **0x141 0x20001** |

（偏移列 = 相对 kernel 段起点；#17 收尾 22,281,889+479,564 = 22,761,453 = `kernel_size` ✅ 无尾随 padding）

board-id 来源可回溯到 dts：`dts/qcom/equuleus-mp-v2.1.dts:25 qcom,board-id = <79 0>`（79=0x4f）、`equuleus-p0-v2.1.dts:25 <70 0>`(0x46)、`equuleus-p1-v2.1.dts:25 <71 0>`(0x47)。

> 上一轮的 `work/8ud-baseline/equuleus-real.dtb`（480,677 B / `51f75a86…`）**不在**这 18 份里：它是真机 `/proc/device-tree` 用 `dtc -I fs` 回编译的运行期树（含 `/chosen/bootargs` = 443 B cmdline，正是多出的 ~1.1 KB），语义等价但字节不同。

## 4. abl 如何选哪一份（证据链，不猜）

1. **接口契约（源码文档）**：`rom/evolution-17/kernel/xiaomi/sdm845/Documentation/devicetree/bindings/arm/msm/board-id.txt`
   > "It is expected that the **bootloader** will use this information at boot-up to **decide which device tree to use when given multiple device trees**… It is the bootloader's responsibility to pass the correct device tree to the kernel."
   同文件给出 `qcom,board-id` 的 modern 格式：`<board_id, reserved>`，board_id = 「subtype<<24 | major<<16 | minor<<8 | type」。
2. **镜像内无表、无索引**：gzip 流末尾紧接就是 FDT magic（偏移 15,162,561 = `d0 0d fe ed`），没有 `QCDT`/`dt_table` 头 → abl 只能「按 FDT magic 步进 + 按属性匹配」。
3. **不是「取第一份」**：#0 是 `SDM845 SIM`；真机实际内核拿到的是 #17 `Equuleus MP v2.1`（`equuleus-real.dtb` = 真机运行期树，model 与之一致）。
4. **不只按 board-id**：#16 与 #17 的 `qcom,board-id` 完全相同（`0x4f 0x0`），差别只在 `qcom,msm-id` 第二 cell（SoC 版本 `0x20000` vs `0x20001`）。真机拿到 v2.1 → abl 的匹配键包含 **msm-id 的 SoC 版本**。
5. **不是 cmdline `dtb_idx` 输入**：真机 `/proc/cmdline` 里 `androidboot.dtb_idx=-1347440721` = `0xAFAFAFAF`（典型的未初始化填充值，`work/8ud-baseline/raw/20261201T135440_proc_cmdline.txt`）。说明这个字段是 abl→kernel 的**输出**且在本平台没被正确填充；没有任何证据表明 abl 会读取 cmdline 里的 `dtb_idx` 来选 DTB。
6. **推论（对 18 份里 equuleus 的定位）**：18 份里 (board-id, msm-id)=(0x4f, 0x20001) **唯一命中 #17**；(0x4f,0x20000)→#16；(0x46,0x20001)→#13；(0x47,0x20001)→#15。因此任何合规的 abl 都会选到 #17。

**未能定死的部分**（诚实标注）：本机没有 equuleus 的 `abl`/`xbl` 二进制，也没有 LK/abl 源码（`rom/evolution-17` 无 `bootable/bootloader/lk`；`rom/…/pista/abl.img` 是加密/ELF 形态，`strings` 无有效符号），所以「匹配失败时的回退顺序（是否退回 #0 / 是否填 0）」无法从静态证据确定。这不影响本任务：候选镜像的 DTB 输入集合与已知可启动镜像**完全一致**。

## 5. 与 dipper 方案对比

`/tmp/mi8-dualboot-lab/tools/compose_dipper_boot.py`（实测阅读）：

| 项 | dipper 方案 | 结论 |
|---|---|---|
| 打包工具 | **自写 python**（`struct` 手工拼 header），不用 mkbootimg | — |
| page_size | `assert page==4096`（硬断言，从原厂镜像读出） | **4096**，与 equuleus 相同 → page 大小不是「dipper 能跑而我们跑不了」的差异点；反倒是我们用了 2048 |
| header 版本 | `assert … ==0, 'Only legacy header version zero is supported'` | dipper 用 **v0**，equuleus 构建用 **v1**（差别在 header 长度 1632 vs 1648 与 recovery_dtbo 字段） |
| DTB 份数 | `dtb=dec.unused_data`，把**原厂 kernel 段 gzip 之后的所有字节原样保留**（可能多份） | **没有缩减成 1 份** —— dipper 的做法与「保留整段 append-DTB」一致 |
| kernel 段构造 | 保留**原厂 Linux `Image` 原体**，用 kernelpatcher 改首指令跳 BootShim，再 `Image+FD+payload` 一起 gzip，然后 `+dtb` 尾巴 | 与 uefi-msm 的「BootShim+FD 直接当 kernel」不同：dipper 的 kernel 段解压后**仍是合法 ARM64 Image**（`ARM\x64` @ 0x38） |
| id/校验 | 重算 `sha1(kernel+len+ram+…)` 写 header[576:608] | 与本候选一致（我们已实测该公式对厂商镜像 `MATCH`） |

**关键判断（Q2）**：
- 「只需换成 page_size=4096 + 正确的 1 份 DTB」在**匹配语义上足够**（§4.6：单份 (0x4f,0x20001) 也能唯一匹配），但**不足以解释上一轮失败**，因为我们旧镜像里的单份 DTB 恰恰就是 `board-id=0x4f / msm-id=0x20001` 的 equuleus 真机树，匹配键与 #17 等价。
- 因此**真正的差异不是「份数」**，而是我们旧镜像与已知可启动镜像在 **9 个 header/打包维度**上都不一致（见 §7）。本任务给出的候选镜像把这 9 项**全部对齐**，份数也照抄 18 份 —— 这是「消除变量」而不是「论证 18 份必要」。
- 若要**严格回答「必须 18 份吗」**：**没有证据表明必须**；但**也没有证据表明 1 份就够**（abl 二进制不可得）。成本上复刻 18 份是零，故采纳。

## 6. 新候选镜像（未刷写）

**文件**：`<WORKSPACE>/work/runs/m1-dtb-format-fix/boot-equuleus-fmtfix.img`
**大小**：15,478,784 B ｜ **sha256**：`06c21423dea3ed99bef420d4a4b8163d0a321b5cf4d99076265e36fe63874d31`
（boot 分区容量 67,108,864 B，占 23%，余量充足）

### 6.1 完整打包参数（`build_cmd.sh` 原样）

```sh
python3 work/edk2/tools/mkbootimg.py \
  --kernel /tmp/new_kernel.bin \        # = h1 的 gzip 流(6,068,920 B，逐字节未改) + 18 份 DTB(7,598,892 B)
  --ramdisk /tmp/vendor_ramdisk.bin \   # = 厂商镜像 ramdisk 原样 (1,802,539 B)
  --pagesize 4096 \
  --base 0x00000000 \
  --kernel_offset 0x00008000 \
  --ramdisk_offset 0x01000000 \
  --tags_offset 0x00000100 \
  --os_version 17.0.0 --os_patch_level 2026-11 \
  --header_version 1 \
  --cmdline "$(cat /tmp/vendor_cmdline.txt)" \
  --id \
  -o work/runs/m1-dtb-format-fix/boot-equuleus-fmtfix.img
```

（`--pagesize/--base/--*_offset` 完全取自 §2；`--cmdline` = 厂商 header 里那 443 B 原文；`--id` 复算 header[576:608] 的 sha1，公式已用厂商镜像验证 `MATCH`。）

### 6.2 kernel 段构造（payload 零改动）

| 层 | 值 |
|---|---|
| gzip 流 | **6,068,920 B**，与 `h1-real-dtb` 镜像里的 gzip 流**逐字节相同**（未重新压缩 → payload 不可能变） |
| 解压后 | **7,340,296 B**：192 B BootShim(`2f568306…`) + 7,340,032 B FD(`744efb08…`) + 72 B XNUP 容器 |
| BootShim 头 | `code0@0=01 06 00 10`、`code1@4=15 00 00 14`、magic `ARMd`@0x38、`EDK2-MSM`@0x40、`0xce000000`@0x48、`0x00700000`@0x50（=ARM64 Image 形态：`ARM\x64` magic 在位） |
| 18 份 DTB | 7,598,892 B，紧接 gzip 流末尾，逐份 sha256 **与 `Image.gz-dtb`/构建 `.dtb` 完全一致（0 mismatch）** |

### 6.3 反向校验（全部实测，`verify_fmtfix.py`）

| 检查 | 结果 |
|---|---|
| `unpack_bootimg --boot_img` 解析 | magic `ANDROID!`、`kernel_size=13,667,812`、`kernel load addr 0x00008000`、`ramdisk size 1,802,539`、`ramdisk addr 0x01000000`、`tags 0x00000100`、`page size 4096`、`os version 17.0.0`、`patch 2026-11`、`header version 1`、`header size 1648`、cmdline 与厂商 443 B 全同 ✅ |
| header 逐字段 vs 厂商 | `magic/kernel_addr/ramdisk_addr/second_*/tags_addr/page_size/header_version/os_version/name/cmdline/extra_cmdline/recovery_dtbo_*/header_size` → **全部 OK**；仅 `kernel_size`（13,667,812 vs 22,761,453）、`id` 不同（预期） |
| header 前 4096 B 字节比对（屏蔽 `kernel_size`@8、`ramdisk_size`@16、`id`@576:608） | **完全相同** ✅ |
| DTB 份数 | **18**，尾部 7,598,892 B 全部被 18 段吃净（`pos == len(tail)`）✅ |
| 每份 DTB vs 构建产物 | 18/18 (size, sha256) 一致，**mismatch = none** ✅ |
| board-id=0x4f 在位 | idx16（MP v2，0x141/0x20000）与 **idx17（MP v2.1，0x141/0x20001）**；**#17 sha256 = `8bfe230a4e5473196a9af917a5f6c011d3933270eb0564e05e056c1786974467` = 厂商镜像 #17 = `equuleus-mp-v2.1.dtb`** ✅ |
| gzip 可解回 | 6,068,920 → 7,340,296 B，与 h1 payload **逐字节相同** ✅ |
| 幂等复现 | `sh build_cmd.sh` 重跑 → 产物 sha256 **仍是 `06c21423…`**（rc=0）✅ |

### 6.4 已知「未对齐」项（刻意保留）

1. **无 AVB hash footer**：厂商/ROM 镜像末尾有 `AVBf`（64 B footer）。加 footer 需要 ROM 的签名私钥；本机 `avbtool` 可用但无对应 key。真机 `verifiedbootstate=orange`（unlocked，`raw/…proc_cmdline.txt`）→ 不校验。**与之前三次已成功 `flash boot` 的候选镜像行为一致，不算回归**。
2. **未补齐到 67,108,864 B**：`fastboot flash boot` 接受短镜像（之前 6.5 MB 也 flash 成功）。

## 7. 旧镜像 vs 已知可启动镜像：9 项差异（这是候选镜像要消除的东西）

| # | 字段 | ROM/厂商镜像（可启动） | `h1-real-dtb`（USB 全灭） |
|---|---|---|---|
| 1 | `page_size` | **4096** | **2048** |
| 2 | `kernel_addr` | 0x00008000 | 0x10000000 |
| 3 | `ramdisk_addr` | 0x01000000 | 0x10000000 |
| 4 | `tags_addr` | 0x00000100 | 0x10000000 |
| 5 | `cmdline` | 443 B（`console=ttyMSM0…androidboot.*`） | **空** |
| 6 | `os_version` | 0x220001ab (17.0.0 / 2026-11) | 0x12000149 (9.0.0 / 2020-09) |
| 7 | append-DTB 份数 | 18 | 1（且是运行期 `dtc -I fs` 回编译树，非构建产物） |
| 8 | `ramdisk_size` | 1,802,539 | 1 |
| 9 | 镜像体积/尾部 | 67,108,864（分区对齐 + AVB footer） | 6,555,648（无 footer） |

> 附带事实：`h1` 的 header 来自 `work/edk2/Silicon/platform.sh.inc:20-33` 的 `platform_build_bootimg()`：它显式传 `--kernel_offset 0 --ramdisk_offset 0 --tags_offset 0`，且**不传 `--pagesize`**（→ mkbootimg.py 默认 2048）、不传 `--cmdline`。`configs/devices/equuleus.conf:6-8` 里 `BOOTIMG_OS_VERSION=9.0.0 / PATCH=2020-09`。**差异 1–6 全部由此而来**；差异 7 来自 `platform_build_kernel()` 只 `cat` 了 `FdtBlob_compat/equuleus.dtb` 一份。

## 8. 方案 A（复刻格式，已做）vs 方案 B（改 UEFI，仅评估）

### 8.1 相关源码位置（实测行号，`work/edk2`）

| 位置 | 关键行 |
|---|---|
| `Silicon/Qualcomm/QcomPkg/PrePi/ModuleEntryPoint.S:30-31` | `mov x10, FixedPcdGet64 (PcdDeviceTreeStore)` / `str x0, [x10] // oh my fdt` |
| `Platform/Qualcomm/sdm845/sdm845.dsc:51` | `gSimpleInitTokenSpaceGuid.PcdDeviceTreeStore\|0x83300000` |
| `Silicon/Qualcomm/QcomPkg/Library/MemoryInitPeiLib/MemoryInitPeiLib.c:9` | `#define FDT_DIRECT`（→ 走直读 PCD 分支，不找 protocol） |
| 同上 `:102-105` | `Fdt = GetFdt();` `ASSERT(Fdt != NULL);` `while (fdt_get_memory(Fdt, …))` |
| `Silicon/Qualcomm/QcomPkg/Include/Library/FdtParserLib.h:46-55` | `FdtAddress = *(EFI_PHYSICAL_ADDRESS*)FixedPcdGet64 (PcdDeviceTreeStore);` → `if (FdtAddress < PcdSystemMemoryBase) return NULL;` → `return get_fdt_from_pointer((VOID*)FdtAddress);` |
| `GPLDrivers/Library/SimpleInit/src/lib/fdtparser.c:22-27` | `get_fdt_from_pointer`：`if(!fdt) return NULL; int r=fdt_check_header(fdt); if(r!=0) return NULL;` |
| 同上 `:76-78` | `fdt_get_memory()` 是 **NULL 安全**：`return fdt?…:false;` |

**重要更正（评审用，非阻塞）**：上一轮「`ASSERT(Fdt != NULL)` 在 RELEASE 被编译掉 → `fdt_get_memory(NULL)` 空指针死机」这条**在源码上不成立**——`fdt_get_memory` 对 NULL 返回 false，`while` 直接跳过，不会崩。真正会崩的是 **`fdt_check_header(垃圾指针)` 解引用**（x0 若为非 0 且落在未映射/异常区域 → 数据异常；若落在可用 DRAM 的随机数据上，多半 `fdt_check_header` 返回非 0 → 退化为 NULL → 不崩）。也就是说：**「x0 是垃圾」能解释崩溃，但崩溃点需要实测才能钉死**（见 §9 风险 1）。

### 8.2 方案 B 的可行性与代价

| 变体 | 改动 | 代价/风险 |
|---|---|---|
| B0 诊断（建议作为 B 的第一步） | 在 `PrePi/ModuleEntryPoint.S` 里，`str x0,[x10]` 之前把 x0、`[x0]`、`[x0+4]`（totalsize）写到固定内存/帧缓冲早期打印 | 3–10 行汇编，重建 UEFI（构建链已有，`work/hackios/build-equuleus-loader-uefi.sh`）。**能一次性回答「x0=0 / 垃圾 / 合法指针」**，直接决定 A 是否会成功 |
| B1 指针校验 + 回退 | `FdtParserLib.h:46-55`：加 `if (FdtAddress < 0x80000000 \|\| FdtAddress > 0xFFFFFFFF \|\| fdt_check_header(...)!=0) { 扫描 0x80000000–0x90000000 找 d0 0d fe ed + 合理 totalsize }` | 纯 C，10–20 行，不改构建系统。但**若 abl 根本没把 DTB 放进 DRAM，扫描也找不到** |
| B2 内嵌 DTB 兜底 | 把已知好的 `equuleus-mp-v2.1.dtb` 作为 `.incbin` 嵌进 PrePi（或在 `dipper.fdf.inc` 加 FFS RAW + 固定 PCD 地址），`GetFdt()` 失败时用它 | 需要动 `.S`/`fdf`/构建规则，FD 变大 0.5 MB；风险中等，但**彻底摆脱对 abl 传 x0 的依赖** |
| B3 跳过 ASSERT/直接 panic 打印 | `MemoryInitPeiLib.c:103` 换成 `if (Fdt==NULL) { DEBUG(...); }` | 治标：RELEASE 下 DEBUG 也不输出 → **无效**，除非改 `Platform.sh` 打开串口/帧缓冲日志 |

### 8.3 判断：A vs B

- **先 A**：候选镜像已成品、零代码风险、一次 `fastboot flash boot` 即得到答案；且它把 §7 的 9 项差异全部消除，**信息增益最大**（若仍失败，就同时排除「格式」这一整类原因）。
- **B 更可能成功？不必然**：B 能绕过 x0，但前提是「DT 内容可从别处获得」。B2（内嵌）确实能完全绕开 abl，但要重建 UEFI + 改 FDF，风险中等；而且若 §7 的其它差异（如 page_size/cmdline）也在起作用，B 会掩盖而不是解决。
- **代价对比**：A = 刷一次（可回退，`boot-backup.img` 完好）；B = 改 2–3 处源码 + 重建 + 刷一次（且要先花一轮做 B0 诊断）。
- **推荐路径**：A 刷写验证 → 若失败，立刻做 B0（打印 x0）→ 再按结果选 B1/B2。

## 9. 风险与未决

1. **「x0 垃圾」的崩溃点未被源码证实**（§8.1 更正）。若 x0 实际是「合法地址但内容不是 DTB」，则 A 可能无效——那时 B0 诊断是唯一低成本突破口。
2. **abl 二进制不可得**：匹配失败时的回退行为、是否校验发现（AVB）之外的镜像合法性（例如是否要求解压后为合法 ARM64 Image）无法静态确认。注意我们的 kernel 解压后是 BootShim+FD（BootShim 带 `ARM\x64` magic、`image_size=0`），而 **dipper 方案刻意保留了原厂完整 Linux Image 原体**（§5）——如果 equuleus abl 校验 `image_size`/Image 完整性，A 会失败而需要改用 dipper 式「Image 原体 + 补丁入口」构造。**这是 A 的最大残余风险，建议刷写前先接受这一可能性。**
3. 无 AVB footer（§6.4.1）：orange 状态不校验，但若用户之后回锁 bootloader 会立刻不启动。
4. 18 份 DTB 的顺序依赖 `find`（`CONFIG_…_NAMES=""`）。本候选直接复制已验证镜像的字节序列，不重新 `find`，因此**顺序不可能漂移**；但若将来重新跑 ROM 构建再取 `Image.gz-dtb`，顺序可能与本次不同（匹配仍唯一，不影响选择）。

## 10. 复现命令

```sh
cd <WORKSPACE>
sh work/runs/m1-dtb-format-fix/build_cmd.sh          # 生成 + 自动校验，rc=0
sha256sum work/runs/m1-dtb-format-fix/boot-equuleus-fmtfix.img
# 期望 06c21423dea3ed99bef420d4a4b8163d0a321b5cf4d99076265e36fe63874d31
unpack_bootimg --boot_img work/runs/m1-dtb-format-fix/boot-equuleus-fmtfix.img
```

产物目录 `work/runs/m1-dtb-format-fix/`：

| 文件 | 说明 |
|---|---|
| `boot-equuleus-fmtfix.img` | 候选镜像（15,478,784 B / `06c21423…`）**未刷写** |
| `build_cmd.sh` | 一键复现 + 校验 |
| `prepare_inputs.py` | 只读取材：厂商 header/cmdline/ramdisk、h1 的 gzip 流、`Image.gz-dtb` 的 18 份 DTB |
| `verify_fmtfix.py` | 反向校验（header 逐字段、header 字节比对、18 份 sha、payload gunzip、board-id 0x4f） |
| `dtb-list.tsv` | 18 份明细（idx/偏移/大小/sha256/文件名/model/board-id/msm-id） |
| `SHA256SUMS` | 上述产物与关键输入的 sha256 |