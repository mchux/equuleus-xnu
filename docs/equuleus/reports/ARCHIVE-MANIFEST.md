# ARCHIVE-MANIFEST：equuleus（小米 8 屏幕指纹版）iOS 双系统移植 —— 全部文件归档索引

- 生成：2026-12-01 18:3x（主机时钟）｜**纯只读盘点**：本文件生成过程**未删除、未移动、未重命名任何文件**，未执行任何 `adb` / `fastboot`，未装包、未下载。
- 盘点范围：`work/`（38 GiB）+ `tmp/` 中与本次相关的 2 个 clone；顶层 dipper-xnu 仓库自带内容（`docs/ patches/ tools/ source-manifest.json bootloader/ system/ LICENSES/ rom/ gt7p-backup/ sync-backup-20261124/ ccache/`）**不是本次产物**，仅在第 0 节点明区分。
- 单位：GiB = 1024³（`du -sh` 口径，含文件系统块开销）；文件大小 = 实际字节数。

---

## 1. 一句话结论 + 设备当前状态

**主机侧产物齐全（GPT 改造 + XNU 内核 + userland + payload + UEFI/boot 镜像全部建成并做过字节级复核），但三次上机引导全部落在「卡米 logo + USB 零枚举」，设备当前停在失败状态、需人工进 recovery 写回 `boot-backup.img`；技术瓶颈已收缩到 UEFI 构建层（GenFw 重定位跳过）而非 DTB 机型字段。**

| 项 | 值 |
| --- | --- |
| 设备 | `<DEVICE_SERIAL>` = equuleus / MI 8 Pro / SDM845 / A-only / retrofit 动态分区，非 A/B（`ro.build.ab_update=false`） |
| 分区层 | GPT 已改成目标布局：`userdata` 89.09 GiB（idx21，LBA 393216…23746559，4K 口径）+ **`darwin` 24.00 GiB**（idx22，LBA 23746560…30038010，type `7c3457ef-…`，unique `3cdc8b69-…`）；`darwin.img` 已成功刷入 darwin 分区（D-1，`Sending/Writing` 30/30 OKAY） |
| `boot` 分区 | **当前内容 = `boot-equuleus.img`（6,555,648 B，sha `abadc77e…ace904e2`）**，不是原 Android boot ⇒ **卡 logo、USB 全静默、无 adb 回落、无 xnuloader** |
| 恢复 | 需用户长按电源 10–15 s 后「音量上 + 电源」进 recovery，再用 `work/8ud-baseline/boot-backup.img`（`0de4cd55…1225559`）写回 —— 命令见第 8 节 |
| 唯一改动过的仓库源码 | `tools/build/build-payload.py`（`git status` 唯一 `M`，参数化 `--boot-img`，为本次修复）；`work/` 与 `tmp/` 均被 `.gitignore` 忽略，故不在 git 视野内 |

---

## 2. 核心产物（必留）

> sha256 均为本次 `sha256sum` **实跑**（或引用同目录 `SHA256SUMS`，已交叉核对一致）。

