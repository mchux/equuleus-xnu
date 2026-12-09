# G 任务：BootShim 的 `UEFI_BASE` / `UEFI_SIZE` 在 equuleus 上应取什么值

- 性质：**纯主机侧只读分析**。全程未执行任何 `adb` / `fastboot` / `lsusb` 设备命令，未改 `tools/BootShim/` 源码，未改 `work/8ud-baseline/` 既有文件（本文件除外），未下载任何内容。
- 分析对象：`work/edk2/tools/BootShim/{BootShim.S,Makefile,BootShim.bin}`、`work/edk2/build.sh`、`work/edk2/configs/`、`work/edk2/Silicon/Qualcomm/sdm845/Library/PlatformMemoryMapLib/PlatformMemoryMapLib.c`、`work/runs/g6-a-conservative/boot-equuleus.img`、`work/edk2/workspace/Build/equuleus/RELEASE_CLANG38/FV/SDM845_UEFI.fd`、`rom/evolution-17/kernel/.../dts/qcom/`。
- 结论一句话：**A —— `UEFI_BASE=0xCE000000` / `UEFI_SIZE=0x00700000` 对 equuleus 仍然正确**（它们是 **SoC（sdm845）级**常量，不是 dipper 专有值，且 `0xCE000000` 不与任何 dts 保留区或 bootloader 已知区重叠）。但本次分析**另找到一条足以独立解释"卡 logo + USB 全空"的实锤缺陷**：烧进去的 boot.img 里 append 的 DTB 是 **dipper 的 DTB**（文件名却叫 `equuleus.dtb`），见 §Q3-A2。

---

## Q1. 这两个值的用途与来历

### Q1.1 `UEFI_BASE` / `UEFI_SIZE` 在汇编里怎么用

`work/edk2/tools/BootShim/BootShim.S`（92 行，全文已读）：

```
 38:_StackBase:
 39:	/* Text Offset */
 40:	.quad UEFI_BASE
 41:
 42:_StackSize:
 43:	/* Image Size */
 44:	.quad UEFI_SIZE
```
（`work/edk2/tools/BootShim/BootShim.S:38-44`）

```
 46:_Start:
 47:	mov	x4, x1          /* x4 = _Payload 的运行时地址（= 紧跟在 shim 之后的 FD） */
 48:	ldr	x5, _StackBase  /* x5 = UEFI_BASE */
 49:	cmp	x4, x5
 50:	beq	_Entry          /* 若已经在该地址则跳过拷贝 */
 51:	ldr	x6,	_StackSize /* x6 = UEFI_SIZE */
 52:
 53:_CopyLoop:
 54:	ldp	x2, x3, [x4], #16
 55:	stp	x2, x3, [x5], #16
 56:	subs	x6, x6, #16
 57:	b.ne	_CopyLoop
```
（`BootShim.S:46-57`）

```
 79:	ldr	x5, _StackBase
 80:
 81:_Entry:
 82:	br	x5
 83:
 84:_Dead:
 85:	/* We should never get here */
 86:	b	_Dead
```
（`BootShim.S:79-86`）

`_Payload` 起点：`BootShim.S:1-6`
```
  1:_Head:
  2:	/* Set _Entry address */
  3:	adr	x1, _Payload
  5:	/* Jump to the real code */
  6:	b	_Start
```
且 `BootShim.S:91-92`：`_Payload:` / `/* Your code will get ran right after this binary */` —— **FD 就紧接在 shim 二进制之后**（shim 192 B，FD 7,340,032 B 从文件偏移 192 开始）。

**BootShim 的职责 = 纯"搬运 + 跳转"（relocate + branch）**，三件事，**没有解压**：
1. 把自己前面的 87 行当成一个"假 Linux arm64 Image 头"（`text_offset=0`、`image_size=0`、`flags=0`、`"ARM\x64"` magic、`"EDK2-MSM"` 标记），让 abl 把它当 kernel 接受（`BootShim.S:8-36`；`_StackBase0` 上一行注释 `//has to be 0 on some devices` 说明 `text_offset` 必须为 0）。
2. 把 `_Payload` 起 `UEFI_SIZE` 字节 **memcpy** 到 `UEFI_BASE`（`BootShim.S:53-57`）。
3. 可选地把 FD 之后的 `XNUP` 容器拷到 `PAYLOAD_BASE`（`BootShim.S:59-75`，HackiOS 增量，见 `patches/edk2-sdm845.patch`），最后 `br x5` 跳到 `UEFI_BASE`（`BootShim.S:79-82`）。`_Dead` 死循环只是兜底，正常永远到不了。

解压不在 shim 里：【由 abl 完成】。证据：被烧的 kernel 段本身是 gzip 流（`boot-equuleus.img` 文件偏移 2048 处 `1f 8b 08`），解压后才是 `shim(192 B) + FD(7,340,032 B)`（本任务实测，见 §验证）。

### Q1.2 Makefile 的默认值与可覆盖性

