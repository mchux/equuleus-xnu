# G4b 阶段 1 报告：hackios 源码树 + dipper patch + equuleus 常量

时间：2026-12-01 15:05 (+08:00) ｜ 只做主机操作，**全程未执行任何 adb / fastboot**，设备未受影响

## 1. 结论速览

| 项 | 结果 |
|---|---|
| 源码树 | `work/hackios`（合并树，xnu 在 `xnu-src/xnu-8796.121.2`）+ `work/userland`、`work/edk2`、`work/unixnu` |
| 上游 commit 核对 | **5/5 一致**（hackios `8e61187`、userland `906425b`、xnu `c54f35c`、edk2-sdm845 `e1952621`、unixnu `97de9e7`） |
| patch | **6/6 应用成功**（`prepare.py` 退出码 0 + 6 个 `git apply --check -R` 全部 OK） |
| 常量 | 4 个 BLOCK_DARWIN_* + 2 个 UFS_DARWIN_* 已落位；**实际变更 3 个数值**（LAST、BLOCKS、UNIQ），FIRST/TYPE 原本已正确 |
| `DARWIN_UNIQ` | `3cdc8b69-b6e7-4b79-af24-872059ea940b` |
| 改动的源文件 | **2 个**：`work/hackios/xnuloader/loader.c`、`work/hackios/xnu-src/xnu-8796.121.2/bsd/dev/redwood_ufs.c` |
| 构建 | **未做**（blocked_waiting_toolchain，见 §5） |
| 33 个 `dipper` 默认值在 equuleus 上是否生效 | **会生效（true）**，见 §4 |

## 2. 执行记录（命令 → 退出码 / 关键输出）

| # | 命令 | 退出码 | 关键输出 |
|---|---|---|---|
| 1 | `LC_ALL=C sha256sum -c SHA256SUMS`（参考仓库 dipper-xnu，HEAD `5fcd752`） | 0 | 0 行失败（`FAILED_LINES=0`） |
| 2 | `python3 -B tools/prepare/prepare.py --prepare --dest .../work/g4b-stage` | **0** | `Sources prepared and hashes checked. No build or device operation was performed.`（日志 `work/g4b-prepare.log`，14165 B） |
| 3 | 逐目录 `git rev-parse HEAD` | 0 | 5 个组件全部等于锁定 commit（见 §3） |
| 4 | `git -C <target> apply --check -R patches/<p>.patch` ×6 | 0 | 6× `REVERSE-CHECK-OK` → 工作区即 patch 后状态 |
| 5 | `rg -n 'BLOCK_DARWIN_(TYPE\|UNIQ\|FIRST\|LAST)' work/hackios/xnuloader/loader.c` | 0 | 1567–1570 行 4 个 `#define`（原文见 `EQUULEUS-PARAMS.md` §3.1） |
| 6 | `rg -n 'UFS_DARWIN_(FIRST\|BLOCKS)' -g redwood_ufs.c work/hackios` | 0 | 上游 overlay 副本 `xnu/files/...:79-80` = upstream 手机值 `25374720 / 5242875`；**生效副本** `xnu-src/.../redwood_ufs.c:80-81` = dipper 值 `23746560 / 6291454` |
| 7 | `python3 -c 'import uuid;print(uuid.uuid4())'` | 0 | `3cdc8b69-b6e7-4b79-af24-872059ea940b` |
| 8 | 一致性校验（python，读源码常量） | 0 | `loader FIRST=23746560 LAST=30038010 blocks=6291451`；`kernel FIRST=23746560 BLOCKS=6291451`；`first match: True blocks match: True`；`darwin size GiB: 24.0`；`UNIQ == uuid.bytes_le: True, zero: False`；`TYPE is APFS: True` |

## 3. 上游 commit 核对

见 `work/hackios/EQUULEUS-PARAMS.md` §1（含 URL、锁定 commit、实测 HEAD、子模块 gitlink）。全部一致，无 commit 不匹配、无浅克隆缺对象情形。

patch 顺序（`prepare.py` 实际执行序）：`xnu/redwood.patch`（hackios 自带，73 文件）→ `xnu-mi8`(60) → `hackios-kernel`(25) → `hackios-userland`(13) → `edk2-sdm845`(5) → `unixnu`(1) → `simpleinit`(1)。