| # | 路径 | 大小(B) | sha256 | 状态 |
| --- | --- | --- | --- | --- |
| 1 | `work/runs/h1-real-dtb/boot-equuleus.img` | 6,555,648 | `abadc77e79f00934e5a51d3d26db6566d7ab04d165f4665da3e8c1a0ace904e2` | **已上机（I-1，失败：卡 logo/USB 零枚举）**；append-DTB = equuleus 真实 DTB |
| 2 | `work/edk2/boot-equuleus.img` | 6,555,648 | 同上（同一字节，构建输出） | 构建产物；H 任务替换 DTB 后重建 |
| 3 | `work/runs/g6-a-conservative/boot-equuleus.img` | 6,567,936 | `8f34e2f7dcc99dd8bb9d4999edf7b4a301d9a1a5f86e7d7892de82b6702b18aa` | **已上机（F1，失败）**；append-DTB = **dipper** DTB（`54dac879…`）⇒ **已废弃，仅作对照** |
| 4 | `work/runs/g5-equuleus-payload/{boot-equuleus.img,loader.efi,root.apfs,flashboot.apfs,kernel.macho}` | 同上 | 见 `SHA256SUMS`（boot `8f34e2f7…`、loader `cc4e117c…`） | 与 3 同源（dipper DTB 时代）；**未上机**，仅留作 payload 打包基线 |
| 5 | `work/runs/g6-b-wifi/boot-equuleus.img` | 6,567,936 | `8f34e2f7…`（与 3 逐字节相同） | 未上机；与 3 的差别只在 `payload.bin`/`cmdline.txt` |
| 6 | `work/images/darwin.img` | 8,365,539,328 | `9efb156f417e32b6f92d709af33c0e8e584693c3fbd29eaf139b57eee3735560` | **已刷入设备 darwin 分区（D-1 成功，234.5 s）**；sha 与 dipper 参考 EXPECTED 完全相同 |
| 7 | `work/hackios/xnu-src/xnu-8796.121.2/BUILD/obj/DEVELOPMENT_ARM64_BCM2837/mach.development.bcm2837` | 15,713,184 | `cbef0d080de692c81c4f6b98c15d9998edbf1ccdeb70988ffb4741350fbfb60e` | **本轮构建的 XNU 内核**（Mach-O arm64，`error:` 0 次）；未上机 |
| 8 | 同上 `.unstripped` | 19,632,912 | `603d3a220f3258917a3db5def184f70714b82262e2eb5a19762cff981cd3c675` | 调试用，必留（回溯崩溃） |
| 9 | 同上 `.dSYM/` | 63 MiB | — | 符号表，必留 |
| 10 | `work/hackios/prebuilt/mach.development.bcm2837` | 15,623,056 | `9239d4adb7a2c433d7ed5729b47b63acc5281af73d8a81640ef3c678c8afd26c` | 仓库自带的 2026-10-22 旧内核（**非本轮产物**，作对照） |
| 11 | `work/hackios/userland/root.apfs` | 10,702,848 | `dbd85334b495581f8123b8e22463fd3f525ce0fef543a0dc2d4f66bfcb48c4d3` | 启动卷（P11 建成），未上机；三候选目录内同一字节 |
| 12 | `work/hackios/userland/flashboot.apfs` | 4,194,304 | `13fb98d6204744c1605900165b8a968857b41537e29164e270e373c36c62c486` | 同上 |
| 13 | `work/runs/g5-equuleus-payload/payload.bin` | 26,416,264 | `4f6878bb35bf41fe836e4255e784981be2e2b4df0c97a643675cd82f720b0717` | XNUP 完整包（kernel+ramdisk+cmdline），未上机 |
| 14 | `work/runs/g6-a-conservative/payload.bin` | 26,416,264 | `a2d1f6cb6ff52370b28d06e3f0a2ac9ee952e7a94bfd90703a1983dc62f7122c` | **保守候选（推荐首选上机）**：`wifi_lx=0 wifi_station=0 bt=0` |
| 15 | `work/runs/g6-b-wifi/payload.bin` | 26,416,248 | `809e0b795cbd9cc0001beb6cfd9e64308ba0464d0770c9515e3af6097f2c1aac` | 带 `--wifi` 候选（含 `wifi_mac=00:11:22:33:44:55` + WCN3990 固件 sha 记录），未上机 |
| 16 | `work/hackios/xnuloader/loader.efi` = `work/packages/XnuLoaderPkg/Binary/loader.efi` | 72,704 | `27a64a8e9de26db7ec02bbb65683989d77e8ebdbb6b51a2ecc57b229fe525c8e` | 当前 loader（H 重建后版本，与上一版仅 2 字节 PE checksum 差），**必须与 payload 同一代使用** |
| 17 | `work/edk2/workspace/Build/equuleus/RELEASE_CLANG38/FV/SDM845_UEFI.fd` | 7,340,032 | `744efb0838e88f0c1cd31aa5c85a18cf0530f74a676c889c64a9057eb6641e0e` | 当前 UEFI FD（`=0x700000`，内嵌真实 DTB 后的构建）；**瓶颈所在层** |
| 18 | 同上 `FV/FVMAIN.Fv`（解压后） | 30,590,720 | `65681480e6db4822fb5bae550fde86d03ce5cf107e5695584c6ccec8ae22ed59` | 排查用（不含压缩，可直接搜 DTB/FFS） |
| 19 | `work/8ud-baseline/equuleus-real.dtb`（= `work/runs/h1-real-dtb/equuleus-real.dtb` = `work/edk2/Platform/Xiaomi/sdm845/FdtBlob_compat/equuleus.dtb`） | 480,677 | `51f75a8699ab2cb6a40efd029bcc0ae01b82e6b986ad2e218a1b357919beffa4` | **设备真实 DT**（`dtc -I fs` 由 `/proc/device-tree` 回编译）；`model="Xiaomi Technologies, Inc. Equuleus MP v2.1"`、`board-id=0x4f(79)` |
| 20 | `work/8ud-baseline/equuleus.dtb.bak-dipper-copy` | 494,189 | `54dac87914edea4d29377da9e3295425028f5b9bbdbfe24f58f8bf18f70fc47f` | 上游 `equuleus.dtb` 原件（**实为 dipper 副本**）—— H 任务替换前的备份，必留作对照 |
| 21 | `work/packages/xnuloader-usb.bin` | 72 | `e2e38c866d075868b9bbf54333c862599479a77ea933b6930ba94008ac8dc41d` | XNUP 头占位（`XNUP@…usb`，无 payload 条目） |

