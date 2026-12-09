# DDD1 — `0x17FE00000` warm-reset magic 地址在 equuleus（8UD）上的安全性

**任务性质**：纯主机只读静态分析。**未使用 adb / fastboot**，设备全程未被触碰。
**结论摘要**：**C. 无法静态判断（undetermined）**。静态证据足以**排除「被 reserved-memory 占用」**，
但**不足以证明「热重启后保留」**——而后者才是这条链的唯一真实前提。详见 Q5。

---

## 证据基线（本任务实际执行的命令）

| 步骤 | 命令 | 退出码 / 结果 |
|---|---|---|
| 反解真实 DT | `rom/evolution-17/prebuilts/kernel-build-tools/linux-x86/bin/dtc -I dtb -O dts work/8ud-baseline/equuleus-real.dtb -o /tmp/eq.dts` | `0`，`/tmp/eq.dts` 734,698 B / 25,238 行 |
| 地址检索 | `rg -n '17FE00000|0x17fe|0x17FE|17fe0' work/8ud-baseline/` | 仅命中 `bbb1-bootmenu-design.md`（设计文档，非实测） |
| 内核/loader 检索 | `rg -n '0x17FE|0x17fe|17FE00000|0x17ffe' xnuloader/ xnu-src/xnu-8796.121.2` | 退出码 `1`（**零命中**） |
| 实测保留区 | `work/8ud-baseline/raw/20261201T135720_dt_reserved_regs.txt`、`..._135716_dt_reserved_chosen.txt` | 6 条实测 reg + 24 个节点名 |

**引用约定**：`/tmp/eq.dts:NNNN` 指本任务从 `work/8ud-baseline/equuleus-real.dtb` 重新反解出的 DTS 行号
（该 dtb 是从设备 `/proc/device-tree` 回编的真实 DT，非 dipper 副本；dipper 副本另有文件
`equuleus.dtb.bak-dipper-copy`，本任务已确认二者不同：dipper 副本的 `/memory` 是 `reg = <0 0 0 0>` 占位，
见 `/tmp/dipper.dts:25730-25732`）。

---

## Q1. `0x17FE00000` 在我们已采集的实机数据里是什么

### Q1.1 实测数据里有它吗
**没有。** `rg` 在 `work/8ud-baseline/` 下只命中 3 处，全部在 `bbb1-bootmenu-design.md`
（`:134`、`:140`、`:147`、`:296`、`:383`），那是**上游 dipper 方案的转述**，不是 8UD 实测。

### Q1.2 `facts.md` §D.7 有没有它附近的内容
**没有。** §D.7（`work/8ud-baseline/facts.md:202-211`）列的 6 条实测区**最高到 `0xb0000000`**
（ramoops，2.75 GiB），与 `0x17FE00000`（5.998 GiB）相距 **3.24 GiB**。§D.7 自己已注明
「（完整清单）还有 camera/gpu/…/xbl/cont_splash/secure_display | 见 raw」——本任务把这份完整清单补齐了（见 Q2.1）。

### Q1.3 现有实测的全部 reserved-memory 区间
见 Q2.1 的完整表（19 条固定 reg + 6 条动态池，逐条判覆盖）。**结论：无一条覆盖 `0x17FE00000`。**

---

## Q2. 从设备 DTS 反查这块内存

### Q2.1 `reserved-memory` 完整清单（`/tmp/eq.dts:24624-24806`，共 25 个节点）

判覆盖口径：`[addr, addr+size)` 与 `[0x17FE00000, 0x17FE00100)` 是否相交。