`work/edk2/tools/BootShim/Makefile`（24 行，全文已读）：
```
  7:PAYLOAD_BASE     ?= 0xF0000000
 14:BootShim.elf: BootShim.S
 15:	$(CC) -c $< -o $@ -DUEFI_BASE=$(UEFI_BASE) -DUEFI_SIZE=$(UEFI_SIZE) -DPAYLOAD_BASE=$(PAYLOAD_BASE)
 20:BootShim.Dualboot.elf: BootShim.Dualboot.S
 21:	$(CC) -c $< -o $@ -DUEFI_BASE=$(UEFI_BASE) -DUEFI_SIZE=$(UEFI_SIZE)
```
- **`UEFI_BASE` / `UEFI_SIZE` 在 Makefile 里既没有 `?=` 也没有 `=` —— 完全无默认值**，只能从命令行/环境传入（上游 `tmp/edk2-sdm845-check/repo/tools/BootShim/Makefile` 同样如此，第 13/19 行同一写法）。唯一有 `?=` 的是 `PAYLOAD_BASE`（第 7 行，HackiOS 增量），且该 `?=` 也意味着**可被环境变量覆盖**（未导出时用 0xF0000000）。
- 真正的默认值在 **build.sh + SoC 配置**里：
  - `work/edk2/build.sh:118-121` → `make UEFI_BASE=${FD_BASE} UEFI_SIZE=${FD_SIZE}`
  - `work/edk2/build.sh:138` → 同两个值再传给 EDK2 构建 `-D FD_BASE="${FD_BASE}" -D FD_SIZE="${FD_SIZE}"`（即 **FD 内部也按这个基址编译**，见 Q1.3）
  - `work/edk2/configs/sdm845.conf:1-2`：
    ```
    1:FD_BASE=0xCE000000
    2:FD_SIZE=0x00700000
    ```
  - 构建日志确证取值链路：`work/hackios/logs/g4b-build-20261201-153648.log:710-713`（`source configs/sdm845.conf` → `++ FD_BASE=0xCE000000` / `++ FD_SIZE=0x00700000`）、`:753-754`（`make UEFI_BASE=0xCE000000 UEFI_SIZE=0x00700000` / `-DUEFI_BASE=0xCE000000 -DUEFI_SIZE=0x00700000 -DPAYLOAD_BASE=0xF0000000`）。
- 二进制落盘证据（本任务实测 `BootShim.bin` 192 B）：文件偏移 `0x48` = `0x00000000CE000000`，`0x50` = `0x0000000000700000`；`0x38`=`"ARM\x64"+0`、`0x40`=`"EDK2-MSM"` 与 `.S:30-36` 完全对应。烧进机的镜像里这 192 B 与 `work/edk2/tools/BootShim/BootShim.bin` **逐字节相同**（sha 级比较，见 §验证）。

### Q1.3 为什么是 `0xCE000000`：它对应哪块内存

**不是 SDM845 硬件固定地址，而是 edk2-msm（Renegade/edk2-porting）项目的平台级约定**，并且在 FD 自己的内存映射表里被显式写死：

`work/edk2/Silicon/Qualcomm/sdm845/Library/PlatformMemoryMapLib/PlatformMemoryMapLib.c:47-52`
```
 47:    /* RAM partition regions */
 48:    {"DXE Heap",          0xA0000000, 0x2E000000, AddMem, SYS_MEM, SYS_MEM_CAP, Conv,   WRITE_BACK_XN},
 49:    {"UEFI FD",           0xCE000000, 0x02000000, AddMem, SYS_MEM, SYS_MEM_CAP, BsData, WRITE_BACK},
 50:
 51:    /* 4GiB Memory */
 52:    {"RAM Partition",     0xD0000000, 0x0ADFA0000, Mem4G,  SYS_MEM, SYS_MEM_CAP, Conv,   WRITE_BACK_XN},
```
关键算术：**`DXE Heap` 从 `0xA0000000` 起、长 `0x2E000000`，终点正好 = `0xCE000000`；紧接着 `0xCE000000 + 0x02000000 = 0xD0000000` 才是普通 RAM。** 也就是说 `0xCE000000` 是 UEFI 自己规划的 "\u200bDXE 堆末尾之后、4 GiB 常规 RAM 之前的 32 MiB 专属区"，UEFI 起来后**必须**在那里看到自己的 FD。所以：
- 这个值与 FD 的编译期 `-D FD_BASE` 必须一致（`build.sh:138`），**shim 单独改会与 FD 内部映射表打架**（DXE 堆会直接压在 FD 上）。
- 它不是 dipper 专有：**14 个 SoC 配置全都是 `FD_BASE=0xCE000000`**（`work/edk2/configs/`：`msm8998/sdm660/sdm670/sdm845/sm6225/sm6375/sm7125/sm7150/sm7325/sm8150/sm8250/sm8350/sm8475/sm8550.conf` 第 1 行），`Silicon/Qualcomm/{sdm845,sdm660,sm8350,sm8475,sm8550,sm7325}/Library/PlatformMemoryMapLib/*.c` 也都是同一行 `{"UEFI FD", 0xCE000000, ...}`。
- 同一文件里另有一处 `{"UEFI FD", 0x9FC00000, 0x00300000}`（`:32`），那是**另一条引导路径（FV Region 常驻 flash 映射/XIP 变体）**的占位，`0x9F800000` 起是 `FV Region`（`:31`）；我们这条 `boot.img` 路径用的是 `:49` 的 `0xCE000000`，且 `boot.sh:121/138` 用的 `FD_SIZE=0x00700000` 与 `:49` 的 `0x02000000`（预留上限 32 MiB）不冲突（我们只用前 7 MiB）。

### Q1.4 参考仓库 `tmp/pi-github-repos/runtime-*/`（dipper-xnu）里的搜索结果