**候选目录一览**（`du -sh`）：

| 目录 | 占用 | 内容 | 差异 / 结论 |
| --- | --- | --- | --- |
| `work/runs/g5-equuleus-payload/` | 56 MB | bootimg(6,567,936)+loader+root.flashboot+kernel.macho+payload(26,416,264)+`cmdline.txt`(含 `mi8rp_mss=0 wifi_lx=0 wifi_station=0 bt=0`)+`manifest.json` | dipper DTB 版；payload 与 g6-a 仅 cmdline/epoch 差 |
| `work/runs/g6-a-conservative/` | 63 MB | 同上 + `out/{kernel,ramdisk}`（build-payload 中间物） | **保守候选**，与 g5 差别 = cmdline 更精简 + `manifest.json` 增固件字段 |
| `work/runs/g6-b-wifi/` | 56 MB | 同上，`cmdline.txt` 换成 `wifi_mac=…` | 带 wifi 候选；`boot-equuleus.img`/`loader.efi`/`root.apfs`/`flashboot.apfs` 与 g6-a **逐字节相同**，只有 `payload.bin`+`cmdline.txt`+`manifest.json` 不同 |
| `work/runs/h1-real-dtb/` | 6.8 MB | `boot-equuleus.img`(6,555,648) + `equuleus-real.dtb` + `SHA256SUMS` | **最后一次上机用的就是这个目录的镜像**；无 flashboot/payload（上机时借用 g6-a 的） |

> 结论：**boot 镜像只有两个版本**（`8f34e2f7…` dipper-DTB 版 / `abadc77e…` 真实-DTB 版）；payload 只有三种（g5/g6-a/g6-b），差别仅在 cmdline 与 wifi 固件是否内嵌。

---

## 3. 必留的备份（回退依据，任何清理都不能碰）

| 备份 | 路径 | 大小 | 覆盖范围 / sha256 | 用途 | 一行恢复命令 |
| --- | --- | --- | --- | --- | --- |
| GPT 两阶段基线 | `work/8ud-baseline/g2-backup/` | 1.2 GiB | `g2-head.img` 139,264 B `7ddd1af4…b3f2`（LBA 0..33）、`g2-tail.img` 139,264 B `ba83b154…28fb`（LBA 30037982..30038015）；另有 `pre/`、`g3-patched/`（改后预期 + 4 个待写 LBA blob）、逐步骤日志 | **撤 G2+G4a 回出厂布局**（userdata 恢复 113.09 GiB、删 darwin） | `dd if=g2-head.img of=/dev/block/sda bs=4096 skip=1 seek=1 count=1 conv=notrunc`（另 3 条见 `pending-report.md §6.1(b)`） |
| userdata 原始字节 | `work/8ud-baseline/g2-backup/userdata-first89g.img.gz` | 1,281,315,778 | 前 91,392 MiB（95,831,457,792 B）原始字节；gz sha `a296feb5c721608b959188bce4116b8d6baef7e817e23174baef60677a1865c2`；`gzip -t` PASS、前 100 MiB 与设备逐字节一致 | **数据抢救**（FBE 的 key 不在备份内，见 U14） | `gzip -dc userdata-first89g.img.gz \| adb -s <DEVICE_SERIAL> shell "dd of=/dev/block/sda21 bs=1M"`（recovery uid=0） |
| darwin 分区新建前后 | `work/8ud-baseline/g4a-backup/` | 1004 KiB | `pre-head.img` `8f6ee35a…de566b65`、`pre-tail.img` `f031a18a…9adfe57`（= G2 的 post，双向交叉验证成立）、`post-head.img` `95500a93…a1d3`、`post-tail.img` `b5915b63…11dff`、`write/lba*.bin`、`patch_darwin.py`/`gpt_lib.py`/`g0_assert.py`、`logs/` | **只撤 G4a**（删 darwin、保留 89.09 GiB userdata）——最常用 | `dd if=pre-head.img of=/dev/block/sda bs=4096 skip=1 seek=1 count=1 conv=notrunc` + 备份头/条目按 `pending-report.md §6.1(a)` 四条写回 |
| Android boot 全量 | `work/8ud-baseline/boot-backup.img` | 67,108,864 | sha256 `0de4cd55dd19680fb764cdbea0cefa528ccb5589901fa6cb4d69ea7cd1225559`（主机/设备双向一致）；原镜像 = `ANDROID!` v1、page size 4096、os 17.0.0/2026-11、含 `AVBf` footer | **当前唯一能把设备救回 Android 的材料** | `adb push boot-backup.img /tmp/ && adb shell "dd if=/tmp/boot-backup.img of=/dev/block/sde45 bs=1M; sync"` → 读回 sha 必须 `0de4cd55…1225559` |
| 备份清单/断言 | `work/8ud-baseline/g2-backup/BACKUP-MANIFEST.md`、`g4a-backup/SHA256SUMS`、`g4a-backup/g0_assert.py` | ~10 KiB | 含每条 sha 与生成命令 | 恢复前后逐字节校验依据 | `sha256sum -c SHA256SUMS`（在各自目录内） |

