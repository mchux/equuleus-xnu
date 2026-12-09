# DD-1 — 容器内 GCC5 编译「干净」（零 BaseTools 补丁）UEFI：结果

日期：2026-12-01 21:10–21:17
镜像：`edk2-sdm845-build:local` (`ad323b4b47ad`)
宿主机树：`<WORKSPACE>/work/{edk2,8ud-baseline,runs}`

**一句话结论：回滚两处 BaseTools 补丁后，GCC5 + GNU ld 2.34 全量编译通过；GenFw 的 `r_info==0`
guard 并非必需。`r_info==0` 只出现在 lld 的 `.rela.data` 里，GCC5/GNU ld 生成的
GenFw 相关 `.rela.text/.rela.data` 中计数为 0 —— lld 就是元凶，两处补丁可以永久删除。**

---

## 1. DD-1 补丁回滚

```
cd work/edk2/Common/edk2
git diff > work/8ud-baseline/basetools-patches-before-revert.diff   # 59 行
git checkout -- BaseTools/Source/C/GenFw/Elf64Convert.c BaseTools/Scripts/GccBase.lds
git status --porcelain   # 空输出：整棵 Common/edk2 工作树干净
```

| 项 | 值 |
|---|---|
| 备份 diff | `work/8ud-baseline/basetools-patches-before-revert.diff`，**59 行** |
| 备份 diff sha256 | `684d09d74283a3220d0d19e91f059c615494897c6aa3d44f52b0ba6f2b70851b` |
| 回滚方式 | `git checkout --`（两文件均被 git 跟踪，`CHECKOUT_EXIT=0`，无需 `.orig` 方案） |
| 回滚后校验 | `grep -c 'LOCAL PATCH'` → 两文件均 **0**；`grep init_array GccBase.lds` → 无输出 |
| `Common/edk2` 工作树 | `git status --porcelain` **空** |
| `equuleus.dsc` | **未动**（外仓库 `work/edk2` 仍显示 `M Platform/Xiaomi/sdm845/equuleus.dsc`，三块增量保留） |

另外把打过补丁的源码副本存到 `/tmp/{GccBase.lds,Elf64Convert.c}.patched.bak`（临时，非交付物）。

## 2. DD-2 BaseTools 零补丁预检（**通过**）

首次容器调用失败，原因**与补丁无关**：`Common/edk2/BaseTools/Source/C` 里残留的是**宿主机 GCC 16**
编出来的 `.o/.d`（185 个），其依赖文件写死 `/usr/lib/gcc/x86_64-pc-linux-gnu/16/include/stdint.h`，
容器内 GCC 9 没有该目录：

```
make[2]: *** No rule to make target '/usr/lib/gcc/x86_64-pc-linux-gnu/16/include/stdint.h', needed by 'BasePeCoff.o'
```

处理：容器内 `make -C Common/edk2/BaseTools clean` 后重编（日志 `work/runs/dd1-gcc5/dd2-basetools.log`）：

```
gcc  -c ... GenFw.c -o GenFw.o
gcc -o ../bin/GenFw   GenFw.o ElfConvert.o Elf32Convert.o Elf64Convert.o -L../libs -lCommon -luuid
make[1]: Leaving directory '.../Source/C'
Ran 302 tests ... OK
BASETOOLS_MAKE_EXIT=0
GenFw Version 0.2 Developer Build based on Revision: Unknown
```

- 容器内 `gcc` = Ubuntu 9.4.0；`aarch64-linux-gnu-ld --version` = **GNU ld 2.34**
- 12 个 BaseTools 二进制由未打补丁的源码重建（21:10，root 属主）
- **结论：零补丁 BaseTools 在 GCC5/内置 gcc 9 下编过 → 进 DD-3**

## 3. DD-3 全量 UEFI（GCC5，RELEASE）

```
docker run --rm --network=host \
  -v <WORKSPACE>:<WORKSPACE> \   # 见下方「坑」
  -w .../work/edk2 edk2-sdm845-build:local bash -lc 'bash build.sh -d equuleus -t GCC5 --skip-rootfs-gen'
```

