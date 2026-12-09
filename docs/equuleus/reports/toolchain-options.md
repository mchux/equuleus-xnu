# 可用老工具链调查 + 免补丁重编方案（纯主机只读）

调查时间：2026-12-02 ｜ 未改 BaseTools、未重编、未下载、未装包、未碰设备（无 adb/fastboot）
树基线：`work/edk2` @ e195262，edk2 子模块 `Common/edk2` @ e7aac7fc（**2023-01-27**）

---

## 0. 前置修正：所谓「三处补丁」实际只有 2 处是 BaseTools 代码

`git -C Common/edk2 status` 结果（实测）：

| # | 文件 | 类型 | 现状 |
|---|---|---|---|
| 1 | `-Wno-unused-but-set-variable` | **不是 BaseTools 补丁** —— 在 `Silicon/Qualcomm/QcomPkg/QcomCommonDsc.inc:18,20` 的 DSC `[BuildOptions]` 里（edk2 语法 `=` 为追加，不是替换） | 属平台配置，对产物无实质影响 |
| 2 | `BaseTools/Source/C/GenFw/Elf64Convert.c`（跳 `r_info==0`） | BaseTools 源码补丁 | **已应用**（M） |
| 3 | `BaseTools/Scripts/GccBase.lds`（`.init_array/.fini_array` 折进 `.text`） | BaseTools 脚本补丁 | **已应用**（M） |

**关键实测（决定方案可行性）**：`--emit-relocs` 产物中 `r_info==0`/`r_offset==0` 的伪重定位出现在 **65 个模块中的 52 个** 的 `.rela.text`/`.rela.data` 里：

```
1 EmbeddedPkg/MetronomeDxe     3 VirtualKeyboardDxe      12 SimpleTextInOutSerial
7903 src/main/SimpleInitMain   312 MdeModulePkg/Core/Dxe/DxeMain
4166 ShellPkg/.../Shell        238 DevicePathDxe          64 ArmCpuDxe ...
```
（均在 `.rela.text`/`.rela.data`，即 GenFw 真正遍历的 `SHF_ALLOC` 段；`.rela.debug_*` 里的上万条被 GenFw 忽略）
⇒ **只要链接器是 lld，补丁 2 就不是可选的** —— 上游 GenFw 会因符号索引 0 报 `ERROR 3000` 中止。

`.init_array` 的真实来源已定位到源码（不是编译器凭空生成）：

```
GPLDrivers/Library/SimpleInit/libs/json-c/json_object.c:168,175   constructor / destructor
GPLDrivers/Library/SimpleInit/src/filesystem/internal.c:149       destructor
```

**微实验（真实执行，/tmp/lt，未碰仓库）**用 lld 22 复刻 `GccBase.lds` 链接：
- 用**上游** `GccBase.lds` → 输出多出 2 个 `init_array/fini_array` 孤立段；用**补丁版** → 0 个。
⇒ 补丁 3 同样是「lld 时代」必需项，与 clang 前端无关。

---

## Q1. 本机 clang 版本（逐个实测）

| 路径（`rom/evolution-17/prebuilts/clang/host/linux-x86/<x>/bin`） | 版本 | `ld.lld` |
|---|---|---|
| `clang-3289846` | Android clang **3.8.275480** | ❌ 无（也没有 `llvm-ar`/`llvm-objcopy`，只有 llvm-as/dis/link） |
| `clang-r547379` | Android clang **20.0.0** | ✅ LLD 20.0.0 |
| `clang-r563880c` | Android clang **21.0.0** | ✅ LLD 21.0.0 |
| `clang-r584948` | Android clang **22.0.0** | ✅ LLD 22.0.0 |
| `clang-r584948b` | Android clang **22.0.1** | ✅ LLD 22.0.1 |
| `clang-r596125`（当前在用） | Android clang **22.0.2** | ✅ LLD 22.0.2 |
| **`work/ios-download/toolchain/linux/iphone/bin`**（theos/iOSToolchain，已解包） | **clang 11.1.0**（`clang`/`clang-11`，x86_64-linux，`ldd` 无缺失库） | ❌ 无 lld；`ld` 是 cctools **ld64（只出 Mach-O）**；**有** `llvm-ar`/`llvm-objcopy`/`llvm-nm`/`llvm-objdump` |

**最接近 `CLANG38`（期望 clang 8–12）的只有 `clang 11.1.0`**（iOSToolchain）。`clang 3.8` 虽然名字对得上 38，但无 `llvm-ar/objcopy`、且远早于本树（2023-01）的 tools_def。
实测能力（真实编译通过，`rc=0`）：
```
clang-11 --target=aarch64-linux-gnu -ffixed-x18 -mcmodel=small ... -c  →  ELF 64-bit ARM aarch64 ✓
clang-11 -flto -O3 ... →  ld.lld 22 链接成功（LLVM 11 bitcode 可被 LLD 22 的 LTO 读入）✓
```