> **恢复纪律**：所有 `dd` 写块设备必须在 **recovery + uid=0** 下做；Android 内 adbd 是 `uid=2000(shell)`，写不了块设备。回退 GPT 的副作用（fs 小于分区 = 合法状态）见 `pending-report.md §6.1(b)`。

---

## 4. 文档与证据（必留）

### 4.1 基线采集类

| 文件 | 用途 |
| --- | --- |
| `facts.md` (24 KB) | 8UD 只读实机基线：块设备/分区/内存/固件/权限全表，双 LBA 口径对照 |
| `diff-vs-dipper.md` (9.6 KB) | equuleus vs dipper 逐项差异（含 `verifiedbootstate=orange`、`flash.locked` 矛盾项 → U6） |
| `recovery-authoritative.md` (25 KB) | recovery(uid=0) 直读字节：GPT 头/条目 CRC、`last_usable=N−6`、ext4 超级块、FBE 判定 —— **权威基线** |
| `correction-lba-units.md` (30 KB) | 纠正 LBA 单位（4096 B/LBA）与 dipper patch `BLOCK_DARWIN_*` 口径 |
| `raw/`（72 文件，428 KiB） | 上述报告的原始 `adb shell` 输出（`20261201T13*.txt`、`recovery_20261201T14*.txt`） |
| `gpt-authoritative/`（316 KiB） | `sda-head.img`/`sda-tail.img`（G0 原盘 GPT 字节）+ `gpt-table.tsv` + `parse_gpt.py` + 解析输出 |

### 4.2 分区变更类

| 文件 | 用途 |
| --- | --- |
| `g2-report.md` (10 KB) | G2 执行记录：`/data` 缩容 113.09→89.09 GiB + 原地改 userdata `last_lba` |
| `g2-verify.md` (7.4 KB) | G2 独立只读复核（两轮重启后 GPT 未被扩回） |
| `g4a-report.md` (11 KB) | G4a：新增 `darwin`（idx22）GPT 条目，其余 21 条与 fs 未变 |
| `d1-flash-darwin-report.md` (12 KB) | D-1：`fastbootd flash darwin` 成功（subtotal 30/30 sparse OKAY），分区几何未变 |
| `g2-backup/*.log`、`g4a-backup/logs/*.log`、`d1-flash*.log/start`、`d1-readback*.log` | 每次写入的设备侧/主机侧原始输出（含 sha 断言） |

### 4.3 构建类