搜索命令与结果（均限定该目录，未外扩）：
```
rg -n '0xCE000000|UEFI_BASE|0x00700000|UEFI_SIZE' tmp/pi-github-repos/runtime-tUh3Gc/ --glob '!*.patch'   → 无命中
rg -ni 'ce000000' tmp/pi-github-repos/runtime-tUh3Gc/a1a619b3.../                        → 无命中（含 docs/ system/ tools/ 全部非 patch 文件）
rg -n -B3 -A6 'UEFI_BASE' tmp/.../patches/edk2-sdm845.patch                              → 唯一命中：
  patch:116-117  -$(CC) ... -DUEFI_BASE=$(UEFI_BASE) -DUEFI_SIZE=$(UEFI_SIZE)
                 +$(CC) ... -DUEFI_BASE=$(UEFI_BASE) -DUEFI_SIZE=$(UEFI_SIZE) -DPAYLOAD_BASE=$(PAYLOAD_BASE)
```
- **UNKNOWN：dipper-xnu 参考仓库里没有任何一段文字解释"为什么是 0xCE000000"**。搜过的关键词：`UEFI_BASE`、`UEFI_SIZE`、`ce000000`（大小写不敏感）、`0x00700000`，范围 = 该 repo 全树（排除 `*.patch`）+ 该 repo 的 patch 全文。
- 它的 patch 只做了两件事：给 Makefile 加 `PAYLOAD_BASE`、给 `.S` 加 `XNUP` 拷贝段（即 HackiOS 的 kernel 容器，`BootShim.S:59-75`）。**对 `0xCE000000` 本身没有改动、也没有注释** —— 说明 dipper-xnu 沿用了上游默认值，这本身就是"不是 dipper 特调值"的反证。
- 值与来历的最强证据还是 §Q1.3 的 `PlatformMemoryMapLib.c`（工程自己的代码，比文档可靠）。回答"对应 SDM845 哪块内存"：**`0xCE000000` 落在 SDM845 4 GiB DRAM（`0x80000000` 起）内部的高端、`0xD0000000` 之下 32 MiB 位置**；它与 Qualcomm 传统固定地址（`0x85FC0000` removed/AOP、`0x85700000` hyp、`0x85D00000` xbl/MPSS_EFS）相比完全是另一块区，不属于 `KERNEL_BASE`/`TAGS_BASE` 一类约定。

---

## Q2. equuleus 与 dipper 在这块内存上是否相同

### Q2.1 已有实测量（不重采设备）
`work/8ud-baseline/facts.md:202-209`（§D.7）与 `work/8ud-baseline/diff-vs-dipper.md:16`（第 7 行）：

| 区 | 8UD 实测（`facts.md:205-209`） | dipper（`diff-vs-dipper.md:16`） | 判定 |
|---|---|---|---|
| removed_region | `0x85fc0000` + `0x04940000`（73 MiB） | 同 | **逐字节一致** |
| qseecom / seecom | `0x8ab00000` + `0x01400000`（20 MiB） | `seecom 0x86d00000` + `0x03C00000`（60 MiB） | **不一致** |
| ramdump_fb | `0xaf000000` + `0x01000000`（16 MiB） | 同 | **逐字节一致** |
| ramoops | `0xb0000000` + `0x00400000`（4 MiB） | 同 | **逐字节一致** |
| slpi | `0x96b00000` + `0x01400000`（20 MiB） | — | 8UD 实测 |
| adsp | `0x8c500000` + `0x01e00000`（30 MiB） | — | 8UD 实测 |

**这 6 个区的最高地址 = `ramoops` 的 `0xb0400000`。`0xCE000000` 高于这个上界 `0x1DBFC000`（≈475 MiB）。**

### Q2.2 关键推理：`0xCE000000` 是否与任何保留区/bootloader 占用冲突

1. **dts 侧（equuleus + 共用 sdm845 底座）没有 `0xA0000000` 以上的任何保留区。**
   命令与结果（在 `rom/evolution-17/kernel/xiaomi/sdm845/arch/arm64/boot/dts/qcom/` 内）：
   ```
   grep -nE 'reg = <0 0x(a|b|c|d)[0-9a-f]{6} ' sdm845.dtsi equuleus-p0.dtsi  → 无输出
   ```
   即 equuleus 全树 + sdm845 底座**没有任何 `reserved-memory` 节点落在 `0xA0000000` 及以上**；`slpi_region@0x96b00000`（`sdm845.dtsi:590`）、`adsp_region@0x8c500000`（`sdm845.dtsi:554-557`）等 8UD 独有区也都远低于 `0xCE000000`，**不冲突**。
2. **`xbl` / `hyp` 节点两机共用同一份 `sdm845.dtsi`，且都在低端**：
   ```
   sdm845.dtsi:509   hyp_region: hyp_region@85700000 {   reg = <0 0x85700000 0 0x600000>;
   sdm845.dtsi:514   xbl_region: xbl_region@85e00000 {   reg = <0 0x85d00000 0 0x200000>;
   ```
   `equuleus-p0.dtsi` 只 override 了 `ramdump_fb_region@af000000`（`equuleus-p0.dtsi:34`），**没有覆盖、也没有新增任何高端区**。**全树无 `mem-offline` 节点**（`grep -iE 'mem-offline|mem_offline' sdm845.dtsi equuleus*.dtsi` 空）。
   → dts 层面 equuleus 与 dipper 在"`0xCE000000` 附近"**没有任何差异**。