## Q2. aarch64 交叉 gcc —— **不存在**

- `rom/evolution-17/prebuilts/gcc/linux-x86/aarch64/*`：**不存在**；全树 `find -name '*aarch64*gcc*'`：**0 命中**
- `work/host-bin/cross/aarch64-linux-gnu-gcc` 是**假货**：`#!/bin/sh … exec clang-r596125 --target=aarch64-linux-gnu "$@"`（其余同名工具是 llvm-ar/lld/llvm-objcopy 的符号链接）
- 系统 `gcc（/usr/bin/gcc）= GCC 16.2.1`，x86_64 原生；`binutils 2.47` **只支持 `elf64-x86-64`/`elf32-i386`**（`objcopy --info`、`ld --version` 实测）
⇒ **GCC5 工具链当前不可用**：缺 `aarch64-linux-gnu-gcc` 与 aarch64 GNU `ld`/`objcopy`。要装 `gcc-aarch64-linux-gnu`（系统级变更 + 下载）。

## Q3. Docker / Podman —— **都没有**

`docker` / `podman` / `nerdctl` 全部 `command not found`。网络可达（`getentregistry-1.docker.io` 解析成功），但本轮不下载。

## Q4. 其它老 clang —— **没有**

`/usr/lib/llvm-*`、`/usr/bin/clang*`、`/opt`、`/usr/local` 全空；全盘 `find / -xdev -name ld.lld` 除上述 r≥547379 外 **无更老的 lld**（即：**本机不存在 lld ≤19**）。

## Q5. edk2 额外工具清单

| 工具 | 状态 | 路径 / 版本 |
|---|---|---|
| `iasl` | ✅ 有 | `rom/.../prebuilts/tools-lineage/linux-x86/bin/iasl`，**20220331** |
| `dtc` | ✅ 有 | `rom/.../prebuilts/kernel-build-tools/linux-x86/bin/dtc`，**DTC 1.7.0-Android-build** |
| `python3` | ✅ 有 | `/usr/bin/python3` 3.14.10 |
| `make`/`gcc`/`g++` | ✅ 有 | GNU make，GCC 16.2.1（BaseTools 主机侧够用，现有 `BaseTools/Source/C/bin/` 已构建成功） |
| `nasm` | ❌ 缺 | AARCH64 构建**不需要**（仅 x86 模块需要），现有多轮构建成功即为证据 |
| `uuid-dev` 等头文件 | ✅ 够用 | BaseTools 已成功 `make` 过（`GenFw/GenFfs/GenFv/...` 均已生成） |
| `lld` ≤19 / aarch64 GNU ld | ❌ 缺 | 见 Q2/Q4 —— **这是唯一真正的瓶颈** |

**结论：除链接器外，重编所需工具齐备。**

---

## Q6. 重编方案

### 方案 A —— Docker 复刻官方 Ubuntu 20.04（官方唯一被验证过的路径）

需要用户授权：安装 docker（系统级）+ 拉镜像。预估下载：`ubuntu:20.04` ≈ 29 MB 压缩，加 `apt install build-essential gcc-aarch64-linux-gnu clang lld llvm iasl nasm python3 uuid-dev` ≈ **0.8–1.5 GB**，落盘约 1.5–2 GB。

```bash
sudo apt-get install -y docker.io
docker run --rm -it \
  -v <WORKSPACE>/work/edk2:/edk2 \
  -v <WORKSPACE>/work/hackios:/hackios \
  -v <WORKSPACE>/work/8ud-baseline:/out \
  -w /edk2 ubuntu:20.04 bash -lc '
    apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y \
      build-essential gcc-aarch64-linux-gnu iasl nasm python3 uuid-dev git clang lld llvm
    git config --global --add safe.directory /edk2
    make -C Common/edk2/BaseTools && ./build.sh -d equuleus -t CLANG38'
```
> 注：容器内路径 `/edk2` 与 `build.sh` 相对路径一致；`Workspace`/设备名以 `configs/devices/` 实际文件为准。
> Ubuntu 20.04 apt 的 `clang`=10、`lld`=10 —— 与 edk2-msm 官方 CI 同代。

**能否去掉三处补丁：能，且是唯一「官方亲测过」的组合。** 先在容器内 `git -C Common/edk2 checkout -- BaseTools/Scripts/GccBase.lds BaseTools/Source/C/GenFw/Elf64Convert.c` 回滚，再 `make -C Common/edk2/BaseTools`。

### 方案 B —— 装 aarch64 GNU 工具链，改用 `GCC5`

需要用户授权：`apt-get install gcc-aarch64-linux-gnu`（含 binutils-aarch64，**约 150–250 MB**，远小于 docker）。GNU `ld` 不会产生符号索引 0 的伪重定位，orphan `.init_array` 也按可写段排在 `.data` 之后（不顶页），**两个 BaseTools 补丁都不需要**。