| 文件 | 用途 |
| --- | --- |
| `g4b-report.md` (9.7 KB) | G4b 阶段 1：hackios 源码树 + dipper patch + equuleus 6 常量落位 |
| `g4b-build-report.md` (12 KB) | G4b 阶段 3：构建 `loader.efi` + equuleus UEFI → `boot-equuleus.img`（端到端 29 s，rc=0） |
| `g4b-artifact-verify.md` (17 KB) | G4b 产物独立复核（FD `FvLength=0x700000`、FFS 85 个、身份 PCD、XNUP 头） |
| `g5-kernel-report.md` (11 KB) | G5：XNU 内核构建（7 分钟，零错误），常量反汇编验证 |
| `g5-payload-report.md` (5.0 KB) | G5：userland → payload 打包，XNUP 首次有内容 |
| `g6-candidates-report.md` (9.2 KB) | g6 A/B 两候选的生成命令与 sha 差异（唯一差别 = wifi 固件/cmdline） |
| `token-semantics.md` (15 KB) | dipper 33 项默认 token 在 8UD 上的真实语义（结论：全部保持默认） |
| `panel-resolution-verify.md` (22 KB) | 面板实测分辨率 + `fb_native` 语义（关系到 `fb_native=2` 是否正确） |
| `zap-mdt-analysis.md` (16 KB) | `a630_zap.mdt` 差异是否导致 A630 ZAP 认证失败（结论：不阻塞） |
| `uefi-base-investigation.md` (32 KB) | `UEFI_BASE=0xCE000000`/`UEFI_SIZE=0x00700000` 对 equuleus 是否成立（A：成立）+ 发现 append-DTB 是 dipper |
| `loader-dipper-string-analysis.md` (31 KB) | loader 内唯一 `dipper` 字符串的用途与「不能改名」结论（内核 gate，改名永久失去音频） |
| `darwin-img-plan.md` (16 KB) | `darwin.img` 可否复用 dipper 产物 + 实建记录（全成员无 SDM845 固件） |
| `darwin-partition-spec.md` (19 KB) | darwin 的 GPT 身份与 8UD 最小改动集（只读调研） |
| `dtb-fix-report.md` (13 KB) | H 任务：用真实 equuleus DT 替换 dipper 副本，重建 FD/boot img（**DTB bug 修复的收口报告**） |
| `i1-boot-test-with-real-dtb.md` (9.6 KB) | I 任务：真实 DTB 版首次上机（**结论：与 dipper DTB 版完全一致 ⇒ DTB 不是根因**） |
| `f1-boot-test-report.md` (19 KB) | F 任务：dipper DTB 版首次上机 + 三种 fastboot 实现证据 + 恢复流程实跑 |
| `edk2-check.md` (7.1 KB) | G1：上游 `edk2-sdm845` 是否有 equuleus port（有，但是半成品骨架：dsc 只 4 行差异、DTB 与 dipper 相同） |
| 日志：`h-build.log` (136 KB)、`dtc-fs.warn.log` (272 KB，1920 warning/0 error)、`g4b-prepare.log` (14 KB)、`work/hackios/logs/`（~980 KB） | 构建原始日志（复现时对照） |
| 补丁：`work/edk2/{basetools-genfw-reloc,basetools-lds-arrays,equuleus-dsc}.patch`、`work/hackios/{build-equuleus-loader-uefi.sh,build-payload-equuleus.diff,equuleus-params.diff,EQUULEUS-PARAMS.md,xnu-env.sh,xnu-build.sh,g4b-preflight.sh,mkxnuimg.py}`、`work/host-bin/{cc,gcc,cross/,clang-ios/}` | 让构建可重放的关键补丁与 shim（**必留**，缺了重建不复现） |

### 4.4 交接类

| 文件 | 用途 |
| --- | --- |
| `pending-report.md` (71 KB) | 交接总报告：一页速览、阶段 P1–P11、决策记录、踩坑、待办 T1–T6、回退手册 §6、事实/UNKNOWN §7 |
| `ios-download-plan.md` (26 KB) | iOS 侧下载清单/来源/校验/空间核算（计划书，已执行完毕） |
| `edk2-check.md` | 见 4.3（同时是交接依据：上游起点在哪） |
| `work/2026-12-01_会话压缩摘要.md` (8.5 KB) | 上一会话压缩摘要（12:50–13:07 的侦察阶段，说明移植工作当时尚未开工） |
| `work/ios-download/DOWNLOAD-REPORT.md`、`work/ios-download/SHA256SUMS`、`work/ios-download/fetch-results.json`、`work/hackios/build-env-report.md` | 下载与构建环境的取证材料 |

---

## 5. 临时 / 中间物（**建议清理，本次不删**）