| 项 | 值 |
|---|---|
| exit code | **0**（`BUILD_EXIT=0`，`DOCKER_EXIT=0`） |
| 耗时 | 13:14:08 → 13:14:49，`Build total time: 00:00:40`（24 核） |
| 日志 | `work/runs/dd1-gcc5/gcc5-build.log`（106 KB / 1092 行） |
| `error:` 计数 | **0** |
| `warning:` 计数 | 54，全部是同一个 DSC 解析器警告（`QcomCommonDsc.inc(26): Suspicious expression ... always return False`），既有问题 |
| 编译体量 | 1380 个 `.obj`，64 个 `.dll`，**193 个 `.efi`**（= GenFw 在**无补丁**状态下成功转换 193 次） |
| 产物架构校验 | `DxeCore.efi`：`PE\0\0`，machine = **0xAA64** |

**两个必须记录的坑（环境类，非补丁类）**

1. **符号链接**：`work/edk2/{DarwinBootPkg,UniXNUPkg,XnuLoaderPkg}` 是指向 `<WORKSPACE>/...`
   的**绝对**符号链接。首次用 `-v ...:/workspace` 挂载时链接在容器内全断，`build` 报
   `equuleus.dsc(35): error 000E: File/directory not found in workspace`（`UniXNUPkg/Library/UniXNULib/UniXNULib.inf`）。
   改为**同路径挂载**（`-v <WORKSPACE>:<WORKSPACE>`）后通过。
   这也解释了历史上 CLANG38 为什么在宿主机上编译。
2. `GCC5_AARCH64_PREFIX` 在本树 `tools/tools_def.txt` 里没有 `DEFINE`，靠 `build.sh` 的
   `export GCC5_AARCH64_PREFIX="${CROSS_COMPILE:-aarch64-linux-gnu-}"` 提供，正常。

## 4. 新 FD

```
work/edk2/workspace/Build/equuleus/RELEASE_GCC5/FV/SDM845_UEFI.fd
```

| 项 | 值 |
|---|---|
| 大小 | **7,340,032 B (0x700000, 7 MiB)** |
| sha256 | `331555d2d3f7e4361dd8d4a4ef07cce021251eaa1bc3f5f985019a2188e38d19` |
| `_FVH` 数 | 1 |
| FV | GUID `5473C07A-3DCB-4DCA-BD6F-1E9689E7349A`，hdrlen 72，block 4096 × 1792，fvlen 7,340,032，trailer 0 |
| 顶层 FFS | 2 个真实文件（`FVMAIN_COMPACT` 等）+ FREE |
| 内层 FVMAIN（LZMA） | 31,537,088 B，**85 个文件** |
| `SDM845_UEFI.fd-bootshim` | 7,340,224 B（192 + 7,340,032） |

## 5. DD-4 核心清查：`.rela` 里的 `r_info == 0`

工具：`work/runs/dd1-gcc5/scan_rifo0.py`（总表）与 `scan_rifo0_detail.py`（按目标 section 分类，
区分是否 SHF_ALLOC）。**GenFw 只处理目标为 SHF_ALLOC（`.text/.data/...`）的 relocation section**，
`.rela.debug_*` 从不参与转换，因此必须分开统计，否则会误判。

### 5.1 GCC5 / GNU ld 2.34（本次，零补丁）

```
== ALL relocations (every .rela section, incl. .debug_*) ==
  relocs=8422092 r_info==0=90114
== GenFw-relevant: relocation sections targeting SHF_ALLOC sections ==
  relocs=619914 r_info==0=0            <-- 关键
  files with r_info==0 in ALLOC-targeted rela: 0
   .text                     relocs=603352  r_info==0=0
   .data                     relocs= 16545  r_info==0=0
   .text.ArmEnableVFP        relocs=     1  r_info==0=0
   .text.ExceptionHandlersStart relocs=16  r_info==0=0
  (non-ALLOC / debug-targeted rela, 对照)
   .debug_loc      relocs=2203338 r_info==0=48180
   .debug_ranges   relocs= 291150 r_info==0=13452
   .debug_info     relocs=4480782 r_info==0=10392
```

**`r_info==0` 在 GenFw 实际处理的 section 里 = 0。**

### 5.2 CLANG38 / lld（旧树 `Build/equuleus/RELEASE_CLANG38`，对照）