| # | 节点 | 地址 | 大小 | 覆盖 `0x17FE00000` | 属性 |
|---|---|---|---|---|---|
| 1 | `hyp_region@85700000` | 0x85700000 | 0x00600000 (6 MiB) | **否** | `no-map` |
| 2 | `xbl_region@85e00000` | **0x85d00000** ⚠ | 0x00200000 (2 MiB) | **否** | `no-map` |
| 3 | `removed_region@85fc0000` | 0x85fc0000 | 0x04940000 (73 MiB) | **否** | `no-map` |
| 4 | `qseecom_region@0x8ab00000` | 0x8ab00000 | 0x01400000 (20 MiB) | **否** | `no-map`, shared-dma-pool |
| 5 | `camera_region@0x8bf00000` | 0x8bf00000 | 0x00500000 (5 MiB) | **否** | `no-map` |
| 6 | `ips_fw_region@0x8c400000` | 0x8c400000 | 0x00010000 (64 KiB) | **否** | `no-map` |
| 7 | `ipa_gsi_region@0x8c410000` | 0x8c410000 | 0x00005000 (20 KiB) | **否** | `no-map` |
| 8 | `gpu_region@0x8c415000` | 0x8c415000 | 0x00002000 (8 KiB) | **否** | `no-map` |
| 9 | `adsp_region@0x8c500000` | 0x8c500000 | 0x01e00000 (30 MiB) | **否** | `no-map` |
| 10 | `wlan_fw_region@0x8e300000` | 0x8e300000 | 0x00100000 (1 MiB) | **否** | `no-map` |
| 11 | `modem_region@0x8e400000` | 0x8e400000 | 0x07800000 (120 MiB) | **否** | `no-map` |
| 12 | `video_region@0x95c00000` | 0x95c00000 | 0x00500000 (5 MiB) | **否** | `no-map` |
| 13 | `cdsp_region@0x96100000` | 0x96100000 | 0x00800000 (8 MiB) | **否** | `no-map` |
| 14 | `mba_region@0x96900000` | 0x96900000 | 0x00200000 (2 MiB) | **否** | `no-map` |
| 15 | `slpi_region@0x96b00000` | 0x96b00000 | 0x01400000 (20 MiB) | **否** | `no-map` |
| 16 | `pil_spss_region@0x97f00000` | 0x97f00000 | 0x00100000 (1 MiB) | **否** | `no-map` |
| 17 | `cont_splash_region@9d400000` | 0x9d400000 | 0x02400000 (36 MiB) | **否** | 无 `no-map` |
| 18 | `ramdump_fb_region@af000000` | 0xaf000000 | 0x01000000 (16 MiB) | **否** | `no-map` |
| 19 | `ramoops@b0000000` | 0xb0000000 | 0x00400000 (4 MiB) | **否** | pstore |
| 20 | `linux,cma` | 动态 | 0x02000000 (32 MiB) | **否**（4 GiB 限制） | `reusable` |
| 21 | `adsp_region` | 动态 | 0x01000000 (16 MiB) | **否**（4 GiB 限制） | `reusable` |
| 22 | `qseecom_ta_region` | 动态 | 0x01000000 (16 MiB) | **否**（4 GiB 限制） | `reusable` |
| 23 | `secure_display_region` | 动态 | 0x05c00000 (92 MiB) | **否**（4 GiB 限制） | `reusable` |
| 24 | `mem_dump_region` | 动态 | 0x02400000 (36 MiB) | **理论上可以**（无 `alloc-ranges`，见下） | `reusable` |
| 25 | `secure_sp_region` | 动态 | 0x00800000 (8 MiB) | **否**（4 GiB 限制） | `reusable` |

**覆盖判定（静态固定区）：19 条固定区无一条覆盖 `0x17FE00000`（`ANY covers target = False`）。**
动态池：5/6 被 `alloc-ranges` 钉在 4 GiB 以下，结构上不可能覆盖；仅 `mem_dump_region` 无此限制。

**关键补充（比"没覆盖"更强的一条）**：6 条动态 `reusable` 池中有 **5 条**带
`alloc-ranges = <0x00 0x00 0x00 0xffffffff>`（`/tmp/eq.dts:24675` linux,cma、`24698` adsp_region、
`24707` qseecom_ta_region、`24751` secure_display_region、`24793` secure_sp_region），
即**分配范围被硬限制在 4 GiB 以下**。这 5 条**在结构上不可能**被分配到 `0x17FE00000`（5.998 GiB）——
不是"这次恰好没分到"，而是"永远分不到"。

**但第 6 条例外，必须记下**：`mem_dump_region`（`/tmp/eq.dts:24784-24789`，36 MiB，`reusable` + `shared-dma-pool`）
**没有** `alloc-ranges` ⇒ 分配范围不受 4 GiB 限制，**理论上可落在 `0x17FE00000`**。
它不改变 Q5 的判定，理由：这是 **Linux 内核在自身启动时**才 carve 的动态池，
而 `UEFI 写 magic → reset → ABL → shim 读` 这条链上 **Linux 根本没运行**，池不存在。
但它是一个**运行期**（Android 启动后）可能占用该地址的节点，故如实列出。

