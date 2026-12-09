# G5：XNU 内核构建报告（equuleus / Mi 8 UD）

时间：2026-12-01 15:56 → 16:03（约 7 分钟，24 核）｜纯主机，**未使用 adb/fastboot**，未装任何系统包

结论：**内核构建成功**，零编译错误，产出 ARM64 Mach-O 内核
`work/hackios/xnu-src/xnu-8796.121.2/BUILD/obj/DEVELOPMENT_ARM64_BCM2837/mach.development.bcm2837`。

---

## 1. 工具链解包

| 目录 | 大小 | 内容 |
|---|---|---|
| `work/ios-download/toolchain/linux` | 588 MB | `bin/` 93 M（`clang` 11.1.0、cctools `ld` ld64-609、`libtool`、`dsymutil`）、`lib/` 452 M、`include/` 43 M、`libexec/` 1.7 M |
| `work/ios-download/sdks/iPhoneOS16.5.sdk` | 222 MB | `usr/include` 齐全 |

- 解包命令：`tar -xJf work/ios-download/toolchain/iOSToolchain-x86_64.tar.xz -C work/ios-download/theos/`（2.3 s），随后把 `theos/linux`、`theos/sdks` 归位成
  `work/ios-download/toolchain/linux` 与 `work/ios-download/sdks`（**`THEOS` 因此 = `work/ios-download`**，正好满足 `xnu-deps/setup.sh` 的 `$THEOS/toolchain/linux/iphone/bin/ld` 与 `$THEOS/sdks/iPhoneOS16.5.sdk` 两个断言）。
- 实测：`toolchain/linux/iphone/bin/clang --version` → `clang version 11.1.0`（rc=0，Linux 上可执行）；
  `toolchain/linux/iphone/bin/ld -v` → `ld64-609`，configured to support `arm64`（rc=0）。

## 2. 构建入口与真实依赖

入口：参考仓库 `tools/build/build-kernel.sh` → `work/hackios/xnu-build.sh` → `make ... build`。
本机实际执行的（等价、更小暴露面）：

```
export THEOS=<WORKSPACE>/work/ios-download
export XNU_CLANG_DIR=<PB>/clang/host/linux-x86/clang-r596125/bin
PATH=$XNU_CLANG_DIR:$PATH  bash xnu-build.sh -j24 build SOURCE_DIR=$PWD/xnu-src/xnu-8796.121.2
```

`xnu-build.sh` 固定传给 make 的关键参数：`SDKROOT=iphoneos ARCH_CONFIGS=ARM64 MACHINE_CONFIGS=BCM2837 KERNEL_CONFIGS=DEVELOPMENT BUILD_WERROR=0 BUILD_LTO=0 DO_CTFMERGE=0 CC=xnu-clang CXX=xnu-clang++ CROSS=...`（`CC` 由 wrapper 注入 Apple target）。**没有 `XNU_BOARD`/`ARM64_BOARD_CONFIG` 之类的额外"主板级"变量**；板级参数只以 `MACHINE_CONFIGS=BCM2837` 的形式进入，最终变成 `-DARM64_BOARD_CONFIG_BCM2837`（`xnu-deps/setup.sh:stage2` 里的 `libfirehose`/`libpthread_kext` 也显式用同一个宏）。8UD 参数不是靠 build 变量注入，而是靠源码里的 `redwood_*` 驱动 + 6 个 darwin 常量 + loader 注入的设备树，所以内核构建本身无需 8UD 专属 flag。

### 2.1 额外主机工具需求（明确回答）

| 工具 | 是否需要 | 来源 |
|---|---|---|
| `clang`/`clang++`（host） | **需要**（编译 SETUP 主机工具 + 作为 xnu-clang 的 driver） | `rom/evolution-17/prebuilts/clang/host/linux-x86/clang-r596125/bin`（Android clang 22.0.2） |
| cctools `ld`（ld64） | **需要** | theos toolchain（已解包） |
| `mig` / `migcom` | **需要** | `xnu-deps/setup.sh --stage1` 现场编译（`mm_bootstrap_cmds`） |
| `unifdef` / `tcsh`(`csh`) | **需要** | stage1 现场编译 |
| `libtool`、`nm`、`otool`、`strip`、`lipo`、`nmedit`、`ctf_insert`、`codesign_allocate`、`install_name_tool` | **需要** | theos（stage1 建软链到 `xnu-deps/host/bin`） |
| `dsymutil` | **需要**（`DSYMUTIL` 由 `xcrun -find dsymutil` 解析，缺失则 dSYM 规则 `error 127`） | theos 里有，但 `setup.sh` 的 link 列表**没有**它 → 见 §3.1 |
| `flex`/`bison`/`m4`/`perl`/`python3`/`make`/`autoconf`/`automake` | **需要** | 系统已有 |
| `nasm` / `iasl` / `dtc` / 交叉 binutils | **不需要** | — |
| `llvm-objdump`/`llvm-objcopy` | 仅验证用 | ROM prebuilts |

