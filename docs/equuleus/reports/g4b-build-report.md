# G4b 阶段 3 报告：在主机上构建 loader.efi + equuleus UEFI，产出 boot-equuleus.img

日期：2026-12-01（Asia/Shanghai）· 纯主机操作 · **未连接任何设备，未执行 adb/fastboot，未安装系统包，未解包 iOSToolchain**

## 1. 结论

构建成功。equuleus 的 XNU loader（UEFI 应用 PE）与完整 UEFI 固件卷已在主机上构建并打包成
Android boot image；`loader.efi` 以字节级一致的方式被嵌入 FV，身份 PCD 为 equuleus。

| 产物 | 绝对路径 | 大小 | sha256 |
|---|---|---|---|
| 启动镜像 | `<WORKSPACE>/work/edk2/boot-equuleus.img` | 6,567,936 B | `8f34e2f7dcc99dd8bb9d4999edf7b4a301d9a1a5f86e7d7892de82b6702b18aa` |
| loader（PE32+ ARM64） | `<WORKSPACE>/work/hackios/xnuloader/loader.efi` | 72,704 B | `cc4e117c07def788d9de97a5214e0fbbc02a4a7461d5fbb7d272fd0d9debe362` |
| USB XNUP payload | `<WORKSPACE>/work/packages/xnuloader-usb.bin` | 72 B | `e2e38c866d075868b9bbf54333c862599479a77ea933b6930ba94008ac8dc41d` |
| UEFI FD | `work/edk2/workspace/Build/equuleus/RELEASE_CLANG38/FV/SDM845_UEFI.fd` | 7,340,032 B（= FD_SIZE 0x700000） | — |
| 未压缩 FV | `…/FV/FVMAIN.Fv` | 30,590,720 B | — |
| 压缩 FV（=FD 内容） | `…/FV/FVMAIN_COMPACT.Fv` | 7,340,032 B | — |

`boot-equuleus.img` 与 `loader.efi` 的 sha256 跨两次运行不同：PE/COFF 头含构建时间戳
（TimeDateStamp），不可字节复现；`xnuloader-usb.bin` 是可复现的（两次运行同 sha）。

## 2. preflight（静态、只读）

脚本：`work/hackios/g4b-preflight.sh`，最终日志 `work/hackios/logs/g4b-preflight-20261201-1536.log`，**exit 0**。

| 检查 | 结果 |
|---|---|
| 6 个常量（loader.c 4 个 + redwood_ufs.c 2 个） | 全部等于 equuleus 值：`BLOCK_DARWIN_FIRST=23746560`、`BLOCK_DARWIN_LAST=30038010`、`TYPE=7c3457ef-0000-11aa-aa11-00306543ecac`、`UNIQ=3cdc8b69-b6e7-4b79-af24-872059ea940b`、`UFS_DARWIN_FIRST=23746560`、`UFS_DARWIN_BLOCKS=6291451`（24.00 GiB，LBA 23746560..30038010） |
| equuleus.dsc 含 `XnuLoaderDxe.inf` / `UniXNULib.inf` / uefi-compat `-I` / `-Wl,--no-relax` | 全部存在（增量见 `work/edk2/equuleus-dsc.patch`） |
| `PcdDeviceCodeName` | `"equuleus"`（且 `PcdDeviceProduct|"MI 8 UD"`、`PcdDeviceVendor|"Xiaomi"`） |
| 两个 BaseTools 本地补丁 | 已应用（见 §4） |
| nasm | **全盘不存在** → 结论 `nasm_needed=false`，由一次完整 AARCH64 构建实证（tools_def 只在 IA32/X64 用 NASM_PATH） |
| 主机工具链 | clang/clang++/lld/lld-link/llvm-ar/llvm-objcopy/llvm-nm（clang-r596125，22.0.2）、dtc 1.7.0、iasl 20220331、python3/make/gcc/flex/bison/m4/perl/ninja/gzip/rsync/msgfmt/git/patch 全部就绪 |

## 3. 各阶段命令 / 返回码 / 日志