3. **bootloader 自身运行时占用（dts 看不到的硬约束）**：Qualcomm 的 abl/xbl 运行区在 dts 里只体现为 `hyp_region`/`xbl_region` 的"间接痕迹"。更权威的是 FD 自己的 DDR 表 `PlatformMemoryMapLib.c:9-49`（DDR 区间全表，逐条都低于 `0xA0000000`，除 `DXE Heap`/`UEFI FD`/`RAM Partition` 三行），其中：
   ```
    9: {"RAM Partition", 0x80000000, 0x01AC0000}      10: {"HLOS 1",     0x81AC0000, 0x03B40000}
   11: {"Runtime Data",  0x85600000, 0x00080000}      12: {"Runtime Code",0x85680000, 0x00080000}
   13: {"Hypervisor",    0x85700000, 0x00600000}      14: {"MPSS_EFS",    0x85D00000, 0x00200000}
   17: {"AOP",           0x85FC0000, 0x00020000}      19: {"SMEM",        0x86000000, 0x00200000}
   20: {"TZ",            0x86200000, 0x00B00000}      22: {"TZApps",      0x86D00000, 0x03C00000}
   25: {"TGCM",          0x8AB00000, 0x01400000}      27: {"PIL_REGION",  0x8BF00000, 0x0D200000}
   28: {"HLOS 4",        0x99100000, 0x04230000}      30: {"Display Reserved", 0x9D400000, 0x02400000}
   31: {"FV Region",     0x9F800000, 0x00400000}      32: {"UEFI FD(常驻)",0x9FC00000, 0x00300000}
   ```
   → `0xCE000000` 只与 `:48` 的 `DXE Heap` 的**终点边界**相接，与 `:49` 的 `UEFI FD` 完全重合。**没有任何一条把 `0xCE000000` 判给别的消费者。**
   **UNKNOWN**：abl 在**跳转到 kernel 之前**把 boot.img 解压到哪个物理地址（=`shim` 的 `_Payload` 源地址），这份 DDR 表里没有、dts 里也没有；这决定"memcpy 源/目的是否重叠"，只能靠设备侧或 abl 反汇编确定（本任务受"禁止 adb/fastboot"约束，未取）。

### Q2.3 结论
`UEFI_BASE=0xCE000000`（+7 MiB → `0xCE700000`，仍 `< 0xD0000000`）**不与 8UD 的任何实测保留区、任何 dts 节点、任何 bootloader 已知区冲突**。两机在这块内存上的差异（`qseecom` 20 vs 60 MiB 等）全部位于 `0x8A000000~0xB0400000`，**不触及 `UEFI_BASE`**。

---

## Q3. 可执行结论（三选一）

### 判定：**A —— 两个值对 equuleus 仍然正确**

依据（4 条，均可复核）：
1. **它们是 SoC 级常量，不是 dipper 值**：`configs/sdm845.conf:1-2` 定义的 `FD_BASE/FD_SIZE` 被 14 个 SoC 配置共用（`work/edk2/configs/*.conf` 第 1-2 行），dipper-xnu 的 patch 从未改过它们（§Q1.4）。
2. **FD 内部把它当契约**：`PlatformMemoryMapLib.c:48-52` 中 DXE 堆终点 = `0xCE000000`，`UEFI FD` 区 = `0xCE000000+0x02000000`；`boot.sh:138` 用同一个 `FD_BASE` 编译 FD。改 shim 不改 FD ⇒ 映射表自相矛盾（DXE 堆会覆盖 FD）。**反过来说：若地址真的错了，症状会是"UEFI 起来了但内存管理错乱"，而不是"USB 零枚举"。**
3. **镜像内部自洽**：`UEFI_SIZE=0x00700000` **正好等于** FD 实际长度 7,340,032 B（`SDM845_UEFI.fd` 与 `FVMAIN_COMPACT.Fv` 都是 7,340,032 B），memcpy 不截断、不越界 1 字节。若 `UEFI_SIZE` 偏小，FD 尾部（含 `FVMAIN.Fv` 的 DXE 卷，位于 FD 偏移 `0x0000C1C0` 起）会被截掉 → 那是"起不来但至少 PrePi 会跑一段"的症状，也不符合"USB 零枚举且在 ABL 之后立刻死"。
4. **`0xCE000000` 无冲突**（§Q2），且设备是 6 GiB 机型，`0xCE000000` 稳定在 4 GiB 内的常规 DDR 高端。

### A 情形下"下一个要查的项"（按可疑度排序，A2 是本轮新发现的实锤）

**A0（前提校正，必须记住）**：`fastboot` 只在 abl 处于 fastboot 模式时才枚举 USB；正常引导时 abl **本来就不会**枚举。因此"t+15..300 三样全空"= **abl 已经把控制权交出去了**（屏幕停在 `Mi` logo 是 abl 画的连续开机画面），失败点在 **shim 或 UEFI 早期**，不在 abl 取镜像/校验阶段。已实测：flash `OKAY 0.213s`、`partition-size:boot: 0x4000000`（`f1-boot-test-report.md:100-108`）。