**最高的固定保留区末端 = `0xb0400000`（2.7539 GiB）**，与目标地址相距 **3322 MiB**。

### Q2.2 `/memory` 节点（总 RAM）
`/tmp/eq.dts:25233-25237`：

```dts
memory {
    device_type = "memory";
    ddr_device_type = <0x07>;
    reg = <0x00 0x80000000 0x00 0xc0000000    /* bank1 */
           0x01 0x40000000 0x00 0xbd4a0000>;  /* bank2 */
};
```

| bank | 起 | 止 | 大小 |
|---|---|---|---|
| bank1 | 0x0_80000000 | 0x1_40000000 | 0xc0000000 = 3.000 GiB |
| bank2 | 0x1_40000000 | 0x1_FD4A0000 | 0x0_bd4a0000 = 2.958 GiB |

- **总 RAM = 0xc0000000 + 0xbd4a0000 = 6,396,968,960 B = 6100 MiB = 5.9576 GiB**
- **RAM 顶端 = `0x1_FD4A0000`**
- bank1 末端 `0x1_40000000` 正好等于 bank2 起点 → **两个 bank 物理上连续**，`0x80000000`–`0x1FD4A0000`
  是一条无洞的连续区间。
- **`0x17FE00000` 落在 bank2 内**（`0x140000000 ≤ 0x17FE00000 < 0x1FD4A0000` → 是），
  距 RAM 顶端 **`0x7D6A0000` = 2006.62 MiB**（约 2 GiB）。

### Q2.3 地址的精确位置
`0x17FE00000` = 6,440,353,792 B = **5.9980 GiB**；`0x180000000` = 6 GiB；
**`0x180000000 − 0x17FE00000 = 0x200000 = 恰好 2.00 MiB`**。

即该地址 = **「6 GiB − 2 MiB」**。这个位置含义见 Q4。

---

## Q3. 从内核源码 / loader 确认这块内存的用途

### Q3.1 直接命中：零
```
cd work/hackios/xnu-src/xnu-8796.121.2 && rg -n '0x17FE|0x17fe|17FE00000|0x17ffe' .   → exit 1（无命中）
cd work/hackios && rg -n '0x17FE|0x17fe|17FE00000|0x17ffe' xnuloader/                    → exit 1（无命中）
cd work/hackios && rg -n '0x17FE|0x17fe00000|17FE00000' .                                → exit 1（无命中）
```
**XNU 内核与 xnuloader 都不含这个字面量。** 该 magic 只存在于两个 UEFI 侧文件：
- `work/edk2/Platform/RenegadePkg/Application/Reboot2PayloadApp/Reboot2PayloadApp.c:20`（写）
- `work/edk2/tools/BootShim/BootShim.Dualboot.S:41-42`（读，`mov x4,#0x7FE00000` + `movk x4,#0x1,lsl#32`）

### Q3.2 但——它**在 XNU 的 kernel window 里**（重要，非字面命中但实质相关）
`work/hackios/xnuloader/loader.c:27`：
```c
#define MAX_MEM_SIZE  0x180000000ULL   /* 6 GB; the kernel's bootstrap page tables cover 8 */
```
`loader.c:2786-2800`：取 UEFI 内存图里**最大的 `EfiConventionalMemory` 块**作为 kernel window，
`win_base = 该块起点`，`win_size = min(块大小, MAX_MEM_SIZE)`，再 `allocate_pages(AllocateAddress, ...)` 整块认领。

8UD 上那个最大块是 `PlatformMemoryMapLib.c:54` 的 `Mem6G` 行：
`0xD0000000 + 0x12AE00000` → `0xD0000000 .. 0x1FAE00000`（4.67 GiB，**小于** 6 GiB 上限，故不被截断）。

**`0xD0000000 ≤ 0x17FE00000 < 0x1FAE00000` → 成立。**
⇒ **`0x17FE00000` 位于 XNU kernel window 内，是 iOS 运行期间的 kernel 自有 RAM**
（会写进 `boot_args.memSize`，见 `loader.c:3025-3028`）。

**这条不是"loader 用了这个地址"，而是"loader 把这块地址当成自己的常规 RAM"。** 后果见 Q5.3 的误判风险。

---