分两段执行（单次调用 ≤ 8 分钟），日志不截断：
- 调试分段日志：`work/hackios/logs/g4b-build-20261201-152153.log`（204 KB，含 SEGMENT 2–9）
- 最终一次端到端日志：`work/hackios/logs/g4b-build-20261201-153648.log`（541 KB，**rc=0**，29 s）

| # | 阶段 | 命令 | rc | 说明 |
|---|---|---|---|---|
| 1 | preflight | `bash work/hackios/g4b-preflight.sh` | 0 | 见 §2 |
| 2 | loader.efi | `BUILD_UEFI=0 bash work/hackios/build-equuleus-loader-uefi.sh` | 0 | shim + `clang --target=aarch64-unknown-windows -c` + `lld-link` → 72,704 B PE32+ |
| 3 | BaseTools | `make -C work/edk2/Common/edk2/BaseTools` | 2 → **0** | 首次 gcc 16.2.1 `-Werror=unused-but-set-variable`（`StringFuncs.c:139`）；加窄豁免后 0 错误、21 条无害警告 |
| 4 | BootShim | `make -C work/edk2/tools/BootShim UEFI_BASE=0xCE000000 UEFI_SIZE=0x00700000` | 127 → **0** | 首次 `aarch64-linux-gnu-gcc: 没有那个文件或目录`（Makefile 硬写 `CROSS_COMPILE=$(TARGET)-`）；补前缀 shim 后产出 BootShim.bin 192 B / BootShim.Dualboot.bin 208 B |
| 5 | UEFI FV | `build.sh -d equuleus -t CLANG38 --skip-rootfs-gen`（内含 `build -n 0 -a AARCH64 …`） | 1 → **0** | 三个 GenFw/LLD 冲突，见 §4；修复后 85 个 FFS 全部生成 |
| 6 | 打包 | 脚本内 `platform_build_kernel` + `platform_build_bootimg`（`tools/mkbootimg.py`） | 0 | BootShim+FD+payload → gzip → 追加 `FdtBlob_compat/equuleus.dtb` → ANDROID!/v1 头 |
| — | 端到端 | `bash work/hackios/build-equuleus-loader-uefi.sh` | **0** | 单次 29 s，脚本自动应用两个 BaseTools 补丁 |

## 4. 过程中遇到并解决的 4 个阻塞（全部为“主机工具链漂移”，未改动固件架构/常量）

1. **gcc 16 与 edk2 BaseTools（2022 年代码）**：`BaseTools/Source/C/Common/StringFuncs.c:139`
   的 `-Werror=unused-but-set-variable` 使 `make -C BaseTools` 失败（干净错误，无副作用）。
   处理：脚本生成的 shim `work/host-bin/{cc,gcc}` 在 `-Werror` **之后** 追加
   `-Wno-error=unused-but-set-variable`（只降级这一条，其余仍为 error；第三方源码未改）。
2. **BootShim 的交叉前缀**：`tools/BootShim/Makefile` 用硬赋值 `CROSS_COMPILE = $(TARGET)-`
   （`TARGET=aarch64-linux-gnu`），不理会环境里的 `CROSS_COMPILE`；主机无该交叉工具链。
   处理：在 `work/host-bin/cross/` 里同时提供 `aarch64-linux-gnu-{gcc,objcopy,…}`（clang 集成汇编器 + llvm-objcopy）。
3. **LLD 22 的 ADRP→ADR 松弛 vs GenFw**：LLD 把 ADRP 松弛成 ADR，却把 relocation 记在**前一条**指令上，
   GenFw 解码到垃圾立即数后报 `due to its size (> 1 MB), this module requires 4 KB section alignment`
   （PrePi/Sec 命中）。处理：equuleus.dsc 的 AARCH64 DLINK 加 `-Wl,--no-relax`（已并入 `equuleus-dsc.patch`）。