## 4. 顺带核查（只读，G5 铺路）

**(a) `dipper` 字面量在 xnu 树里的文件名（10 个，未读行、未修改）**

```
bsd/dev/mi8_adreno.c          bsd/dev/mi8_audio_sink.c   bsd/dev/mi8_bt.c
bsd/dev/mi8_fts.c             bsd/dev/mi8_tas2557.c      bsd/dev/redwood_haptic.c
bsd/dev/redwood_torch.c       bsd/dev/redwood_ufs.c      osfmk/arm64/gic_v3_irq.c
pexpert/arm/pe_bootargs.c
```

**(b) `pe_bootargs.c` 的判断逻辑原文**（`work/hackios/xnu-src/xnu-8796.121.2/pexpert/arm/pe_bootargs.c:63-73`）

```c
void
PE_init_boot_defaults(void)
{
	DTEntry entry;
	const void *type;
	unsigned int size;

	/* The existing loader describes the physical platform here, while root
	 * compatible/model describe the iPhone identity expected by user space. */
	if (dipper_args_ready ||
	    SecureDTLookupEntry(NULL, "/arm-io", &entry) != kSuccess ||
	    SecureDTGetProperty(entry, "device_type", &type, &size) != kSuccess ||
	    size != sizeof("dipper") || memcmp(type, "dipper", sizeof("dipper")) != 0) {
		return;
	}
```

**(c) equuleus 上这 33 个默认值会不会生效：会（true）**

`/arm-io/device_type` 不是来自 edk2 的 DTB，而是 **loader 自己生成**的：

- `loader.c:3338-3339`：`dt_begin(&w, "arm-io"); dt_prop_str(&w, "device_type", plat->name);`
- `plat` 选择依据是**硬件特征**而非机型名（`loader.c:4301-4310`）：GOP `fb_base == 0x9D400000` 或 Kryo MIDR part `0x802/0x803` → `PLAT = &platform_dipper`
- `0x9D400000` 来自 edk2 `Silicon/Qualcomm/sdm845/sdm845.dsc` 的 `PcdMipiFrameBufferAddress`（实测该行存在），与 `platform_dipper.fb_base` 相同；equuleus 同为 SDM845 + Kryo 385（同一 UEFI 平台/同一 dsc）
- ⇒ loader 输出 `device_type = "dipper"` ⇒ `PE_init_boot_defaults()` 的 33 项默认值全部生效

**G5 含义**：bootargs 侧**不需要**为 equuleus 新增 33 项默认值表（省一大块工作量）；但反之，任何 dipper 专属的 loader 默认（`battery`/`torch`，`loader.c:2948,2950` 的 `PLAT==&platform_dipper`）在 equuleus 上也会照旧生效——这是"能跑"的前提，暂时视为正确。风险：若 G5 为 equuleus 单独改 `PcdMipiFrameBufferAddress` 或换 panel 导致 `fb_base` 变化，MIDR 匹配仍能兜底（同 Kryo），但如果两条都不命中，`PLAT` 会退回 `platform_qemu_virt`（`device_type="qemu-virt"`），33 默认值全部失效 + io_base 错。

## 5. 构建（条件执行 → 未执行，blocked_waiting_toolchain）

| 检查 | 实测 |
|---|---|
| `work/ios-download/toolchain/iOSToolchain-x86_64.tar.xz` | 存在，**86,163,280 B**，`sha256sum` = `a72a7a577e2fbe2838b6b5e9c72034fa7d114af96f0e1d4b016f18730ce4056e`（与 `INPUTS.md` 期望值一致） |
| 解包完成？ | **否**（目录下只有 2 个 `.tar.xz`，无 `linux/iphone/`）→ 且 `work/ios-download/` 归 T6 在写，本阶段不向其写入 |
| 主机工具链 | `clang`、`lld-link`、`iasl`、`nasm`、`aarch64-linux-gnu-gcc`、`dtc` **均缺失**（`command -v` 全部无输出）；`git/python3/make/curl/xz/flex/bison/m4/perl/rsync/bc/ninja/7z/rg` 存在 |
| 结论 | `bash tools/build/build-loader-uefi.sh` 现在必然失败（`xnuloader/build.sh` 需 clang；edk2 `build.sh` 需 iasl/nasm/aarch64-gcc）→ **未跑**，按要求也未下载、未等待 |