结论：**内核构建不需要 nasm/iasl/dtc，ROM prebuilts 足以补齐 clang/lld/llvm-* 缺口**；唯一 cctools 依赖（`ld`、`libtool`、`dsymutil`）由本次解包的 iOS toolchain 提供。

## 3. xnu-deps 准备（两段，均已跑通）

- `--stage1`（15:57，约 2 分钟）：fetch `AvailabilityVersions` / `libdispatch` / `libpthread` / `mm_bootstrap_cmds` / `tcsh` / `unifdef` → 编译 `mig`+`migcom`、`unifdef`、`tcsh`、`unzbm`；下载 `MacOSX13.3.sdk` **只取 `Kernel.framework` 的 DriverKit 头**（替代 Apple 闭源 `iig`）；把 theos 的 cctools 软链进 `xnu-deps/host/bin`；用 `cp -rs` 生成 `xnu-deps/sdk/iPhoneOS16.5.xnu.sdk`（SDK 软链 + `usr/local` 补充）。
- `--stage2`（15:59）：`xnu-build.sh exporthdrs` 导出内核头 → 编译 `libfirehose_kernel.a`、`libpthread_kext.a`。

### 3.1 两处主机侧桥接（都只动 wrapper/软链，**未改内核源码**）

1. **`/usr/bin/clang` 不存在**（系统无 clang，且无 root/禁装包）。`xnu-deps/host/bin/xnu-clang:18` 原本硬编码 `exec /usr/bin/$drv`；
   改为 `exec "${XNU_CLANG_DIR:-/usr/bin}/$drv"`（默认行为不变），把 driver 指向 Android clang 22.0.2。
   wrapper 保留原有语义：强制 `-target arm64-apple-ios16.5`、`--ld-path=xnu-deps/host/bin/ld64`、
   强制包含 `xnu-deps/hostinc/xnu_clang_compat.h`（补 `__builtin_xnu_type_signature` 等 Apple-only 内建），并丢弃 Apple 专用 flag。
2. **`dsymutil` 未在 `setup.sh` 的软链清单里** → 首次构建在 `MakeInc.kernel:131` 报 `error 127`（命令变成 `--minimize ...`）。
   补 `ln -sfn $THEOS/toolchain/linux/iphone/bin/dsymutil work/hackios/xnu-deps/host/bin/dsymutil` 后重跑即通过。

## 4. 构建过程与证据

| 分段 | 日志 | 结果 |
|---|---|---|
| stage1 | `work/hackios/logs/g5-kernel-20261201-155618-stage1.log` | `setup: stage 1 done` |
| stage2 | `work/hackios/logs/g5-kernel-20261201-155618-stage2.log` | `setup: stage 2 done; now: ./xnu-build.sh -j24 -k` |
| build #1 | `work/hackios/logs/g5-kernel-20261201-155618-build.log` | 编译+链接全过，**仅 dSYM 步骤** `error 127`（dsymutil 缺失） |
| build #2 | `work/hackios/logs/g5-kernel-20261201-155618-build2.log` | **成功**：525 行，`grep -c "error:"` = **0** |

成功尾部原文（build2）：
```
       STRIP mach.development.bcm2837
[cctools-port]: generating fake signature for '.../mach.development.bcm2837'
built kernel at .../BUILD/obj/DEVELOPMENT_ARM64_BCM2837//mach.development.bcm2837
```
> 附注：外层 `Command exited with code 1` 来自我那条“`ls *.a` + `grep -c error:`”验证命令（`*.a` 不存在、grep 零命中），**不是 make 的退出码**；make 的末尾是 `built kernel at`。

耗时：从解包到产物 ≈ 7 分钟（24 核；首次 `build` 包含全量编译，第二次仅 dSYM+strip 增量 ≈ 2 分钟）。

## 5. 产物

| 文件 | 大小 | sha256 | 类型 |
|---|---|---|---|
| `.../DEVELOPMENT_ARM64_BCM2837/mach.development.bcm2837` | 15,713,184 B | `cbef0d080de692c81c4f6b98c15d9998edbf1ccdeb70988ffb4741350fbfb60e` | Mach-O 64-bit arm64 executable, flags:`<NOUNDEFS|PIE>` |
| `.../mach.development.bcm2837.unstripped` | 19,632,912 B | `603d3a220f3258917a3db5def184f70714b82262e2eb5a19762cff981cd3c675` | Mach-O 64-bit arm64 |
| `.../mach.development.bcm2837.dSYM` | 63 MB | — | DWARF 调试包 |