**A1｜STILL OPEN：shim 的 memcpy 源地址（= abl 解压 boot.img 的目的地）是否与 `0xCE000000` 重叠** —— 若重叠，`_CopyLoop` 会边拷边覆盖源，跳到垃圾 ⇒ 正是"零 USB 硬挂"。**查法**：反汇编设备 `abl`（`bootloader/` 目录下的 xbl/abl 或 `work/8ud-baseline/loader-dipper-string-analysis.md` 同源的 loader 镜像）搜 `LinuxLoader`/`boot_linux_from_mmc` 里的 load-addr 常量与 `zlib` 解压目标；或 Q5-V2 实验（拷贝前后各点亮屏幕一个颜色）直接证伪。

**A2｜实锤缺陷（本轮新发现，强烈建议先修）：烧进 equuleus 的 append-DTB 是 dipper 的 DTB。**
- 构建时 append 的 blob：日志 `work/hackios/logs/g4b-build-20261201-153648.log:1983` → `cat <...>/uefi-equuleus.img.gz <...>/Platform/Xiaomi/sdm845/FdtBlob_compat/equuleus.dtb`。
- 该 blob 的 model 字符串是 **`Xiaomi Technologies, Inc. Dipper new P1 v2.1 cn`**（`strings -n 6 work/edk2/Platform/Xiaomi/sdm845/FdtBlob_compat/equuleus.dtb | head -3`）。
- **`FdtBlob_compat/equuleus.dtb` 与 `FdtBlob_compat/dipper.dtb` sha256 完全相同**（都是 `54dac87914edea4d29377da9e3295425028f5b9bbdbfe24f58f8bf18f70fc47f`，均 494,189 B）→ **有人把 dipper.dtb 复制/软链成了 equuleus.dtb**。
- 被烧镜像里 append 的 494,189 B DTB 与它 sha256 完全相同（`/tmp/appended.dtb` 实测），第 1 条 model 即"Dippers"；`grep -c equuleus` = **0**。
- 影响路径：abl 把 append DTB 指针传给 UEFI（FD 里含 `DxeDtPlatformDtbLoaderLibDefault`，见日志 `:1181`），UEFI 的 board-id / panel / DDR 相关 early init 读到的全是 **dipper 的 board-id（30/50–55）**，而 equuleus 实机 board-id 是 **79**（`diff-vs-dipper.md:10`，第 1 行）。**这是"ABL 交棒之后、USB 起来之前"唯一确定性的错值**，与"卡 logo + 零 USB"的症状高度吻合。
- 修法（不在本任务范围，仅记方案）：用 equuleus 自己的 dtb 覆盖 `FdtBlob_compat/equuleus.dtb`（来源：`rom/evolution-17/kernel/.../boot/dts/qcom/equuleus-mp-v2.1.dts` 编译产物，或设备 `/proc/device-tree` 回读），重建 + 重烧。

**A3｜`boot.img` 与设备原生镜像的三个"非对齐"项（可能被 abl 拒绝，但更可能只是"能起来后功能异常"）**：`page size 2048`（原生 4096）、`os_version 9.0.0/2020-09`（原生 17.0.0/2026-11）、**无 `AVBf` footer**（原生有）。详见 Q4。

**A4｜UEFI 本体 early hang**：RELEASE 构建且**未开 `--uart`**（日志 `:40` 记录构建命令无 `-u`），所以没有任何早期日志通道；若 A1/A2 都排除，就必须走 Q5 的"帧缓冲信标"或 UART 硬件。

**A5｜次要：`PAYLOAD_BASE=0xF0000000` 与 `XNUP` 占位 —— 已静态排除**。镜像里 FD 之后只有 72 B 的 `XNUP` 占位（`work/packages/xnuloader-usb.bin`）。逐字节解析（本任务实测）：`off0`=`"XNUP"`（`0x50554e58`，与 `BootShim.S:61-64` 的 `movz w3,#0x4E58 / movk w3,#0x5055` 一致）、`off4`=`0x40`(64, payload size)、`off8`=`"usb"`、`off0x18`=`0x02`（shim 不读）。`BootShim.S:66-69` 取 `w6=[x4,#4]=64` → `add #23; and #~15` = **80 B**，只往 `0xF0000000` 写 80 B ⇒ **不存在"误读 32 MiB"的问题**（早期报告把 `off0x18` 当 size，属误读）。残留风险仅剩：80 B 比文件 72 B 多读 8 B（越界读，无害）＋ `0xF0000000` 是否可写（6 GiB 机型的常规 DDR 内，abl 已映射）。

---

## Q4. 顺带排除其它嫌疑