另：`build-loader-uefi.sh` 里 `ROOT="$(dirname $0)/../.."`、`W="$ROOT/work"`，即**构建要求 `work/` 位于 dipper-xnu 参考仓库根下**。当前源码树在 `<WORKSPACE>/work`（不在参考仓库内）。G5 构建前二选一：把参考仓库 clone/复制到 `work/` 的父级、或在参考仓库根建 `work -> <WORKSPACE>/work` 符号链接（脚本按 `$ROOT/work/hackios`、`$ROOT/work/edk2`、`$ROOT/work/unixnu` 取用，现布局已满足）。

**未执行**：`build-kernel.sh`、`build-userland.sh`（按要求需另行授权）。

## 6. 落盘清单

| 路径 | 内容 |
|---|---|
| `work/hackios/EQUULEUS-PARAMS.md` | 6 常量 dipper/equuleus 对照、UUID 生成记录、字节序推导、上游 commit 核对、6 patch 顺序与目标、未改动项清单 |
| `work/hackios/equuleus-params.diff` | 199 KB：SECTION 0 = **仅 equuleus 常量改动**（基线 = prepare 后即刻状态，可复用重打，含 `redwood_ufs.c`）；SECTION 1/2 = 两仓库 `git status --short`；SECTION 3/4 = 两仓库 `git diff`（**注意**：`bsd/dev/redwood_ufs.c` 在 xnu 仓库内是 `redwood.patch` 新增的**未跟踪文件**，因此不进入 `git diff`，其改动只在 SECTION 0） |
| `work/hackios/patch-apply.log` | 6 patch 的 `-R` 反查结果、prepare.py 命令/退出码、patch 文件计数、gitignore 说明、最终目录布局 |
| `work/g4b-prepare.log` | `prepare.py --prepare` 完整日志（含每个 repo 的 fetch/checkout） |
| `work/8ud-baseline/g4b-report.md` | 本报告 |

## 7. 下一步 / 风险

1. **重跑 `prepare.py` 会覆盖 equuleus 常量**：`xnu-mi8.patch` 里 redwood_ufs.c 的 hunk 写的是 dipper 值（`xnu/files/` 的 overlay 副本仍是 upstream 手机值，未改）。重建树后必须重放 `equuleus-params.diff` SECTION 0（2 个 hunk）。建议 G5 把这两个补丁做成独立 patch 文件。
2. **`BLOCK_DARWIN_UNIQ` 必须与 G5 实际写入 GPT 的 `darwin` 条目 `unique_guid` 逐字节一致**（`loader.c` 同时比对 TYPE + UNIQ + 起止 LBA + `blocks == LAST-FIRST+1` + block_size 4096 + unit==0）。若 G5 用另一个 UUID 生成 GPT，这里要同步改。
3. **device 上 `darwin` 分区尚未创建**（G2 只缩了 userdata 到 `393216..23746559`）；本阶段的常量对应 `darwin = 23746560..30038010`。
4. **构建链未验证**：主机缺 6 个构建依赖 + 工具链未解包 → 首次 `build-loader-uefi.sh` 前需先装 `clang/lld/iasl/nasm/gcc-aarch64-linux-gnu/device-tree-compiler`，并解包 `THEOS` 工具链；内核重建需另行授权（`build-kernel.sh` 未跑，XNU 常量改动只在源码层，尚未编译验证）。
5. `work/hackios` 内新增 4 个交付文件在 `/*` 白名单 gitignore 之外（`EQUULEUS-PARAMS.md`、`equuleus-params.diff`、`patch-apply.log` → 落在根目录，会被忽略；`work/g4b-prepare.log` 在 hackios 之外）。未做任何 `git commit`。回滚：`loader.c` 是已跟踪文件（`git -C work/hackios checkout -- xnuloader/loader.c`）；**`bsd/dev/redwood_ufs.c` 未被 git 跟踪**（redwood.patch 新增），回滚需按 `equuleus-params.diff` SECTION 0 反向打 1 个 hunk（或从 `work/hackios/xnu/files/bsd/dev/redwood_ufs.c` 重放 `xnu-mi8.patch` 的该文件 hunk）。