Mach-O 头实测：`magic 0xfeedfacf, cputype 16777228 (CPU_TYPE_ARM64), filetype 2 (MH_EXECUTE), ncmds 25`。

## 6. 常量验证（源码 + 反汇编双重）

源码（`work/hackios/xnu-src/xnu-8796.121.2/bsd/dev/redwood_ufs.c`）：
```
 81: #define UFS_DARWIN_FIRST   23746560ULL   /* equuleus unchanged (dipper: 23746560) */
 82: #define UFS_DARWIN_BLOCKS  6291451ULL    /* equuleus: 30038010-23746560+1 (dipper: 6291454) */
1524: } else if (ufs_page->part[i].start_lba != UFS_DARWIN_FIRST) {
1526: } else if (ufs_page->part[i].blocks != UFS_DARWIN_BLOCKS) {
1540: (UFS_DARWIN_BLOCKS - UFS_WRITE_FIRST) * 4096 >> 20);
```
反汇编证据（本次构建产出的 `BUILD/obj/.../bsd/DEVELOPMENT/redwood_ufs.o`，`llvm-objdump -d`，位于 `_redwood_ufs_init` 内）：
```
 954: 528b000b   mov  w11, #0x5800
 958: 72a02d4b   movk w11, #0x16a, lsl #16     ; w11 = 0x016a5800 = 23,746,560
 95c: eb0b015f   cmp  x10, x11                 ; x10 = [x8,#0x1b0] → part[i].start_lba
 960: 54fffc01   b.ne <"it does not begin where it did">
 970: 529fff6b   mov  w11, #0xfffb
 974: 72a00beb   movk w11, #0x5f, lsl #16      ; w11 = 0x005ffffb = 6,291,451
 978: eb0b015f   cmp  x10, x11                 ; x10 = [x8,#0x1a8] → part[i].blocks
 97c: 54fffb21   b.ne <"it is not the size it was">
```
即两个 equuleus 常量都进了内核镜像的代码路径。（`BLOCK_DARWIN_*` 四个常量属于 loader，已在 G4b 阶段于 `xnuloader/loader.c` 校验，不在内核里。）

## 7. 与 dipper 参考内核对比

参考仓库 `docs/validation/REPRODUCTION.md:49` 的 dipper 内核 sha256 = `01bc508afdb937cc67512c5ff9915e7b6228d0917eb7303480217b92ee656ca0`。
本内核 = `cbef0d08…`，**不同且属预期**：唯一有意的参数差异是 `UFS_DARWIN_BLOCKS` 6291451（equuleus：30038010-23746560+1）vs dipper 6291454（30038010-23746560+4 的历史值），并叠加了本地树状态/编译时间戳差异。非构建异常。

## 8. 关于 `BCM2837` 这个配置名

`DEVELOPMENT_ARM64_BCM2837` / `MACHINE_CONFIGS=BCM2837` / `-DARM64_BOARD_CONFIG_BCM2837` 是**从参考板继承的构建配置名**（`config/MASTER.arm64.bcm2837`、`pexpert/pexpert/arm64/BCM2837.h`），
HackiOS 用它承载"非 Apple SoC 的通用 arm64 板级配置"，`redwood_*` 驱动与 `redwood_ufs.c` 都以它为编译门。
它**不是机型名，与 equuleus/小米 8 的硬件标识无关**；设备身份只由 loader 注入的设备树 `/arm-io/device_type == "dipper"` 与 UEFI 身份 PCD 决定。

## 9. 已知风险 / 下一步

1. **只做了主机编译通过，未上机验证**（本任务禁止 adb/fastboot）。内核能否在 equuleus 上跑通仍需等 darwin.img 写入后由用户实测。
2. **未编 wifi 驱动对象**：`xnu-deps/build/ath10k|ath11k` 不存在，`xnu-build.sh` 以 `REDWOOD_OBJECTS=` 空值链接 —— 即本次内核**不含** ath10k/ath11k 驱动。若需要，先跑 `tools/mk-ath10k.sh` 再增量重跑本构建（约 2 分钟）。
3. 两处主机侧桥接需保留：`XNU_CLANG_DIR` 环境变量（或 `/usr/bin/clang` 存在）+ `xnu-deps/host/bin/dsymutil` 软链。二者都是本地未提交改动，重跑 `prepare.py` 会被覆盖，需重放。
4. Android clang 22.0.2 比 Apple 的 clang 14 新：本次 `BUILD_WERROR=0` 且零 `error:`，但 `-k`/`all` 目标在平台导出符号与 LLDB python 步骤上仍可能非零（参考文档已注明，host 链接成功不等于上机可启动）。
5. 产物尚未嵌入 loader/UEFI 与 darwin.img —— 属于后续打包任务。