```
== GenFw-relevant: relocation sections targeting SHF_ALLOC sections ==
  relocs=456510 r_info==0=40872
  files with r_info==0 in ALLOC-targeted rela: 150
   .data    relocs= 40869  r_info==0=40869
   .text    relocs=415624  r_info==0=    3
   offender: SimpleInitMain.dll 7903, Shell.dll 4166, DxeCore.dll 312, DevicePathDxe.dll 238 ...
```

### 5.3 readelf 交叉验证（排除自制解析器误报）

容器内 `aarch64-linux-gnu-readelf -r` 按 section 统计 `R_AARCH64_NONE`：

| 文件 | `.rela.text`/`.rela.data` 里的 NONE | 只在 `.rela.debug_*` 里的 NONE |
|---|---|---|
| GCC5 `PciBusDxe.dll` | **0** | 1536（debug_ranges/info/frame/loc/line/aranges） |
| CLANG38 `Shell.dll` | **4166（全部在 `.rela.data`）** | 73250 |
| CLANG38 `DxeCore.dll` | **312（全部在 `.rela.data`）** | 23177 |

自制解析器与 readelf 数字逐文件一致。

### 5.4 结论

- **`r_info0_count`（GenFw 相关 section）= 0 → 判定 `lld_was_culprit`。**
  lld（LLVM ≥20，`--emit-relocs`+LTO）在 `.rela.data` 里留下大批 `R_AARCH64_NONE`
  （符号 0、type 0、addend 0）——正是 `.init_array`/`.fini_array` 孤儿 section 把 `.data`
  偏移整体推后的那套现象；GNU ld 2.34 不产生这种占位。
- 因此 `Elf64Convert.c` 的 `r_info==0` 跳过、`GccBase.lds` 的 `.init_array` 折进 `.text`
  **两处补丁在 GCC5 工具链下都不需要**，可永久删除（备份已存 `…-before-revert.diff`）。
- 保留说明：GCC5 仍有 90,114 条 `r_info==0`，但 100% 位于 `.rela.debug_*`。若将来 GenFw
  开始走 debug section 的 rela，这个 guard 会重新有意义；当前不需要。

### 5.5 与官方 FD 的结构对比

| 项 | 官方（tag 2301.1） | 本次 GCC5 | 旧 CLANG38 |
|---|---|---|---|
| FD 大小 | 33,554,432 B（32 MiB） | **7,340,032 B（7 MiB）** | 7,340,032 B |
| `_FVH` 数 | 1 | 1 | 1 |
| FV GUID | 5473C07A-…-1E9689E7349A | 同 | 同 |
| 顶层真实 FFS | 2 | 2 | 2 |
| 内层 FVMAIN 文件数 | 83（31,349,568 B） | **85**（31,537,088 B） | — |
| payload 内残留 `XNUP` | 0 | 0（BootShim+FD 部分） | 0 |

7 MiB vs 32 MiB 的差别纯粹来自 `configs/sdm845.conf`（`FD_SIZE=0x00700000`），**本任务未改**。
85 vs 83 的 2 个差 = 我们加的 `XnuLoaderDxe` + `UniXNULib` 相关模块。

## 6. DD-5 用 GCC5 FD 重打 boot img（官方形状）

脚本：`work/runs/dd1-gcc5/build.sh`（复用 b1 的 `mkbootimg.py` 参数：不带 `--base/--pagesize`,
即 base 0x10000000 / page 2048；三个 offset 全 0；`--os_version 9.0.0 --os_patch_level 2020-09
--header_version 1`；ramdisk = 官方 1 B；DTB = 官方 dipper 副本 494,189 B）。

payload = 192 B `BootShim.bin` + 7,340,032 B **新 FD** + 72 B `XNUP` = 7,340,296 B
→ `gzip -n -6`（6,177,604 B）→ 追加 494,189 B DTB → 6,671,793 B kernel section。

| 项 | 值 |
|---|---|
| 产物 | `work/runs/dd1-gcc5/boot-equuleus-gcc5.img` |
| 大小 | **6,676,480 B** |
| sha256 | **`56b6ca333247a473b8c9dc67d1d8bc9c92c2dfb84ece1e505df6e6dafab02bc6`** |
| payload sha256 | `e813fc7c7d4fbd1c89aa3167f8f9cb860795d74ab9521247ccd72b8ffa7cbf52` |
| DTB | 494,189 B，sha `54dac87914edea4d29377da9e3295425028f5b9bbdbfe24f58f8bf18f70fc47f`（= 官方） |
| DTB 个数 | 1 |
| `verify_dd1.py` | **20/20 PASS**，`RESULT: PASS` |