| 路径 | 占用 | 可安全重建？ | 重建命令 / 说明 |
| --- | --- | --- | --- |
| `work/images/rootfs.apfs` | 5.3 GiB | ✅ 可（33 s） | 从 `darwin.img`/`rootfs.dmg` 重新抽取：`darwin-img-plan.md §4`（`darwin.img` 内 APFS 卷导出） |
| `work/ios-download/ipsw/iPhone10,3,iPhone10,6_16.5_20F66_Restore.ipsw` | 5.8 GiB | ✅ 可（重下，需网络 + 校验 sha） | `python3 work/ios-download/fetch_all.py`（`ITEMS` 已修复，见 `pending-report.md §4-7`） |
| `work/ios-download/toolchain/`（`iOSToolchain-x86_64.tar.xz` 82 MB、`MacOSX13.3.sdk.tar.xz` 56 MB、`iPhoneOS16.5.sdk.tar.xz` 17 MB、`linux/`） | 744 MB | ✅ 可重解包（压缩包在则更省） | `tar -xJf …`（解包到 `work/host-bin/clang-ios/` 等） |
| `work/ios-download/sdks/iPhoneOS16.5.sdk/` | 222 MB | ✅ 可重解包 | `tar -xJf toolchain/iPhoneOS16.5.sdk.tar.xz -C sdks/` |
| `work/hackios/xnu-deps/`（`build/` 571 MB + `sdk`/`MacOSX13.3.sdk`/`tcsh`/`mm_bootstrap_cmds`） | 674 MB | ⚠️ 半可（`build/` 是 XNU 的 host 工具，重建 3–8 分钟） | `work/hackios/build.sh` 会重建 |
| `work/hackios/xnu-src/xnu-8796.121.2/BUILD/` | 425 MB | ✅ 可（内核构建 7 分钟，24 核） | `bash work/hackios/xnu-build.sh`（日志 `work/hackios/logs/g5-kernel-*.log`） |
| `work/edk2/workspace/Build/`（`FV/` 545 MB 含 `RELEASE_CLANG38/AARCH64/*.efi`、`Ffs`） | 545 MB | ✅ 可（端到端 29 s） | `bash work/hackios/build-equuleus-loader-uefi.sh` —— **注意**：重建会覆盖 `FV/SDM845_UEFI.fd`，删前先另存 sha `744efb08…` 的那一份 |
| `work/hackios/ios165/`（`rootfs.dmg` 4.5 G、`rootfs` 2.9 G、`20F66__iPhone10,3_6` 2.6 G、`cryptex-os.dmg` 2.6 G、`rootfs.slt` 196 M、`cryptex*`） | **13 GiB** | ⚠️ 可但昂贵（须重解 IPSW，数十分钟 + 需 `ipsw` 工具链） | 由 `fetch_all.py` 产物 + `work/hackios/tools/` 解包脚本重建；**建议等移植收官后再清** |
| `work/runs/g5-equuleus-payload/` + `work/runs/g6-b-wifi/` | 112 MB | ✅ 可 | 只保留 `g6-a-conservative/`（唯一完整推荐候选）+ `h1-real-dtb/` 即可；g5/g6-b 的 boot/loader/root/flashboot 与 g6-a **逐字节重复**，只多 `payload.bin`+`cmdline.txt`，可先留 `payload.bin` 两份再删其余 |
| `work/runs/g6-a-conservative/out/`（`kernel` 6.5 MB、`ramdisk` 1 B） | 6.3 MB | ✅ 可（payload 打包中间物） | `python3 tools/build/build-payload.py --boot-img … --out …` |
| `work/ios-download/sources/`（`freebsd-15.1-src.txz` 242 M、`linux-7.0.14.tar.xz` 150 M、`mesa-25.0.7.tar.xz` 45 M） | 436 MB | ✅ 可重下 | `fetch_all.py` |
| `work/8ud-baseline/dtdump/`（18,763 文件，apparent 215 KB / 占块 68 MB） | 68 MB | ✅ 可（`adb` 只读 30 s，但当前设备卡 logo **拿不到**） | `adb pull /proc/device-tree` → `dtc -I fs -O dtb`；**recovery/Android 可启时才能重抓**，故暂留 |
| `work/images/rootfs-extraction.log`（0 B）、`work/darwin-build/logs/`、`work/darwin-build/tools/`、`work/darwin-build/work`（symlink） | <1 MB | ✅ | 抽取日志 |
| `tmp/pi-github-repos/runtime-tUh3Gc/…`（dipper-xnu @`5fcd752`）4.0 MB、`tmp/pi-github-repos/runtime-m46R4x/…`（kcxt/edk2-sdm845 @`d7fa8bd`）33 MB、`tmp/edk2-sdm845-check/repo`（edk2-porting/edk2-sdm845 @`e195262`）142 MB | 179 MB | ✅ 可（`git clone --depth 1`） | 见 `edk2-check.md §来源`；dipper-xnu 同时是 `darwin.img` 的参考来源 |
| `work/8ud-baseline/{h-build.log,dtc-fs.warn.log}` 之外的散日志（`g2-backup/*.log`、`g4a-backup/logs`） | ~1 MB | ❌ 不可重建 | **证据，不要删** |
| `work/images/darwin.img`（若 darwin 分区已确认可挂载） | 7.8 GiB | ⚠️ 可（重取/按 plan 重建，sha 已知 `9efb156f…`） | `darwin-img-plan.md`；**在 iOS 能起之前不建议删** |

**可回收空间估算**