## Q4. 与 dipper 的内存布局对比

### Q4.1 dipper 上 `0x17FE00000` 落在什么位置
`0x180000000` = 6 GiB。UEFI 的 DDR 表（`work/edk2/Silicon/Qualcomm/sdm845/Library/PlatformMemoryMapLib/PlatformMemoryMapLib.c:56-57`）
把 **Mem8G 拆成两个 bank，切分点正是 `0x180000000`**：

```c
/* 8GiB Memory */
{"RAM Partition", 0xD0000000,  0x0B0000000, Mem8G, ...},   // :56  bank1: 0xD0000000..0x180000000
{"RAM Partition", 0x180000000, 0x0FC7A0000, Mem8G, ...},   // :57  bank2: 0x180000000..0x27C7A0000
```

⇒ 在 8 GB 机型上，`0x17FE00000` = **bank1 的最后 2 MiB**（紧贴 bank 边界下方）。
上游选这个地址的意图很可能是「**贴着 8 GB 机型 bank1 顶端、避开 bank 边界本身**」。

> ⚠ **证据等级声明**：我们**没有 dipper 的实测 RAM 总量**（dipper 实机本轮不可达，
> `diff-vs-dipper.md` 全文未记录其 RAM 容量）。上面是**基于 UEFI Mem8G 表的推断**，
> 不是实测。唯一实测的是「地址 = 6 GiB − 2 MiB」这个算术事实。

### Q4.2 8UD 的总 RAM
**6100 MiB = 5.9576 GiB**（Q2.2，实测 DTS）。8UD 是 **6 GB 机型**，不是 8 GB。

### Q4.3 布局是否相同 —— **不相同**
| 维度 | equuleus（8UD，实测） | dipper（参考） | 同否 |
|---|---|---|---|
| 总量 | **6 GB**（6100 MiB） | 8 GB（按 Mem8G 表推断，**未实测**） | **不同** |
| RAM 形态 | **连续无洞** 0x80000000–0x1FD4A0000 | 两 bank 在 `0x180000000` 切分 | **不同** |
| `0x180000000` 处 | **无任何边界**（DTS 无洞，连续 RAM 中间） | **bank1/bank2 边界** | **不同** |
| `removed_region@85fc0000` | 0x85fc0000 + 0x4940000 | 同（`diff-vs-dipper.md:7` 记「逐字节一致」） | **相同** |
| `ramdump_fb@af000000` | 0xaf000000 + 0x1000000 | 同（同上） | **相同** |
| `ramoops@b0000000` | 0xb0000000 + 0x400000 | 同（同上） | **相同** |
| qseecom / seecom | **`qseecom_region@0x8ab00000` 20 MiB** | **`seecom@0x86d00000` 60 MiB** | **不同**（`diff-vs-dipper.md:7` 判定「部分不一致」） |
| **高端（>4 GiB）** | Mem6G：`0xD0000000 + 0x12AE00000` | Mem8G：两段 | **不同** |

**回答「高端呢」：高端布局明确不同。** 低端保留区（`removed_region` / `ramdump_fb` / `ramoops`）
两机一致，但**高端 bank 划分完全不一样**——8UD 是 6 GB 连续单段，dipper 是 8 GB 在 6 GiB 处切开。

### Q4.4 但地址的"状态"两机相同（这是真正决定安全性的一点）
| | equuleus | dipper |
|---|---|---|
| 是否落在 reserved-memory 区 | **否** | **否** |
| 是否落在真实 RAM 内 | **是**（bank2） | 是（bank1） |
| UEFI 内存图里的类型 | **`EfiConventionalMemory`**（Mem6G 行） | **`EfiConventionalMemory`**（Mem8G bank1 行） |

⇒ **地址在两机上的「类别」完全一致：都是普通可分配 RAM，都不是保留区。**
差异只在于它**在 RAM 图里的相对位置**（8UD 在 RAM 中部；dipper 在 bank 边界下方），
而位置差异**本身不构成安全性差异**。

---

## Q5. 安全性判断 —— **C. 无法静态判断（undetermined）**