### `unpack_bootimg` 逐字段 vs 官方

| 字段 | 官方 | dd1-gcc5 |
|---|---|---|
| magic | ANDROID! | ANDROID! ✔ |
| kernel_size | 6,655,798 | 6,671,793（内容衍生） |
| kernel load addr | 0x10000000 | 0x10000000 ✔ |
| ramdisk size / addr | 1 / 0x10000000 | 1 / 0x10000000 ✔ |
| second size / addr | 0 / 0x0 | 0 / 0x0 ✔ |
| tags addr | 0x10000000 | 0x10000000 ✔ |
| page size | 2048 | 2048 ✔ |
| os version / patch | 9.0.0 / 2020-09 | 9.0.0 / 2020-09 ✔ |
| header version / size | 1 / 1648 | 1 / 1648 ✔ |
| cmdline / extra cmdline | 空 / 空 | 空 / 空 ✔ |
| rec dtbo size/offset | 0 / 0x0 | 0 / 0x0 ✔ |

`verify_dd1.py` 另外确认：**除 size/addr/id 外，前 1632 字节与官方逐字节相同**（`header bytes differing outside size/addr/id: []`）。

## 7. 副作用 / 已改动的树外文件

| 路径 | 变化 |
|---|---|
| `work/edk2/Common/edk2/BaseTools/{Source/C/bin/*,Source/C/**/*.o,.d}` | 容器内 clean 后重编（root 属主） |
| `work/edk2/workspace/Build/equuleus/RELEASE_GCC5/` | **新增**（691 MB，含 193 `.efi` 与 `.dll`）——DD-4 的证据基础，建议先留 |
| `work/edk2/boot-equuleus.img` | 被 `build.sh` 重写为 GCC5 版；**旧 CLANG38 版已备份** `work/8ud-baseline/backups/boot-equuleus.clang38-before-gcc5.img`（sha `abadc77e…`） |
| `work/edk2/workspace/uefi-equuleus*` | 被 `build.sh` 重写 |
| `work/runs/b1-official-shape/` 等既有镜像 | **未动** |

## 8. 残留风险

1. **只有「编译通过」这一层被证明。** 未上设备（按令禁止 adb/fastboot）；「零补丁 → 运行时行为
   正常」仍未验证。GCC5 版的 FVMAIN 比 CLANG38 版大 ~1 MB（31,537,088 vs 30,590,720），
   剩余空间 1,128,480 B，仍可容纳。
2. **FD 仍是 7 MiB**，与官方 32 MiB 形状不同；若目标是对齐官方，需要改 `configs/sdm845.conf`
   的 `FD_SIZE`（本次明确未改，且会连带改变 BootShim 的 `UEFI_SIZE`）。
3. **72 B `XNUP` trailer 是我们这条线的产物，官方没有**。本任务按指令保留（与 b1/h1/m1 可比），
   但它不是「官方形状」的一部分。
4. `Common/edk2/BaseTools/Source/C/bin/*` 现在 root 属主；宿主以普通用户重编 BaseTools 可能需要 sudo 清理。
5. 容器内必须**同路径挂载**（绝对符号链接），否则 `build` 报 `error 000E`。
6. `r_info==0` 的 guard 若被删除，未来若换回 lld（或 LLVM ≥20 的任何 clang）会再次触发
   `ERROR 3000: Bad definition for symbol '<unknown>'@0`。

## 9. 复现

```
# BaseTools 零补丁预检
sh work/runs/dd1-gcc5/dd2-basetools.log   # （日志；命令见报告第 2 节）
# 全量 GCC5 编译
sh work/runs/dd1-gcc5/dd3-run.sh
# r_info==0 清查
python3 work/runs/dd1-gcc5/scan_rifo0_detail.py \
  work/edk2/workspace/Build/equuleus/RELEASE_GCC5/AARCH64 --files
# 重打 boot img
sh work/runs/dd1-gcc5/build.sh
```