### Q4.1 `boot.img` 头部 / dtb 段是否满足 abl 要求（实测 `unpack_bootimg`）
```
$ unpack_bootimg --boot_img work/runs/g6-a-conservative/boot-equuleus.img
boot magic: ANDROID!            kernel_size: 6563133      page size: 2048
kernel load address: 0x10000000 ramdisk size: 1           boot image header version: 1
ramdisk load address: 0x10000000 tags load address: 0x10000000  boot header size: 1648
os version: 9.0.0  os patch level: 2020-09   cmdline: 空
```
- 原始字节核对（`xxd -l 96`）：`0x0c` = `0x10000000`（kernel_addr）、`0x24` = `0x00000800`（2048）、`0x28` = `0x00000001`（header v1）→ **符合 header v1 语义，abl 可解析**（且已实测 abl 走到了画 logo 并交棒，见 Q3-A0）。
- `0x10000000` 的来源：上游 `work/edk2/tools/mkbootimg.py:510` `parser.add_argument('--base', ..., default=0x10000000)` —— **上游默认值，dipper 构建用同样的 0x10000000**，所以"`0x10000000` 不是 DDR 基址"这件事在两机上等价，不构成 equuleus 特有差异（但**它是 A1 的关键输入**：若 abl 真按 `kernel_addr` 解压，源地址 = `0x10000000`，与 `0xCE000000` 不重叠；若 abl 用自己的固定地址，则重叠与否未知 → UNKNOWN）。
- append DTB 段：**494,189 B，而且是 dipper 的 DTB**（§Q3-A2，实锤）。这是本项最重要的发现，比 header 参数更致命。
- 与 dipper 文档的对比：`f1-boot-test-report.md:97` 记录**原生** equuleus boot.img 是 `page size 4096`、`os version 17.0.0 / 2026-11`、**含 `AVBf` footer**；我们的是 `2048 / 9.0.0 / 无 AVBf`。**判定：格式合法但参数不一致；现有失败无法证明与此有关**（abl 是否校验 page_size 与原生一致 → UNKNOWN；风险等级：中）。

### Q4.2 `fastboot flash boot` 是否出现 AVB footer warning
- 本次 flash 全程转录（`f1-boot-test-report.md:100-108`）：
  ```
  $ timeout 120 fastboot -s <DEVICE_SERIAL> flash boot work/runs/g6-a-conservative/boot-equuleus.img
  Sending 'boot' (6414 KB)                           OKAY [  0.158s]
  Writing 'boot'                                     OKAY [  0.039s]
  Finished. Total time: 0.213s
  FLASH_EXIT=0
  $ fastboot -s <DEVICE_SERIAL> getvar partition-size:boot
  partition-size:boot: 0x4000000      # 64 MiB
  ```
- **原文判定：无任何 AVB/footer warning**，报告自己写明"（无 avb warning 输出；该 abl/fastbootd 未做 AVB 校验拦截写入。）"（`f1-boot-test-report.md:111`）。另对 `work/8ud-baseline/d1-flashd.log` 全文 `grep -niE 'Warning|WARNING|avb|AVB'` → **零命中**。
- **判断依据**：写阶段不拦截 ≠ 引导阶段不校验；但本机实测 `verifiedbootstate=orange`（`diff-vs-dipper.md:17`，第 8 行 cmdline）＝ 已解锁、AVB 校验被跳过，**AVB 这条嫌疑可降级为"低"**。

### Q4.3 UEFI FD 入口 vs shim 的 `br` 目标：**匹配**
- shim 目标：`BootShim.S:79-82` `ldr x5,_StackBase; br x5` ⇒ 跳到 **`0xCE000000`（FD 基址）**。
- FD 基址处的实际字节（`xxd -l 96 SDM845_UEFI.fd`）：`0x00000000: 9404 0014` = **`b #0x1250`（合法 AArch64 无条件跳转，偏移 4688）**，随后 `0x28: 5f46 5648`=`_FVH`、`0x20`=`0x00700000`（FvLength 与文件等长）。即 **FD 卷的 zero-vector 被生成成一条跳往真正入口的 `b`** —— 所以"跳到 FD 基址"是这套镜像的既定设计，`br x5` 与 FD 布局**自洽**。
- 落点复核：`xxd -s 0x1250 -l 32 SDM845_UEFI.fd` → `0a66b0d2 400100f9 000080d2 010080d2 a9000094 ...` = 真实指令流（`movz`/`str`/`bl` 群），即 PrePi/SEC 的入口代码，不是数据。**判定：入口匹配，无嫌疑。**

### Q4.4 boot 分区 64 MiB，镜像只有 6.5 MB —— abl 是否要求填满/最小尺寸
- 实测：`partition-size:boot = 0x4000000`（64 MiB，`facts.md:73/133`：`boot(393216,131072=64 MiB) → /dev/block/sde45`），我们的镜像 6,567,936 B。
- **判断依据（三条）**：① 写入既有 `OKAY`，且 `Sending 'boot' (6414 KB)` 未报"image too large"；② abl 解析 header（v1 里 kernel/ramdisk 长度是显式字段）后按字段长度读，**不存在"必须填满分区"的要求**（AVB footer 场景除外，本机无 footer 且已解锁）；③ **决定性旁证**：设备在 flash 后仍画出 `Mi` logo 并交棒（`f1-boot-test-report.md` §3.3 时间线 + Q3-A0 推理）→ abl 已经成功读完并解压/加载了这份 6.5 MB 镜像。**判定：尺寸/填满问题排除。**

---

## Q5. 最小可验证实验（**只写方案，未执行任何设备操作**）

### 核心问题
"shim 是否被执行到"与"memcpy 是否踩坏源 / UEFI 是否挂"必须能**分离观测**。当前唯一的观测通道是**屏幕**（abl 画完 logo 后一直扫描输出 `cont_splash_region`）。方案就用它。

### V0｜先把 A2 修掉（零风险、最省事）
1. 用 equuleus 自己的 dtb 替换 `work/edk2/Platform/Xiaomi/sdm845/FdtBlob_compat/equuleus.dtb`（现为 dipper 副本，sha `54dac879…`）。
2. `bash work/edk2/build.sh --device equuleus` 重建 → 重打 boot.img → 单次 `fastboot flash boot`。
3. 期望：**USB 枚举出 `xnuloader` fastboot 设备**。这一条若成立，全部内存地址问题一次性排除。