```bash
sudo apt-get install -y gcc-aarch64-linux-gnu           # 需授权
cd <WORKSPACE>/work/edk2
git -C Common/edk2 checkout -- BaseTools/Scripts/GccBase.lds BaseTools/Source/C/GenFw/Elf64Convert.c
make -C Common/edk2/BaseTools                          # 用上游 GenFw 重建
export PATH=/usr/bin:$PATH                             # aarch64-linux-gnu-gcc/gcc-ar 就位
bash build.sh -d equuleus --toolchain GCC5            # 或 -t GCC5
```
注意：`GCC5` 的 AARCH64 LTO 需要 `ArmPkg/Library/GccLto` 生成的 `liblto-aarch64`（build.sh 钩子会自动处理），必须使用**真的** aarch64 gcc（其 `liblto_plugin.so` 提供 LTO 支持）。

**能否去掉三处补丁：能（2 处 BaseTools 全回滚）。** 风险：本树 `Platform/Xiaomi/sdm845` 的 DSC 大量使用 `CLANG38` 专用 flags（如 `-Wno-deprecated-non-prototype`），`GCC5` 下可能有少量告警级差异，需要首轮容忍。

### 方案 C —— 用本机 clang 11.1.0 + lld 22（零下载，可立刻做）

```bash
IOS=<WORKSPACE>/work/ios-download/toolchain/linux/iphone
CROSS=<WORKSPACE>/work/host-bin/cross      # 已有 objcopy/nm/ld→lld 符号链接
export CLANG38_BIN="$IOS/bin/"                              # 末尾斜杠必需（tools_def 依赖）
export CLANG38_AARCH64_PREFIX="$CROSS/"
export PATH="$IOS/bin:$CROSS:$PATH"
# 让 clang-11 驱动找到 aarch64 链接器（→ lld 22）：
#   $CROSS/aarch64-linux-gnu-ld 已指向 clang-r596125/bin/lld，clang 按 triple 前缀查找即可
bash build.sh -d equuleus -t CLANG38
```
若 clang-11 仍去调系统 `/usr/bin/ld`（x86 only），则补 `-Wl,--ld-path=` 或把 `CLANG38_AARCH64_DLINK_PATH` 指向 `$CROSS/aarch64-linux-gnu-ld` 包装。

**能否去掉三处补丁：不能。** 链接器仍是 lld 22（Q4：本机无 lld ≤19），补丁 2（52/65 模块的 `.rela.text/.rela.data` 零伪重定位，实测）与补丁 3（孤立 `.init_array`，微实验实证）都仍然必需。
价值：**零成本换掉代码生成代际**（clang 22 → clang 11），可判定「FD 无效」到底是 clang 22 的 codegen 问题还是 lld/GenFw 路径问题。

### 方案对比

| | A docker | B GCC5（apt aarch64 gcc） | C clang 11 + lld 22 |
|---|---|---|---|
| 下载量 | 0.8–1.5 GB（+docker 包） | **150–250 MB** | **0** |
| 需装系统包 | docker + 镜像 | gcc-aarch64-linux-gnu | 无 |
| 能否回滚 3 处补丁 | ✅ 全部 | ✅ 全部 | ❌ 补丁 2/3 仍必需 |
| 与官方 CI 同代 | ✅（clang 10 / lld 10） | ✅（GCC5 是上游一等公民） | 部分（clang 11 + lld 22） |
| 本机现在能跑 | ❌ 无 docker | ❌ 缺包 | ✅ 能（零下载） |
| 风险 | 镜像/网络、docker 权限 | GCC5 与本树 CLANG38 flags 混用需调 | 仍带补丁，可能复现同症状 |

### 推荐
1. **先跑方案 C**（不装任何东西，1 次全量构建即可完成判别）。若 FD 变有效 → 说明问题在 clang 22 的 codegen，后续按 C 出正式版。
2. **若 C 仍无效 → 请求授权方案 B**（下载量最小、能彻底回滚两处 BaseTools 补丁、GNU ld 路径与官方 release 构建同源）。
3. 方案 A 作为「要复刻官方 CI 逐字节环境」时的兜底，需授权装 docker + 拉镜像。

### 需用户授权项
- （方案 A）`apt-get install docker.io` + 拉取镜像（~1–1.5 GB）
- （方案 B）`apt-get install gcc-aarch64-linux-gnu`（~150–250 MB）
- （方案 C）无系统变更；仅为一次全量重编（`work/edk2/workspace/Build` 约 545 MB 会被覆盖，`build.sh -C` 会清空输出）—— 建议保留一份 `boot-backup.img`/当前 `SDM845_UEFI.fd` 快照后再编。