### Q5.1 静态能排除的（结论确定）
| 检查项 | 结论 | 依据 |
|---|---|---|
| 被 `reserved-memory` 覆盖？ | **否**（19 固定 + 6 动态，全部不覆盖） | Q2.1 |
| 被动态 `reusable` 池占用？ | **5/6 结构上不可能**（`alloc-ranges` 限 4 GiB 以下）；`mem_dump_region` 无此限制，但仅在 Linux 运行期 carve，与本链路无关 | `/tmp/eq.dts:24675` 等 5 处；例外见 Q2.1 |
| 在真实 RAM 内？ | **是**（bank2，距顶端 2006 MiB） | Q2.2 |
| UEFI 内存图里是保留类型？ | **否**，是 `EfiConventionalMemory` | `PlatformMemoryMapLib.c:54` |
| loader / 内核硬编码占用？ | **否**（零字面命中） | Q3.1 |
| 是 UEFI 自用区（DXE Heap / FV / Stack）？ | **否**（那些都在 `0xA0000000`–`0xD0000000` 与 `0xCE000000`） | `PlatformMemoryMapLib.c:48-49` |

⇒ **「被占用 / 与保留区冲突」这一半的怀疑可以彻底排除。上游警告里 "reserved-memory analysis" 这一项：通过。**

### Q5.2 静态**不能**排除的：热重启保留性
这是唯一的真实风险，且**无法静态定论**。链条如下：

**(a) `EfiResetWarm` 在 8UD 上很可能退化成 cold reset。**
`work/edk2/Silicon/Qualcomm/QcomPkg/QcomCommonDsc.inc:240` 把 `ResetSystemLib` 绑到
`ArmSmcPsciResetSystemLib`。其 `ResetWarm()`（`Common/edk2/ArmPkg/Library/ArmSmcPsciResetSystemLib/ArmSmcPsciResetSystemLib.c:45-68`）：

```c
Arg1 = ARM_SMC_ID_PSCI_SYSTEM_RESET2_AARCH64;          // 0xC4000012
Ret  = ArmCallSmc0 (ARM_SMC_ID_PSCI_FEATURES, &Arg1, ...);
if (Ret == ARM_SMC_PSCI_RET_SUCCESS) { ArmCallSmc0 (Arg1, ...); }   // 真 warm
else { ResetCold (); }                                  // 退化为 PSCI SYSTEM_RESET
```

`SYSTEM_RESET2` 是 **PSCI v1.1 才引入**的（ARM DEN 0022D；Linux `drivers/firmware/psci/psci.c`
亦按 `psci_system_reset2_supported` 分支处理）。而 **8UD 的真实 DT 声明
`compatible = "arm,psci-1.0"`**（`/tmp/eq.dts:24807-24810`）。
⇒ 若 XBL/hyp 的 PSCI 实现确为 1.0，则 `PSCI_FEATURES(0xC4000012)` 返回 NOT_SUPPORTED，
**`EfiResetWarm` 实际发出的是 PSCI `SYSTEM_RESET`(0x84000009)**，即与 cold reset 同一条 SMC。
**"warm reset 不重新初始化 DRAM"这个理论前提在 8UD 上很可能不成立。**

**(b) 但「PSCI SYSTEM_RESET 之后 DRAM 内容仍在」有设备自身的强旁证。**
`ramoops@b0000000`（`/tmp/eq.dts:24739-24747`，4 MiB，`record-size=0x40000`、`pmsg-size=0x200000`）
是 **pstore/ramoops** —— 它的**唯一设计目的**就是在重启后仍然读到上一次的内核日志。
它位于 **普通 RAM（`0xb0000000`，无 `no-map`、`EfiReservedMemoryType` 之外的普通 DDR）**，
而内核重启走的正是同一条 PSCI `SYSTEM_RESET`。
⇒ **设备厂商自己假定「PSCI SYSTEM_RESET 不擦 DRAM」**，且这在该机型上是量产功能。
这把 (a) 的悲观结论**显著削弱**：cold/warm 的命名差异在 Qualcomm 上主要体现在是否循环 PMIC 电源轨，
**不是 DDR 是否重训练**。

**(c) 仍无法排除的最后一环：XBL/ABL 在交棒前是否自己动过这块内存。**
链路是 `UEFI 写 → PSCI reset → XBL 起 → ABL 起 → 加载 boot.img → 跳 shim → shim 读`。
中间 XBL/ABL 全程在跑，它们的工作内存布局**不在 DTS 里，也不在 UEFI 的 DDR 表里**
（`uefi-base-investigation.md:158-170` 已就同一问题记录为 UNKNOWN）。
- 支持"不会碰"的论据：ABL 的工作区历史上都在低端（所有 19 条保留区都在 `≤ 0xb0400000`，
  且 UEFI 自用区在 `0xA0000000`–`0xD0000000`），`0x17FE00000` 在 5.998 GiB，远离一切已知活动区。