### V1｜"帧缓冲信标"（隔离 shim 的每一步；比"只 `b .` 死循环"信息量大得多）
理由：单纯的 `b .` 死循环与"当前故障"外观完全相同（logo 不动、USB 空），**无法区分**，等于白烧一次。改用**写屏幕**当信标：
- 信标区：`cont_splash_region` = **`0x9D400000`，36 MiB**（`sdm845.dtsi:626-629`：`cont_splash_region@9d400000 { reg = <0x0 0x9d400000 0x0 0x02400000>; }`），可容纳 1080×2248×4 = 9.7 MB（面板实分辨率 `panel-resolution-verify.md` §0：1080×2248）。
- 构造：在 `BootShim.S` 里（**在本任务禁止修改的源码之外**另存副本 `BootShim.probe.S`，不改原文件）插入 3 段"涂屏"，每段 = 从 `0x9D400000` 起连续 `stp` 写入固定 32-bit 字（约 8 MB / 16 B per `stp` ≈ 52 万次，几十毫秒），颜色区分阶段：
  | 阶段 | 涂屏位置 | 颜色值（RGBA8888） | 预期屏幕 |
  |---|---|---|---|
  | S1 | `_Start` 第一条指令之前 | `0xFF0000FF`（红） | 红 = **shim 已被执行到**（证伪"abl 根本没交棒"/加载地址错） |
  | S2 | `_CopyLoop` 结束后、`br x5` 之前 | `0xFF00FF00`（绿） | 绿 = **7 MiB memcpy 到 `0xCE000000` 未 fault**（排除 A1 的"写入不可访问"） |
  | S3 | 保留"不涂"，改为 `br` 后**若返回**则涂蓝 | `0xFFFF0000`（蓝） | 蓝 = UEFI 立刻返回/异常返回（说明 FD 入口不是 `b`/或 `br` 目标错） |
- 预期判读矩阵：
  - 屏幕**保持 Mi logo**（无色） ⇒ shim 未被执行到 ⇒ 问题在 abl→shim 交棒（加载/解压地址、header 兼容性），与 `UEFI_BASE` 无关。
  - **红、不绿** ⇒ 死在 memcpy（目的地址不可写 或 源被自己覆盖）⇒ `UEFI_BASE`/`UEFI_SIZE` 或源重叠问题是主因（此时才考虑 B 分支）。
  - **红+绿、不蓝、USB 空** ⇒ shim 全部成功、跳转成功，**UEFI 早期初始化挂** ⇒ 主因在 FD 侧（DTB 是 dipper 的！面板/UART/board-id 全错）或 FD 配置错误。
  - **绿+USB 枚举** ⇒ 全链路通。
- 构造与打包的具体做法（主机侧，不碰设备）：
  1. `pwsh`/`cp` 复制 `work/edk2/tools/BootShim/BootShim.S` → `work/8ud-baseline/experiments/BootShim.probe.S`（**不改原树**；用 `make -C ... UEFI_BASE=0xCE000000 UEFI_SIZE=0x00700000` 的同一命令行把 `BootShim.probe.elf` 编到实验目录）。
  2. 用 `gw`/`python3` 拼：`probe_shim(192+~48 B) + SDM845_UEFI.fd(7,340,032) + XNUP(72)`，`gzip -9`，再按 header v1（**page size 4096**、`os_version 17.0.0/2026-11`、`--base` 与现有镜像一致）打包，尾部 append equuleus 自己的 dtb。
  3. 真机步骤：`adb reboot fastboot`（或键combo）→ `fastboot flash boot <probe.img>` → 目视 10 秒内屏幕颜色 → 记录 → `fastboot flash boot <原始备份>` 回滚。
- **风险**：① 每次实验需一次 flash + 一次 hang（耗电、需按键进 fastboot 恢复；本次已证明可按字节恢复，见 `f1-boot-test-report.md` 顶部写入声明）；② 往 `0x9D400000` 涂屏若该地址实际未被 abl 映射/MMU 关闭，会 fault → **恰好由"无色"误判为"shim 未执行"**；因此建议 **S1 涂屏前先 `br` 到原 `_Start` 逻辑不变，只把涂屏作为"额外"动作**，并用 S1 涂屏的首 4 KB（单次 1 个 `stp`，几乎不可能 fault）作"最小版 S1"。
  ⇒ 更稳的 **V1'**：S1 只写 16 字节（一次 `stp`）到 `0x9D400004`（避开行首），即使 MDP 未在扫描也至少不改变可见画面；改用 **S1 = 写 1 个 16 字节到屏幕中心地址 `0x9D400000 + (1124*1080*4 + 540*4)`**，命中一行像素。风险低、成本相同。
- 备选的第二观测通道（无硬件改动）：**看是否重启**。若 shim 造成 abort 触发 SoC `PON`/`WDT` 复位，手机会重新出现 Mi logo 闪烁/振动；观察 2 分钟无重启 = CPU 在自旋而非异常复位。本任务已从 `f1` 时间线（`t+15..300` 三样全空、无重启记录）间接得到此结论。