4. **LLD 22 的 LTO 占位 relocation / 孤儿段**（GenFw 侧两处，均为**主机工具补丁**，
   固件源码零改动）：
   - `basetools-genfw-reloc.patch`：`--emit-relocs`+LTO 在 `.rela.text/.rela.data` 写入 `r_info==0`
     占位项（符号 0/类型 0），旧 GenFw 报 `Bad definition for symbol '<unknown>'@0` 与
     `unsupported ELF relocation 0x0` → 全部模块 F002。补丁让 GenFw 跳过这些空项。
   - `basetools-lds-arrays.patch`：LLD 把 `.fini_array` 放成 `.text` 之后的孤儿输出段，使 `.data`
     整体后移一页，GenFw 的 “identical ELF and PE/COFF section offsets” 检查在 SimpleInitMain
     的 12,234 条段相对 relocation 上全部报错 → 补丁把 `.init_array/.fini_array` 折进 `.text`。

## 5. 产物验证（逐项实测）

1. **路径 / 大小 / sha256**：见 §1 表格（`ls -l` + `sha256sum` 实跑）。
2. **loader.efi 真的被嵌进 FV**：
   - 在 `FVMAIN.Fv` 中按整文件字节搜索：命中偏移 `0x1d1aabc`，命中区 sha256 与 `work/hackios/xnuloader/loader.efi`
     **完全相同**（72,704 B，`cc4e117c…`）。
   - FV 组件清单（`FV/Guid.xref`、`FV/FVMAIN.inf`，共 85 个 FFS）：`d82f808b-…` **XnuLoader**
     （`FILE APPLICATION`，PE32 段就是 loader.efi）与 `db99a07e-…` **XnuLoaderDxe**（Boot#### 注册器）
     均在列表中，对应 `Ffs/d82f808b-…FVMAIN/…SEC1.pe32`(72,708 B) 与 `Ffs/db99a07e-…XnuLoaderDxe/*.ffs`。
3. **身份 PCD = equuleus**：DSC 里 `gRenegadePkgTokenSpaceGuid.PcdDeviceCodeName|"equuleus"`；
   二进制中在 `FVMAIN.Fv` 偏移 `0x470068` 找到连续字串 `Xiaomi\0MI 8 UD\0equuleus\0`
   （另有 52 处 `equuleus` 是 `…/Build/equuleus/…` 构建路径，已排除）。
4. **大小合理性**：参考仓库只记录了 dipper 的 sha256（`docs/validation/REPRODUCTION.md`），**没有大小**，
   主机上也没有 dipper 产物可比；FD_SIZE 由 `configs/sdm845.conf` 固定为 0x700000，
   所以任何 sdm845 设备的 boot image 都在同一量级（我们的 6,567,936 B ≈ 7,340,032 B FD + 494,189 B DTB
   压缩后 + 2,048 B 头）。
5. **镜像/FV 结构**（`ANDROID!` v1 头，page_size 2048）：
   - kernel 段 6,563,133 B = gzip 流（解压出 **7,340,296 B** = BootShim 192 + FD 7,340,032 + XNUP 72）
     + 追加的 494,189 B DTB（magic `d00dfeed`，来自 `FdtBlob_compat/equuleus.dtb`）。
   - FD：`_FVH` 签名在 0x28，FV 长度字段 `0x700000` 与 FD 文件大小一致。
   - **XNUP magic 存在**：FD 之后偏移 `0x700000` 出现 `XNUP`（`0x584e5550`），内容为 `usb` 项 → 说明
     本轮**已经**带上了 USB payload 层（因为脚本用 `mkpayload.py --usb` 并把 `XNU_PAYLOAD` 传给 build.sh）。
     说明：payload 只有 72 B 的 `usb=1` 标记，XNU 内核/用户态卷仍未打包（后续阶段）。

## 6. 与 dipper 的差异清单