- 反对"不会碰"的论据：**我们手上没有 ABL/XBL 二进制可反汇编**（`abl_a`/`abl_b` = `sde32`/`sde33`，
  设备端为 root-0600；本任务禁 adb/fastboot，`work/8ud-baseline/backups/` 里也无 abl 镜像）。
  无法证明 ABL 不做 `memset` 或不做"清空可用 RAM"的卫生动作。

### Q5.3 额外发现的一个**独立的实际风险**（即使热重启保留成立）
因为 `0x17FE00000` 在 **XNU kernel window 内**（Q3.2），iOS 运行期间 XNU 会**自由写这 256 B**。
BootShim 的判据是「**128 个 16-bit 里任意一个 == `0x5241`**」（`BootShim.Dualboot.S:44-52`）。
⇒ 若 iOS 期间这里残留了恰好含 `0x5241` 的数据，**下一次冷/热启动可能被误判为「用户选了 Android」**。
单次误判概率约 `128/65536 ≈ 0.2%`，**不是可忽略量级**。
（shim 命中后会清零 256 B，`BootShim.Dualboot.S:77-88`，所以不会持续误判，但**首次误判无法自愈**。）

### Q5.4 判定
**C — undetermined。** 拆开表述：
- **reserved-memory 冲突**：**已排除**（这一半可以说"安全"）。
- **热重启保留**：**unknown**。既有支持（ramoops 的存在证明 DDR 跨 reset 存活），
  也有未排除项（ABL 行为不可见；PSCI 1.0 下 `EfiResetWarm` 退化为 `SYSTEM_RESET`）。
- **误判风险**：0.2% 量级，独立存在，与保留性无关。

**按任务要求三选一：C。不建议在未做 §Q5.5 实验前把它当作可靠通道上线。**

### Q5.5 若要把 C 变成 A/B，需要的最小实验（**需人类批准，本任务禁做**）
| # | 实验 | 判据 | 代价/风险 |
|---|---|---|---|
| E1 | 在 UEFI shell 或 Reboot2PayloadApp 里写 magic → `EfiResetWarm` → 在 **shim 之前**（如 ABL fastboot 模式读一次）或用第二个 EFI app 回读该地址 | 256 B 仍为 `0x5241` ⇒ 保留 | 需一次重启；不碰 iOS |
| E2 | 同上但改用 `EfiResetCold` | 对比 E1：若两者都保留 ⇒ PSCI 版本无关 | 同上 |
| E3 | 反汇编 `abl`（`sde33`/`abl_b`）搜 `LinuxLoader` / `boot_linux_from_mmc` 的 DDR 清零与 load-addr 常量 | 无对该区间的写 ⇒ 静态证明 | 需 root 或 recovery 读分区 |
| E4 | 长跑：连续 20 次写 magic + warm reset，统计 shim 命中率 | 20/20 ⇒ 保留性可信 | 20 次重启 |

---

## Q6. 替代方案

### Q6.1 方案对比