| 档 | 内容 | 合计 |
| --- | --- | --- |
| A：低成本可重建（几乎无风险） | rootfs.apfs 5.3 + ipsw 5.8 + toolchain 0.73 + sdks 0.22 + xnu-deps 0.66 + xnu-src/BUILD 0.42 + edk2 Build 0.53 + sources 0.43 + dtdump 0.07 + runs 重复 0.11 + tmp clone 0.18 | **≈ 14.4 GiB** |
| B：大件但昂贵（建议收官后再清） | `work/hackios/ios165/` 13 GiB + `work/images/darwin.img` 7.8 GiB | **+20.8 GiB** |
| 合计 | `work/` 38 GiB 中 | **≈ 35 GiB 可回收，剩 ~3 GiB**（8ud-baseline 1.4 G 中备份 1.28 G + 文档；hackios 源码/补丁；edk2 源码） |

---

## 6. 三次 UEFI 引导尝试的结论对照表

| # | 镜像 | append-DTB | flash 结果 | USB 枚举 | 结论 |
| --- | --- | --- | --- | --- | --- |
| 1 | `work/runs/g6-a-conservative/boot-equuleus.img`（6,567,936 B，`8f34e2f7…`） | **dipper**：494,189 B `54dac879…`，`model="Xiaomi … Dipper new P1 v2.1 cn"`、`board-id=0x33(51)` | fastbootd `flash boot`：`Sending OKAY 0.158s` / `Writing OKAY 0.039s`，exit 0 | 5 分钟 11 个时间点（t+15…300 s）`fastboot`/`adb`/`lsusb` **全空**；主机 kernel 仅 1 条 `USB disconnect` | **分支 C**：卡米 logo，BootShim 之后未跑到 UEFI USB 初始化；已按字节恢复 boot 并回 Android |
| 2 | `work/runs/h1-real-dtb/boot-equuleus.img`（6,555,648 B，`abadc77e…`） | **equuleus 真实**：480,677 B `51f75a86…`，`model="Xiaomi Technologies, Inc. Equuleus MP v2.1"`、`board-id=0x4f(79)` | fastbootd `flash boot`：`Sending OKAY 0.157s` / `Writing OKAY 0.038s`，exit 0；`partition-size:boot=0x4000000` | 8 分钟 10 个时间点（t+15…500 s）全空，无 adb 回落；`lsusb` 前后 diff = `NO USB CHANGE` | **与第 1 次完全一致 ⇒ DTB 的 model/board-id 不是根因**；设备自此**未恢复**（卡 logo） |
| 3 | 任务书记为「同 2 重试」 | 同 2 | — | — | **证据缺口**：仓库内可查证的 `fastboot flash boot` 实记录只有 **2 次**（`tmp/pi-bash-*.log` 各 1 次命中；f1=第 1 次、i1=第 2 次）。若确有第 3 次，其日志/报告未落盘，需补 |

> 另记：两条「`fastboot boot` 临时引导」均**未真正进入引导**（不构成 UEFI 尝试）：abl 上 `Sending FAILED (Write to device failed)`、连接掉线；fastbootd 上 `Booting FAILED (remote: 'Unrecognized command boot')`。

**三种 fastboot 实现 / 命令的可用性矩阵**

| 实现 | USB PID | `getvar` | `flash` | `boot`（临时引导） | 可用性 |
| --- | --- | --- | --- | --- | --- |
| abl bootloader | `18d1:d00d` | 挂死/超时（前序实测） | `partition size: 0`（`flash darwin` 报错） | 6 MB 传输即 `FAILED`，设备随即掉线 | **不可用**。纪律：不再向 abl 发任何 fastboot 命令 |
| fastbootd | `18d1:4ee0` | ✅ `partition-size:boot=0x4000000` | ✅ `boot`(2 次)/`darwin`(sparse 30/30) 全部 OKAY | ❌ `Unrecognized command boot` | **唯一可用路径**（`adb reboot fastboot` → `fastboot flash`）；无临时引导能力 |
| adb（Android / recovery） | `18d1:4e11` / recovery | — | — | — | Android 侧 `uid=2000(shell)` **写不了块设备**；recovery 侧 `uid=0(root)` 可 `dd` 直写（所有备份/恢复都走这条路） |

---

## 7. 当前未解决的技术问题（供后续接手）