### V2｜（若 V1 显示"红但不绿"才需要）：`UEFI_BASE` 候选值与代价
- **候选 `0xC0000000`**（`DXE Heap` 起点 `0xA0000000` 之上，留 32 MiB 空隙：`0xC0000000+0x00700000=0xC0700000`，与 `0xD0000000` 上界和 `0xA0000000` 下界都不撞）。**但必须同时**改 `configs/sdm845.conf:1` 的 `FD_BASE` **和** `PlatformMemoryMapLib.c:48-49`（把 `UEFI FD` 改到 `0xC0000000`、`DXE Heap` 改到 `0xA0000000+0x20000000`），否则 FD 内映射表与物理布局打架。**代价 = 1 次全量重建 + 1 次 flash + 一次 hang 风险**，且**没有任何证据支持现在就该做**（§Q3 的四条依据都指向"值本来是对的"）。
- **候选 `0xC8000000`**：同理，空间更紧（到 `0xD0000000` 只剩 128 MiB，够 7 MiB，但 DXE 堆被压到 0xA0000000..0xC8000000 = 640 MiB）。**不推荐**，无依据。

---

## 验证（本任务实际跑过的命令与输出）

| 命令 | 结果 |
|---|---|
| `cat -n work/edk2/tools/BootShim/{BootShim.S,Makefile}` | 92 / 24 行全文；`UEFI_BASE` 仅在 `BootShim.S:40` 与 `Makefile:15/21` 出现，**Makefile 无默认值** |
| `grep -nE 'FD_BASE|FD_SIZE' work/edk2/build.sh work/edk2/configs/*.conf` | `build.sh:121/138`；`configs/sdm845.conf:1-2` = `0xCE000000` / `0x00700000`；另 13 个 SoC conf 同为 `0xCE000000` |
| `grep` 构建日志 `work/hackios/logs/g4b-build-20261201-153648.log` | `:710-713` 载入 `configs/sdm845.conf` → `FD_BASE=0xCE000000`；`:753-754` make 实参；`:1983` append `FdtBlob_compat/equuleus.dtb` |
| `python3` 解析 `BootShim.bin` | len=192；`0x48` 四字 = `0xCE000000`，`0x50` = `0x00700000`；`0x00`=`0x10000601`(adr x1)、`0x04`=`0x14000015`(b) |
| `python3 + zlib` 解 `boot-equuleus.img` kernel 段（偏移 2048） | 解压 7,340,296 B；`d[:192] == BootShim.bin` = **True**；`base=0xce000000 size=0x700000`；`d[192:192+7340032] == SDM845_UEFI.fd` = **True**；随后 `XNUP@\0\0\0usb` 占位 |
| `unpack_bootimg --boot_img work/runs/g6-a-conservative/boot-equuleus.img` | header v1 / page 2048 / kernel 6,563,133 / kernel_addr `0x10000000` / ramdisk 1 B |
| `xxd -l 96` FD | `0x00: 9404 0014`（`b #0x1250`）；`0x20`=`0x00700000`；`0x28`=`_FVH` |
| `xxd -s 0x1250 -l 32` FD | 真实 AArch64 指令（PrePi 入口），非数据 |
| `strings -n6 FdtBlob_compat/equuleus.dtb \| head -3` | **`Xiaomi Technologies, Inc. Dipper new P1 v2.1 cn`** |
| `sha256sum FdtBlob_compat/{dipper,equuleus}.dtb /tmp/appended.dtb` | 三者同为 `54dac879…0fc47f`（均 494,189 B） |
| `grep -nE 'reg = <0 0x(a\|b\|c\|d)[0-9a-f]{6}' sdm845.dtsi equuleus-p0.dtsi` | 无输出 ⇒ 无 `≥0xA0000000` 的保留区 |
| `grep -nE 'hyp_region\|xbl_region' sdm845.dtsi` | `:509` `0x85700000+0x600000`、`:514` `0x85d00000+0x200000` |
| `grep -niE 'Warning\|AVB' work/8ud-baseline/d1-flashd.log` | 零命中 |
| `xxd work/packages/xnuloader-usb.bin` | 72 B；magic `XNUP`、偏移 4 = `0x40`(64) ⇒ `BootShim.S:66-68` 算出 80 B，**不会误拷 32 MiB** |

## UNKNOWN（明确列出搜了什么、为什么不知道）
1. **abl 把 boot.img 解压到哪个物理地址（shim 的 memcpy 源地址）**。搜了：`PlatformMemoryMapLib.c` 全表、`sdm845.dtsi`/`equuleus-p0.dtsi` 全树、`work/8ud-baseline/` 全部既有报告（含 `loader-dipper-string-analysis.md`）；这些都没有 abl 的 load-addr 常量。要确定必须反汇编设备 aboot/abl 或做 Q5 实验（本任务禁止 adb/fastboot，且设备正在使用）。
2. **abl 是否校验 `page_size` / `os_version` / AVB footer**。搜了 `f1-boot-test-report.md` 与 `d1-flashd.log`，只有"写阶段无 warning"这一事实；引导阶段是否拒绝无法从主机侧静态判定。
3. **dipper-xnu 仓库对 `0xCE000000` 的官方解释**：该 repo 全树（排除 patch）零命中（§Q1.4），故只能以 `PlatformMemoryMapLib.c` 作为"约定"的第一手证据。
4. **`0xCE000000` 处内存是否被 abl 的 MMU 映射且可写**：主机侧不可知；Q5-V1 的 S2 信标是唯一静态可达的间接验证。