| 方案 | 机制 | 8UD 可行性证据 | 风险 | 推荐 |
|---|---|---|---|---|
| **A. `misc`（sda9）写 bootloader_message** | ABL 标准读 `misc` 判启动模式 | `misc` = `sda9`，start 8192 / size 8192 (512B) = **4 MiB**（`raw/20261201T135420_sgdisk_p_sda.txt` 无此行；实际见 `raw/20261201T135440_sysfs_sda_partitions.txt:10`：`sda9 9 8192 8192 PARTNAME=misc`，`facts.md:49` 折算 4 MiB）；`misc -> /dev/block/sda9`（`raw/20261201T135414_ls_by_name.txt:57`） | **ABL 对 `misc` 的具体解析行为在 8UD 上未验证**（无 abl 二进制）；且 `misc` 是**全局共享**的，写坏会影响 recovery/fastboot 判定 | ⭐⭐⭐ **首选（长期）** |
| **B. 复用 loader 已有的分区写通道（`logdump` = sda16）** | 该 loader **已经**有可用代码：`loader.c:265` `find_log_partition()` 按 GPT 分区名定位 + `loader.c:407` `bio->write_blocks(...)` + `flush_blocks` + 回读校验（`loader.c:426`） | **这是本机已实现并已在用的机制**（`loader.c:626`：equuleus 上 `no_log_write = 0`，即**默认就写 logdump**）。`logdump` = `sda16`，131072×512 = **64 MiB**（`raw/20261201T135440_sysfs_sda_partitions.txt:17`） | 需改 loader/shim 协议（shim 是裸汇编，**读 UFS 需要大量代码**，这是主要成本）；`logdump` 被 Android 的 logd 使用，需选偏移 | ⭐⭐⭐ **首选（近期，成本最低）** |
| **C. 换一个"更干净"的 RAM 地址** | 仍在 RAM 里，但选一个 XNU 不会写的位置 | 候选：`removed_region@85fc0000`（73 MiB `no-map`，内核永不触碰）。但它是 **ABL/AOP/TZ 的 "removed" 区**，语义上正是"被固件拿走的"，**ABL 极可能重用** → 比 `0x17FE00000` 更差 | 差 | ⭐ 不推荐 |
| **D. UEFI 自己的 `Reset Data` / `Info Blk` 区** | `PlatformMemoryMapLib.c:40,45`：`Reset Data` 0x9FFDD000+0x4000、`Info Blk` 0x9FFFF000+0x1000，均 `Reserv` | 名字暗示"跨 reset 保留"，**但这是 EDK2 通用表项名，不代表 8UD 的 ABL 真的保留它**；且它们 < 4 GiB，XNU 不会碰，但 ABL 是否会重用未知 | 未验证，且**证据等级低于 A/B** | ⭐⭐ 待验证 |
| **E. 维持 `0x17FE00000`** | 现状 | Q5.2 未定论 + Q5.3 的 0.2% 误判 | **不建议直接上线** | ⭐（仅在 E1–E4 通过后） |

### Q6.2 推荐路线
1. **近期（成本最低、证据最硬）→ 方案 B**：`xnuloader` 已有**经过实机使用的**分区读写路径
   （`find_log_partition` + `write_blocks` + `flush_blocks` + 回读校验）。把"启动模式标志"
   写进 `logdump`(sda16) 的一个固定偏移（如 offset 0 之后 64 KiB，避开 log 头），
   `Reboot2PayloadApp` 改为写该分区而不是写 RAM。
   **代价**：BootShim 是 192 B 裸汇编，让它读 UFS **不现实** → 需要把"读标志"从 shim 上移到
   **UEFI 早期**（`XnuLoaderDxe` 或一个极早的 DXE driver），由它决定是否 `LoadImage` Android。
   这实际是**架构改动**，不只是换地址——必须让人类确认是否接受。
2. **长期（标准、ABL 原生）→ 方案 A**：按 Android `bootloader_message` 规范写 `misc`(sda9)。
   但**必须先做 E3**（反汇编 abl 确认 8UD 的 ABL 确实解析 `misc`），否则是"按规范猜"。
3. **若坚持 RAM 方案**：先做 E1+E4（≥20 次），并**同时**修 Q5.3 的误判问题——
   把判据从「任意一个 word 命中」改成「**128 个 word 全部** 命中」（`Reboot2PayloadApp` 本来就写满 128 个，
   shim 却只要求命中 1 个），误判概率从 0.2% 降到 `(1/65536)^128 ≈ 0`。**这是一行汇编级的小改动，收益极大。**

---

## 附：本任务未做的事（防止误读）

- **未使用 adb / fastboot**，未接触设备（设备在跑 iOS）。
- **未做任何写操作**（无 flash、无分区写、无设备端写入）。
- **未取得 ABL/XBL 二进制**（`sde32/sde33`，root-0600），故 ABL 行为一律标 UNKNOWN。
- **未取得 dipper 实测 RAM 总量**，Q4.1 的 Mem8G 推断已显式标注为推断。
- `work/8ud-baseline/raw/` 下**没有** `/proc/iomem` 或 `/proc/meminfo` 采集（本任务 `ls | grep` 确认缺失），
  故 UEFI/内核视角的内存图**只能**由 DTS + UEFI 源码交叉推得，**不能**用 `/proc/iomem` 佐证。