1. **UEFI 是否真的起来了？没有任何直接观测。** 两次上机均为「米 logo + USB 零枚举 + 无 adb 回落」；屏幕无人观测。USB 零枚举说明**连 UEFI 的 USB 初始化都没到**（若是面板/时钟表错，USB 通常会枚举）。⇒ **不是 DTB 单一问题**（第 6 节 #2 已证）。
2. **最大怀疑：GenFw 被本地补丁「跳过 `r_info==0` 占位重定位」后，可能漏掉了真实 fixup。** 依据：`work/edk2/basetools-genfw-reloc.patch` 在 `Elf64Convert.c` 的 `WriteSections64`/`WriteRelocations64` 两处 `continue` 掉 `r_info==0` 的项（原为 `ERROR 3000: Bad definition for symbol '<unknown>'@0` 而加）；若 LLD 22 的占位项里含有本应处理的段相对重定位，PE 映像拷到 `0xCE000000` 后 `br x5` 一跳即飞 —— **与「BootShim 之后立刻死」的现象完全吻合**。此怀疑尚未用任何实验证伪。
3. **用户关键信息（口述，未落盘，无仓库证据）：他曾在这台 8UD 上刷过 WoA（Windows on ARM）**。⇒ 上游 `edk2-sdm845`（`e195262`）对 equuleus 的 UEFI 是**真实可跑**的，`edk2-check.md` 的「半成品骨架」判断只说明 DTB/ACPI/FDF 继承 dipper，不构成硬阻塞。**这直接支持「问题出在我们自己的构建链/补丁，而不是上游不支持 equuleus」**。
4. **待验证清单**
   - 上游 `FdtBlob_compat/equuleus.dtb` 原始状态：上游是否真与 `dipper.dtb` 逐字节相同（`edk2-check.md` 用 md5 相同判定「占位/误拷」）——需与 WoA 可用镜像的行为对照。
   - GenFw 修补的影响面：对同一份 `SDM845_UEFI.fd` 做「打补丁 / 不打补丁」构建对照，比较 FFS 内各模块的 relocation table 差异（`FVMAIN.Fv` 已解压，可直接 diff）。
   - 是否存在可比对的 WoA 镜像（同一台机器曾跑通）：其 `boot.img` 的 header 参数（page size 4096 / os_version 17.0.0 / `AVBf` footer）与 `UEFI_BASE`/FD 尺寸，是最强的旁证。
   - QEMU 旁路（`work/hackios/qemu/run.sh`）：先证明 FD 本身能启动，把「FD 内容问题」与「设备侧加载地址问题」分离（`f1-boot-test-report.md §6` 诊断 4）。
   - `f1-boot-test-report.md §6` 的其余候选：page size 4096 + AVB footer 对齐、`UEFI_BASE` 重定位（`uefi-base-investigation.md` 结论 A 认为无需改）。
5. **下一次尝试前的必做项**
   - 先把 `boot` 恢复成 `boot-backup.img` 并读回校验（设备现在不可用）。
   - 不要在 abl 上做任何操作；只走 `adb reboot fastboot` → fastbootd。
   - 上机前先在主机侧完成「GenFw 对照构建 + FV relocation diff」；若确认补丁漏 fixup，改补丁并重建后再上机，避免第三次盲刷。
   - 上机必须有人在场看屏幕（区分「米 logo 后黑屏」与「出现 UEFI 文字菜单」）。
   - `dtbo` 不需改（`sde37` 未动）；`darwin` 内容已就位，重启不影响。
   - 上机后若仍失败，立即用 §8 流程回退，不要再连刷。

---

## 8. 设备恢复指引（当前设备卡 logo，USB 全静默）

```bash
# 用户：长按电源 10-15s 强制关机 → 关机瞬间按「音量上 + 电源」进 recovery
#      （若进米兔 fastboot 画面 = 按成了音量下，长按电源重来；不要在 abl 里发任何 fastboot 命令）

# 0) 确认在 recovery（期望 <DEVICE_SERIAL>  recovery）
adb devices -l

# 1) 推送备份并写回（recovery 里 /tmp 是 tmpfs，重启即丢）
adb -s <DEVICE_SERIAL> push work/8ud-baseline/boot-backup.img /tmp/boot-backup.img
adb -s <DEVICE_SERIAL> shell "dd if=/tmp/boot-backup.img of=/dev/block/sde45 bs=1M; sync"

# 2) 读回校验（必须 0de4cd55…1225559）
adb -s <DEVICE_SERIAL> shell "dd if=/dev/block/sde45 bs=1M count=64 2>/dev/null | sha256sum"

# 3) 回 Android
adb -s <DEVICE_SERIAL> reboot
#    回来后确认：adb -s <DEVICE_SERIAL> shell getprop sys.boot_completed   → 1
#                adb -s <DEVICE_SERIAL> shell 'cat /sys/block/sda/sda21/size; cat /sys/block/sda/sda22/size'
#                → 186826752 / 50331608（= userdata 89.09 GiB + darwin 24.00 GiB 仍完好）
```

> 该流程在 f1 中已实跑通一次（写入/读回 sha256 双向一致），可直接复用。`boot` = `/dev/block/sde45`（设备实测 `by-name/boot -> sde45`），分区 64 MiB。