| 项 | equuleus（本轮） | dipper（参考） |
|---|---|---|
| 身份 PCD | `Xiaomi` / `MI 8 UD` / `equuleus` | `Xiaomi` / `MI 8`(?) / `dipper` |
| `BLOCK_DARWIN_LAST` | 30038010 | 30038013 |
| `BLOCK_DARWIN_UNIQ` | `3cdc8b69-b6e7-4b79-af24-872059ea940b` | 全零占位 |
| `UFS_DARWIN_BLOCKS` | 6291451 | 6291454 |
| `BLOCK_DARWIN_FIRST` / `UFS_DARWIN_FIRST` / `TYPE` | 与 dipper 相同 | 23746560 / 23746560 / `7c3457ef-…` |
| 构建入口 | `build.sh -d equuleus`（equuleus.dsc / equuleus.conf / FdtBlob_compat/equuleus.dtb） | `-d dipper` |
| equuleus.dsc 增量（相对上游） | 4 块：CC `-I uefi-compat`；ASM/PP `-I uefi-compat -I ArmPkg/Include`；DLINK `-Wl,--no-relax`；`UniXNULib` 库类；`XnuLoaderDxe.inf` 组件 | dipper.dsc 自带前三块（无 `--no-relax`，因上游用的是更老的 LLD） |
| 共用 `DEVICE_DXE_FV_COMPONENTS` | **两者都是 `Platform/Xiaomi/sdm845/dipper.fdf.inc`**（上游如此，仓库里没有 equuleus.fdf.inc） | 同 |

## 7. 未解决项 / 需要用户决定的事

1. **FDF 是 dipper 的**（最高优先）：`equuleus.dsc` 复用 `dipper.fdf.inc` → 构建出的 FD 里包含
   `Platform/EFI_Binaries/Drivers/Devices/dipper/ButtonsDxe/*`、`AcpiTables/dipper/DSDT.aml` 与
   `FdtBlob/sdm845-xiaomi-polaris.dtb`（实测该 polaris DTB 1,033,382 B 确实在 FV 内偏移 `0x1cfc64c` 处，
   其内部还带 `Xiaomi Mi MIX 2S` 机型名）。
   真机启动的按键/ACPI/设备树都会是 MIX 2S/8 的。需要决定：是否新写一份 `equuleus.fdf.inc`
   （equuleus 的 DSDT/ButtonsDxe/DTB）——这需要额外授权（新增设备二进制/ACPI 来源）。
2. **`FdtBlob_compat/equuleus.dtb` 与 `dipper.dtb` 字节完全相同**（`54dac879…`），即开机时传给
   macOS 的 DTB 实际是 dipper 的。是否需要 equuleus 专用 compat DTB？
3. **两个 BaseTools 本地补丁 + DSC `--no-relax`** 是为了绕开 “LLD 22 vs 2022 年 GenFw/lds” 的漂移。
   请确认接受这三处主机侧适配（第 4/3 项），或者指定改用某个更老的 LLD（ROM 里现有 r547379/r563880c 也
   只是部分兼容，未验证更老的版本）。
4. **payload 仍是空的**（只有 `usb=1`）：XNU 内核/用户态卷要到后续阶段（`build-payload.py` 等）才打包，
   本轮按授权未运行。
5. `boot-equuleus.img` 尚未在真机/QEMU 验证；本轮只做了主机侧结构验证（大小、FV 头、签名、嵌入一致性）。

## 8. 复现

```bash
bash work/hackios/g4b-preflight.sh                       # 静态检查，应 exit 0
bash work/hackios/build-equuleus-loader-uefi.sh          # 全量构建，约 30 s，无设备操作
sha256sum work/edk2/boot-equuleus.img work/hackios/xnuloader/loader.efi
```

脚本会在 `work/edk2/` 建立三个符号链接（`XnuLoaderPkg -> work/packages/XnuLoaderPkg`、
`UniXNUPkg -> work/unixnu/package/UniXNUPkg`、`DarwinBootPkg -> work/unixnu/drivers/DarwinBoot/DarwinBootPkg`），
因此 `git -C work/edk2 status` 会多出三个 `??` 条目（预期）。

脚本自动：生成 host shim → 应用两个 BaseTools 补丁（幂等）→ 构建 loader.efi → 生成 rootfs 对象
（llvm-objcopy 替代 GNU `-b binary`）→ `build.sh -d equuleus -t CLANG38` → 打包 boot image。
前置条件：`work/edk2/Platform/Xiaomi/sdm845/equuleus.dsc` 必须带上 `work/edk2/equuleus-dsc.patch`
（prepare.py 重跑会覆盖 → 需 `git -C work/edk2 apply work/edk2/equuleus-dsc.patch`）。