# 无人值守阶段交接报告（pending-report）

- 设备：Xiaomi Mi 8 UD / `equuleus` / serial **`<DEVICE_SERIAL>`**（SDM845，A-only，retrofit 动态分区）
- 报告生成：2026-12-01（纯主机只读汇总；本轮**未执行 adb / fastboot**，**未跑任何构建**，唯一写入即本文件）
- 修订（2026-12-01 17:00 后，G5 阶段）：修正「内核未开始」「build-payload.py 硬编码 boot-dipper.img」两处**因时序导致的过时信息**（内核实际已建成、脚本已参数化），并补入 userland 构建与 payload 打包两阶段（§2 P10/P11）。修订同样为纯主机只读 + 本文件写入。
- 读者定位：**你离开后回来接手的人**。只读这一份即可知道「现在处于什么状态、产物在哪、下一步敲什么命令、出事怎么退」。
- 证据原则：正文所有数字均出自本仓库已有报告/日志（逐条给路径）；取不到的写 **UNKNOWN** 并给原因，不猜。

---

## 1. 一页速览

### 1.1 一句话现状

**iOS 16.5 已在 equuleus 上完整运行（锁屏 + 主屏幕 + 触摸），Wi-Fi 待启用** —— 生效镜像为 `work/runs/yy1-stage0-md0/boot-equuleus-yy1.img`（21,663,744 B，sha256 `1d438db89e17682ff399d411b70dabcdb46ed74b98588358e6888e4f9115c636`），用户实机确认锁屏界面（时间、日期）、主屏幕（App 图标）、显示（无花屏/闪烁/颜色异常）与触摸全部正常；Wi-Fi 不可用（预期内，payload 未启用 `--wifi`）。**完整记录见 `MILESTONE-ios-booted.md`**（五个关键修复 + 一个 APFS 隐藏 bug + 完整启动链 + 产物 sha256 + 回退方法）。此前两个状态均已被取代：22:26 的「XNU 内核启动（只有内核日志）」见 `MILESTONE-xnu-booted.md`，18:33 的「三次引导全失败」仅作历史留档。`boot` 分区当前为 yy1 镜像，回退见 `boot-backup.img`（67,108,864 B，`0de4cd55…1225559`）。

> ⚠️ **以下两段（DTB / UEFI 构建层怀疑）为 18:33 的历史推理，早已被 22:26 与 23:44 两轮里程碑结论取代**：真因是「工具链 lld 伪重定位」+「XNUP payload 为空」+「ramdisk/stage0/双卷容器」三项，见 `MILESTONE-xnu-booted.md` 与 `MILESTONE-ios-booted.md`。DTB 与 `basetools-genfw-reloc.patch` 相关结论仅作历史留档，勿据此重跑。

**DTB bug 已修但不足**：`FdtBlob_compat/equuleus.dtb` 原本是 dipper 副本（`54dac879…`），已替换为设备真实 DT（`51f75a86…`，`board-id=0x4f`）并重建 FD/boot img；但真实 DTB 版（`abadc77e…`）上机现象与 dipper DTB 版（`8f34e2f7…`）**完全一致**（8 分钟 10 个时间点 USB 全空）⇒ **DTB 的 model/board-id 不是根因**。**瓶颈已收缩到 UEFI 构建层**：最大怀疑是本地 `basetools-genfw-reloc.patch` 让 GenFw 跳过 `r_info==0` 占位重定位，可能一并丢掉了真实 fixup，使映像拷到 `0xCE000000` 后 `br x5` 一跳即死（与「米 logo 后立刻静默」吻合，尚未证伪）。待验证项与下一次上机前的必做项见 `ARCHIVE-MANIFEST.md §7`。全部文件索引见 `work/8ud-baseline/ARCHIVE-MANIFEST.md`。

### 1.2 设备当前状态表（GPT / userdata / darwin 的确切 LBA 与容量）

依据：`recovery-authoritative.md` §1–§4（G0 基线，root@recovery 直读字节）、`g2-report.md` §4、`g4a-report.md` §5。LBA 单位 = **4096 B/LBA**（三重证据见 §7.1）。

| 项 | 值 |
| --- | --- |
| 盘 `/dev/block/sda` | 240,304,128 × 512 B = **123,035,713,536 B**；4K LBA 总数 **N = 30,038,016**；逻辑/物理扇区均 4096 |
| GPT `first_usable_lba` | **6** |
| GPT `last_usable_lba` | **30038010**（= **N−6**，出厂 Qualcomm 布局，**不是** N−3） |
| `partition_entry_lba` | 主头 → **2**；备头 → **30038011**（= N−5，非标准 N−2） |
| 备份 GPT 头位置 | **LBA 30038015**（= N−1） |
| `num_partition_entries` / `sizeof_entry` | **32** / **128**（条目数组只占 1 个 4K LBA） |
| `partition_entries_crc32` | **0x324d3cc1**（主/备相等，G4a 后）；G2 后为 `0xaf9a98f2`；G0 为 `0x1037001e` |
| `header_crc32` | 主 **0x70f31a81** / 备 **0xd3627257**（均自校验 PASS） |
| `disk_guid` | `14ea3f12-81fb-97cf-248d-72acfc39d582`（三轮均未变） |
| **userdata**（idx 21） | LBA（4K）**393216 … 23746559**；23,353,344 LBA = **95,655,297,024 B = 89.09 GiB**；type `1b81e7e6-f50d-419b-a739-2aeef8da3335`、unique `7b41390e-…`、attrs 0、name `userdata`（除 last_lba 外全部未变）；内核视图 `sda21` start **3145728** / size **186,826,752**（512 口径） |
| userdata 文件系统 | **ext4**（`s_magic=0xEF53`），块大小 4096，**23,353,344 blocks**，state clean；`df -h /data` = **87G**（1.6G used / 81G avail）；`stat -f` blocks 22,841,272、inodes 5,840,896（原地缩容，未重建：旧文件 `/data/local/tmp/libaudioroute.so` 2026-11-23 仍在） |
| 加密 | **FBE**（`ro.crypto.state=encrypted`、`fileencryption=ice`、`/data` 直接挂在 sda21 裸分区、无 FDE footer） |
| **darwin**（idx 22） | LBA（4K）**23746560 … 30038010**（末 LBA = LastUsable）；**6,291,451 LBA = 25,769,783,296 B = 24.00 GiB**；type `7c3457ef-0000-11aa-aa11-00306543ecac`（Apple APFS）、unique **`3cdc8b69-b6e7-4b79-af24-872059ea940b`**、attrs 0、name `darwin`（UTF-16LE）；内核已识别：`sda22` start 189,972,480 / size 50,331,608（512），`by-name/darwin -> /dev/block/sda22` |
| darwin **内容** | **空**：未格式化、未写 cryptexes、未写 darwin.img 任何一个字节 |
| 尾部保留区 | LBA 30038012 / 30038013 = 全零；LBA **30038014** = 一份**陈旧**条目数组（sha `4eb3de9b…`，其 userdata first=26607616，比现状低 26,214,400 LBA = 恰好 100 GiB）；**三轮改写均未触碰这 3 个 LBA** |
| 当前 GPT 镜像（可取回比对） | `g4a-backup/post-head.img` sha256 `95500a93947590c680220d31d4313ff423f751c92a0028d2e74229e94415a1d3`；`post-tail.img` sha256 `b5915b63103792a5ae18b6819dc3ac1de3307411bbfa3ce19076ce17b6b11dff` |
| 设备运行态（最后一次记录） | 2026-12-01 15:46：`adb devices` = `<DEVICE_SERIAL> device`（**Android 17，非 recovery**），`sys.boot_completed=1`，`ro.build.version.release=17`，RW_OK；**本轮无 adb，故「此刻」的设备状态 UNKNOWN**（见 §7.2 U13） |

### 1.3 产物清单表（路径 / 大小 / sha256 / 状态；sha 均为本轮 `sha256sum` 实跑或报告原文）

| # | 路径（相对 `<WORKSPACE>`） | 大小 (B) | sha256 | 状态 |
| --- | --- | --- | --- | --- |
| 1 | `work/images/darwin.img` | 8,365,539,328 | `9efb156f417e32b6f92d709af33c0e8e584693c3fbd29eaf139b57eee3735560` | **就绪，未写入设备**；与 dipper 参考摘要逐字节相同 |
| 2 | `work/images/rootfs.apfs`（打包中间件，5.24 GiB） | 5,628,755,968 | — | 可删（重跑 33 s 可再生），**未删** |
| 3 | `work/edk2/boot-equuleus.img` | 6,567,936 | `8f34e2f7dcc99dd8bb9d4999edf7b4a301d9a1a5f86e7d7892de82b6702b18aa` | **就绪，未做过任何真机/QEMU 引导** |
| 4 | `work/hackios/xnuloader/loader.efi` | 72,704 | `cc4e117c07def788d9de97a5214e0fbbc02a4a7461d5fbb7d272fd0d9debe362` | 就绪（PE32+ ARM64） |
| 5 | `work/packages/XnuLoaderPkg/Binary/loader.efi` | 72,704 | 同 #4（同一文件） | 发布副本 |
| 6 | `work/packages/xnuloader-usb.bin` | 72 | `e2e38c866d075868b9bbf54333c862599479a77ea933b6930ba94008ac8dc41d` | 就绪（仅 `usb=1` 标记，可复现） |
| 7 | `work/edk2/workspace/Build/equuleus/RELEASE_CLANG38/FV/SDM845_UEFI.fd` | 7,340,032 | — | 就绪（= FD_SIZE 0x700000） |
| 8 | `…/FV/FVMAIN_COMPACT.Fv` | 7,340,032 | — | 就绪（= FD 内容） |
| 9 | `work/edk2/equuleus-dsc.patch` | 1,356 | — | 就绪（3 组增量；`prepare.py` 重跑后必须重打） |
| 10 | `work/hackios/equuleus-params.diff` | 198,831 | — | 就绪（SECTION 0 = 6 常量改动，可复用重打） |
| 11 | `work/hackios/build-equuleus-loader-uefi.sh` | 25,400 | — | 就绪（一次性构建入口，29 s，带 preflight） |
| 12 | `work/8ud-baseline/g2-backup/g2-head.img` | 139,264 | `7ddd1af444425008a89aaa1e4aae57baa7d2e396452f62899692fd178355b3f2` | G0 基线（LBA0..33） |
| 13 | `work/8ud-baseline/g2-backup/g2-tail.img` | 139,264 | `ba83b154fe16277792ef8538b641360177f9db3324f1cad53df2e5b7d5a228fb` | G0 基线（LBA30037982..30038015） |
| 14 | `g2-backup/post-head.img` / `post-tail.img` | 139,264 ×2 | `8f6ee35a76221c2a3ac8e38bbdfa84aee728f00b777c78d916fc1378de566b65` / `f031a18a52de13125215a66668766dec67c7017a65ce46446a5fd96d69adfe57` | G2 收尾态（= G4a 的 pre，已交叉验证） |
| 15 | `g2-backup/userdata-first89g.img.gz` | 1,281,315,778 | `a296feb5c721608b959188bce4116b8d6baef7e817e23174baef60677a1865c2` | userdata 前 89.09 GiB 备份（`gzip -t` rc=0；只覆盖前 91,392 MiB，见 §6.2） |
| 16 | `g2-backup/patch_gpt.py` | 13,208 | — | G2 用的 GPT 改写/校验脚本（patch/verify 双模式，23 项前置断言） |
| 17 | `g4a-backup/pre-head.img` / `pre-tail.img` | 139,264 ×2 | `8f6ee35a…` / `f031a18a…` | **G4a 写前备份 = 撤销 darwin 分区的首选材料** |
| 18 | `g4a-backup/post-head.img` / `post-tail.img` | 139,264 ×2 | `95500a93…` / `b5915b63…` | 当前盘面读回镜像（28/28 断言 PASS） |
| 19 | `g4a-backup/write/lba1.bin`、`lba2.bin`、`lba30038011.bin`、`lba30038015.bin` | 4096 ×4 | `76028eef…` / `5cd83ba6…` / `5cd83ba6…` / `6c48b274…` | G4a 实写 blob（与 dryrun 产物逐字节相同） |
| 20 | `g4a-backup/patch_darwin.py`、`gpt_lib.py`、`g0_assert.py`、`SHA256SUMS` | 14,054 / 3,858 / 3,682 / 1,082 | 见其 `SHA256SUMS`（13 项 `sha256sum -c` 全过） | 可复现改+校验链 |
| 21 | `work/ios-download/ipsw/iPhone10,3,iPhone10,6_16.5_20F66_Restore.ipsw` | 6,165,698,198 | `c1091c401f67e3aa7cdfeb2cc19e6c79be3c957aae4e097a019e9ccea07d52f2` | COMPLETE（上游摘要一致） |
| 22 | `work/ios-download/toolchain/iOSToolchain-x86_64.tar.xz` | 86,163,280 | `a72a7a577e2fbe2838b6b5e9c72034fa7d114af96f0e1d4b016f18730ce4056e` | COMPLETE，**已解包** → `work/ios-download/toolchain/linux` + `sdks/`（`THEOS=work/ios-download`，见 §2 P10） |
| 23 | `toolchain/iPhoneOS16.5.sdk.tar.xz` / `MacOSX13.3.sdk.tar.xz` | 17,446,920 / 59,089,188 | `5e0fd3f0…958202fb`（**本机实测，无上游摘要**）/ `518e35ea…091e34be` | COMPLETE；iPhoneOS16.5.sdk **已解包**到 `work/ios-download/sdks/`（P10 断言只用到它），MacOSX13.3.sdk **仍未解包**（内核链未用到） |
| 24 | `sources/linux-7.0.14.tar.xz`、`freebsd-15.1-src.txz`、`mesa-25.0.7.tar.xz` | 157,262,664 / 253,039,000 / 46,849,080 | 见 `work/ios-download/SHA256SUMS` | COMPLETE（7/7 `sha256sum -c` OK） |
| 25 | `config/firmware-5.bin` | 60 | `fef6539e0127579536bc977be57a90d018b83f2931fedc3a8870fbe38d6c4127` | COMPLETE（WCN3990，`build-userland.sh` 有硬闸） |
| 26 | `work/ios-download/firmware/`：`a630_gmu.bin` `a630_sqe.fw` `a630_zap.mdt` `a630_zap.b02` `crbtfw21.tlv` `crnv21.bin` | 32,768 / 31,980 / 6,684 / 1,968 / 222,988 / 4,591 | `b07f9029…` / `34edacb6…` / **`e1e11d7f…`（≠dipper 声明值）** / `519b5538…` / `2ce84e4d…` / `cf5eef98…` | 就绪（设备侧/主机侧 sha 逐项一致；`sha256sum -c` 6/6 OK） |
| 27 | `work/hackios/xnu-src/xnu-8796.121.2/BUILD/obj/DEVELOPMENT_ARM64_BCM2837/mach.development.bcm2837`（bcm2837 = 参考板的**构建配置名**，不是机型名） | 15,713,184 | `cbef0d080de692c81c4f6b98c15d9998edbf1ccdeb70988ffb4741350fbfb60e` | **内核就绪**（`Mach-O 64-bit arm64`，构建日志 `error:` 0 次） |
| 28 | 同目录 `…/mach.development.bcm2837.unstripped` / `…/mach.development.bcm2837.dSYM` | 19,632,912 / 63 MB | `603d3a220f3258917a3db5def184f70714b82262e2eb5a19762cff981cd3c675` / — | 就绪（符号件 + DWARF 调试包） |
| 29 | `work/hackios/userland/root.apfs` / `work/hackios/userland/flashboot.apfs` | 10,702,848 / 4,194,304 | `dbd85334b495581f8123b8e22463fd3f525ce0fef543a0dc2d4f66bfcb48c4d3` / `13fb98d6204744c1605900165b8a968857b41537e29164e270e373c36c62c486` | 就绪（日志收尾 `Host compilation completed.`） |
| 30 | `work/runs/g5-equuleus-payload/payload.bin` | 26,416,264 | `4f6878bb35bf41fe836e4255e784981be2e2b4df0c97a643675cd82f720b0717` | **就绪，未上机**（XNUP magic `584e 5550`，length 字段 26,416,256 = len−8） |
| 31 | `work/runs/g5-equuleus-payload/`（共 9 文件：含 `kernel.macho` `root.apfs` `flashboot.apfs` `boot-equuleus.img` `loader.efi` `cmdline.txt` `manifest.json` `SHA256SUMS`） | — | 见该目录 `SHA256SUMS` | 就绪（条目 `kernel 15713184 / ramdisk 10702848 / cmdline 127`；**未启用 `--wifi`**） |

> 上表 #27–#31 是本轮修订新增（原报告写这些「未产出」已过时）。**仍然没有**的：设备侧写入（`darwin` 分区仍为空）、任何真机引导记录、`work/runs/g5-equuleus-payload` 以外的 payload 目录、启用 `--wifi` 的 payload 变体。详细见 `g5-kernel-report.md` / `g5-payload-report.md`。

---

## 2. 已完成阶段（按时间顺序）

### P1（13:54–14:00）只读基线采集：把「猜」换成「实测」

- **目标**：在无 root 的 Android 侧把设备事实钉死（分区表、UFS LUN、启动链、硬件节点）。
- **做了什么**：`adb -s <DEVICE_SERIAL>` 固定设备，只用 sysfs / `/proc/interrupts` / `/proc/device-tree` / `getprop`（`dmesg` 被内核策略禁止、`sgdisk -p` 无权限）。
- **关键实测数字**：盘 123,035,713,536 B；逻辑/物理扇区 4096；UFS **6 个 LUN**（sda…sdf）；`sda` 21 个分区；`userdata` start 3,145,728 / size 237,158,360（512）；super 为 **3 块 retrofit**（sde48 + sde47 + sda18 = 5,167,382,528 B，与 `BOARD_SUPER_PARTITION_SIZE` 逐字节相符）；`boot` 64 MiB（sde45）；`dtbo` 8 MiB（sde37），但**本机构建不产 dtbo.img**（走 `Image.gz-dtb` append-dtb）；board-id **0x4f = 79**、msm-id 321 rev 2.1。
- **证据**：`work/8ud-baseline/facts.md`（+ `raw/20261201T13*` 全套原始输出）。
- **踩坑**：① 一次 `adb` 命令因另一台无关设备 `RMX5010` 报 “more than one device” → 全程固定 `-s <DEVICE_SERIAL>`；② `find /proc/device-tree` 不可靠（`*ea8074*` 明明存在却返回空）→ 改用 `ls` 确认，避免把「找不到」当事实。

### P2（14:06–14:11）LBA 口径复核：一个口径错，后面全错

- **目标**：确认 GPT 的 LBA 到底是 512 B 还是 4096 B，以及 dipper 的 `BLOCK_DARWIN_*` 用的是哪个口径。
- **做了什么**：两口径各算一遍全表，逐项比对 sysfs `start/size`；再反推 dipper patch 常量。
- **关键数字**：`N = 240,304,128/8 = 30,038,016`；21/21 个分区的 start 与 size **都能被 8 整除**（880=110×8、1,703,936=212,992×8、237,158,360=29,644,795×8）→ **GPT_LBA = sysfs512/8**。
- **证据**：`correction-lba-units.md`（A.4 表 X vs 表 Y、A.7、B.2–B.5）。
- **当时的遗留（后被 P3 推翻）**：此阶段仍无法直读 GPT 字节，`num_partition_entries` 只能二选一（32 → LastUsable=N−3；128 → N−6），并把 N−3 列为「主推支」。
- **踩坑**：`dd /dev/block/sda` 被拒（`Permission denied`，SELinux `gpt_block_device`）→ 必须等 recovery root。

### P3（14:17–14:2x）recovery 权威实测：把 GPT 字节读出来

- **目标**：在 Evolution X recovery（`uid=0`、`u:r:su:s0`）里直读 GPT、判定 `/data` 类型与加密形态。
- **做了什么**：`dd bs=4096 count=34`（head）+ `skip=30037982 count=34`（tail），主机侧用纯 struct 解析器解两套口径。
- **关键实测**：`EFI PART` **只出现在 byte 4096**（byte 512 处 16 B 全零）；4096 解读下 header/entries CRC **双 PASS**（0x23057f22 / 0x1037001e），512 解读下 entries CRC **FAIL**；保护性 MBR 的 size 字段 = 30,038,015 = N−1（也是 4K 计数）。→ **LBA = 4096 B，无第二种可能**。`num_entries=32`、`sizeof=128`、**`LastUsable=30038010`=N−6**、`entry_lba` 主 2/备 **30038011**、备份头 **30038015**；尾部 LBA30038012/13 全零、30038014 是**陈旧条目数组**（userdata first=26607616，恰好比现状低 100 GiB）。`/data` = **ext4**（`s_magic=0xEF53`，`Block count=29,644,795`，正好铺满分区 → 无 FDE footer）→ 缩容必须用 `resize2fs`（设备自带 1.47.2），**绝不能用 `resize.f2fs`**。
- **证据**：`recovery-authoritative.md` §1–§6；`gpt-authoritative/{parse_gpt_output.txt, gpt-table.tsv, parse_gpt.py, sda-head.img, sda-tail.img, SHA256SUMS}`（主机/设备 sha 一致）。
- **坑与解法**：`blockdev --getpbsz` 该 toybox 不支持 → 退回 `/sys/block/sda/queue/physical_block_size`；`lpdump`/`lptools` **不存在**（只有 `liblp.so`）且 `by-name` 无 `super` → super 明细只能记 UNKNOWN（原因不是权限）。
- **纯只读纪律**：未 mount `/data`、未 reboot、未进 fastboot、未写任何块设备。

### P4（14:26–14:51，复核 14:52–14:55）G2：缩 fs + 原地改 GPT

- **目标**：把 `userdata` 从 113.09 GiB 缩到 89.09 GiB，并在 GPT 里把 `userdata.last_lba` 改成 23746559（为 darwin 腾出尾部 24 GiB）。
- **做了什么**：G-0 门禁（21 项断言）→ G-1 备份 → G-2 `e2fsck`/`resize2fs` → G-3 主机真题演练 + 设备 4 次单 LBA `dd` → G-4 回 Android 验证。
- **关键实测数字**：`resize2fs` 目标 **23,353,344** 块（29,644,795 → 23,353,344，用时约 2 s；已用块 1,059,270 → 959,520）；`LastUsable` / `FirstUsable` / `entry_lba` / `num_entries` / `disk_guid` **全部未变**；`entries_crc32` 0x1037001e → **0xaf9a98f2**，主头 CRC → **0x0cdb0453**、备头 → **0xaf4a6c85**；条目 sha 变化集合 = **`[21]`**（其余 20 条逐字节不变）；读回 16/16 断言 PASS；回 Android 后 `sda21` size = **186,826,752**、`df -h /data` = **87G**、**两次重启后仍为 186,826,752**（bootloader 未把 GPT 扩回）。
- **备份数字**：`userdata-first89g.img.gz` 1,281,315,778 B、sha `a296feb5…`、`gzip -t` rc=0、前 100 MiB 与设备 `dd bs=1M count=100` 同 sha（`55d109e9…`）、耗时 816 s（设备端 `gzip -1`）。
- **证据**：`g2-report.md`、`g2-verify.md`、`g2-backup/`（40 个文件，含 `pre/parse_g0.txt`、每步 log、`patch_gpt.py`、`dryrun/`、`g3-patched/`）。
- **坑与解法**：见 §4-1、§4-2（RTC 1970 → `tune2fs -T`；quota 不一致 rc=4 → `e2fsck -f -y`）。
- **独立复核结论**：`g2-verify.md` 10 项逐条与 G2 报告一致，**不一致项 0**；额外确认 fs 是**原地缩容**（旧文件仍在）、FBE 正常（`/data/user/0` CE 视图 + `/data_mirror/misc_ce/null` 均在）。

### P5（14:52–14:54）设备固件抽取（GPU 4 件 + BT 2 件）

- **目标**：拿到本机自己的 Adreno 630 / WCN3990 固件（不从 dipper 仓库借）。
- **做了什么**：`adb pull`（未 `adb root`、未 remount），逐件比对设备侧与主机侧 sha。
- **关键数字**：6/6 设备侧 == 主机侧（传输无损）；**唯一差异**：`a630_zap.mdt` 实测 `e1e11d7f…736dd`，而 dipper 文档声明 `f369d561…ab34b` —— 原因是本机 ROM 是 `V9.6.6.0.OECCNFD`（dipper 文档用 `V12.5.2.0.QEACNXM`），mdt 内 pack 的 `b01` 段不同（段0=148 B == 松散 `a630_zap.b00` ✅；段1 b01 ≠ dipper 的 b01；段2 内容由松散 `a630_zap.b02` 提供）。脚本对 GPU 固件**只查存在、无摘要闸**（`build-userland.sh:34-39`），故不阻塞，但**必须由人裁定是否接受**（见 §5-T6）。
- **证据**：`work/ios-download/firmware/README.md` + `SHA256SUMS`（6/6 OK）。

### P6（15:00–15:08）T6b：接管 iOS 侧下载（8 个必下文件全 COMPLETE）

- **关键数字**：7 个有上游摘要的文件逐一相等（`sha256sum -c` 7/7 OK）；第 8 个 `iPhoneOS16.5.sdk.tar.xz` 上游无归档摘要，只能大小闸（17,446,920 B == HEAD Content-Length）+ 记录本机摘要 `5e0fd3f0…`，正式验收须解包后跑 `check-sdk.py`。
- **发现的两个真 bug（值得记）**：见 §4-7（`fetch_all.py` 漏第 3 项导致「假性完成」；`dsha is None` 时校验恒 False）。
- **证据**：`work/ios-download/DOWNLOAD-REPORT.md`、`SHA256SUMS`、`fetch-results.json`、`logs/`。

### P7（15:05–15:41）G4b：源码树常量 → 构建环境 → 构建 → 产物独立复核

- **P7a 源码树与常量（15:05）**：`prepare.py --prepare` rc=0；5 个上游 commit **5/5 一致**；6 个 patch **6/6** 应用（`git apply --check -R` 全 OK）；改 **2 个源文件**、**实际变更 3 个数值**：`BLOCK_DARWIN_LAST 30038013→30038010`、`BLOCK_DARWIN_UNIQ 全零→3cdc8b69-…`、`UFS_DARWIN_BLOCKS 6291454→6291451`（FIRST/TYPE 原本已正确）。证据：`g4b-report.md`、`work/hackios/EQUULEUS-PARAMS.md`、`equuleus-params.diff`（SECTION 0 可复用重打）。
- **P7b 构建环境（15:19）**：实测本机缺 `clang/lld-link/iasl/nasm/aarch64-linux-gnu-gcc/dtc`，但 ROM prebuilts 里除 `nasm` 全都有；`nasm` 经一次完整 AARCH64 构建实证**不需要**（`tools_def.txt` 的 NASM 只出现在 IA32/X64 条目）；`iOSToolchain` 里**没有** `lld*`，不能用于 UEFI。证据：`work/hackios/build-env-report.md`。
- **P7c 构建（15:21–15:38）**：`bash work/hackios/build-equuleus-loader-uefi.sh` **rc=0，端到端 29 s**；产物 `boot-equuleus.img` 6,567,936 B、`loader.efi` 72,704 B、`xnuloader-usb.bin` 72 B；FD 7,340,032 B、**85 个 FFS**。证据：`g4b-build-report.md`、`work/hackios/logs/g4b-build-20261201-153648.log`（541 KB）。
- **P7d 独立复核（15:39–15:41）**：方法论警告——img 内容经**三层压缩**（gzip → LZMA GUIDed → per-FFS），直接在 img 上 grep `_FVH/equuleus/dipper/XNUP` 全 0 命中，任何「grep 到了/没 grep 到」的结论都不成立；逐层解包后：loader 的 PE32 提取 sha == 构建件 `cc4e117c…`（**不是** 68,096 B 的 `prebuilt/loader.efi`）；`FvLength 0x700000 == FD_SIZE == BlockMap 1792×4096`；身份 PCD 连续块 `Xiaomi\0MI 8 UD\0equuleus\0` @ FVMAIN+0x470068，裸 `MI 8` 仅 1 次（就是 `MI 8 UD` 本身）；`XNUP` 头存在（72 B，`usb` 标记 + 字段 2/49）**但无 payload**（符合本阶段定义）；**唯一局部 FAIL**：`dipper` 2 处残留（1 处厂商预置路径 `/home/work/dipper-q-stable-build/...` 属良性；**1 处在 loader.efi 自身 `.rdata`**，见 §3-4）。证据：`g4b-artifact-verify.md`（可复现中间层在 `/tmp/g4b-verify/`）。

### P8（15:42–15:56）G4a：在 GPT 中新建 `darwin` 分区

- **目标**：只加 1 条 GPT 条目（idx 22），其余一个字节都不动。
- **做了什么**：G-0 门禁 21/21 → 备份 pre head/tail（设备/主机 sha 一致）→ 主机真题演练（27/27 前置断言）→ 设备 4 次单 LBA `dd`（顺序：备份条目 → 备份头 → 主条目 → 主头，每步 `conv=notrunc` + `sync`）→ 读回（28/28 断言）→ 回 Android 验证。
- **关键数字**：`darwin` = 23746560..30038010 = **6,291,451 LBA = 25,769,783,296 B = 24.00 GiB**；`entries_crc32` 0xaf9a98f2 → **0x324d3cc1**；主/备头 CRC → **0x70f31a81 / 0xd3627257**；**仅 LBA1/2/30038011/30038015 变化**（条目 sha 变化集合 `[22]`，LBA30038012/13/14 未变）；回 Android 后 `sda21` 仍 186,826,752、`df /data` 87G、RW_OK，且 **`sda22` + `by-name/darwin` 已由内核生成**（证明新 GPT 被内核按盘上内容正确解析）。
- **证据**：`g4a-report.md`、`g4a-backup/`（13 项 `sha256sum -c` 全过）。

### P9（15:50–15:54）darwin.img 实建 + loader 内 `dipper` 字符串定性

- **darwin.img**：`prepare-ios.py` + `pack-darwin.py` 实跑（53.1 s + 33.3 s），产出 8,365,539,328 B、sha 与代码内 `EXPECTED` **完全相同**（`9efb156f…5560`）→ **本机产物 == dipper 产物，逐字节相同**；三段结构实测每段 byte32 起都是 `NXSB`，`block_size×block_count` 恰等于段长、无缝隙（0/1374208/2039808 起点，1374208/665600/2560 块）。证据：`darwin-img-plan.md`。
- **loader 内 `dipper`**：结论「**保留**，不要改名」；`dipper` 在 loader 源码里作为字符串只有 `loader.c:612` `.name = "dipper"` 一处，用途仅两处（`loader.c:3341` 写 `/arm-io/device_type`、`:4319` 打日志）；二进制 0xC50C 处看起来像「DT token 表」实际只是 clang 把 `dt_prop_str()` 名字实参与 `platform.name` **合并到 `.rdata` 同一字面量池**（与 `ranges/super/hyp/arm-io/chosen` 同池）。真正的比较在**内核**：`pexpert/arm/pe_bootargs.c:72`、`bsd/dev/mi8_audio_sink.c:193,278` 三处 `memcmp(type,"dipper",7)`。证据：`loader-dipper-string-analysis.md`。

### P10（15:56–16:03）内核（XNU）构建：从「两个硬阻塞」到 Mach-O 产出

- **目标**：「equuleus 6 个常量已改源码」这件事必须在编译层被证实（原报告把它列为 UNKNOWN，且写「内核构建未开始」——**那两句现已作废**）。
- **解阻塞**：① 工具链解包 `work/ios-download/toolchain/iOSToolchain-x86_64.tar.xz` → `work/ios-download/theos/`，再归位成 `toolchain/linux` + `sdks`，于是 **`THEOS = work/ios-download`**，同时满足 `xnu-deps/setup.sh` 对 `$THEOS/toolchain/linux/iphone/bin/ld` 与 `$THEOS/sdks/iPhoneOS16.5.sdk` 的两个断言；② `/usr/bin/clang` 硬编码改由 wrapper 指向解包出来的 `clang`（`clang version 11.1.0`，`ld` = `ld64-609`）；③ `dsymutil` 缺失是 build #1 唯一失败（dSYM 规则 `error 127`），补进 link 列表后 build #2 增量过。
- **产物（三件套）**：`BUILD/obj/DEVELOPMENT_ARM64_BCM2837/mach.development.bcm2837` **15,713,184 B** / `cbef0d08…fbfb60e`；`.unstripped` 19,632,912 B / `603d3a22…dc3c675`；`.dSYM` 63 MB。类型 `Mach-O 64-bit arm64`，构建日志 `error:` 计数 **0**。
- **常量经反汇编确认**（不是只看源码）：`_redwood_ufs_init` 内 `mov w,#0x5800; movk w,#0x16a,lsl#16` = **0x16a5800 = 23,746,560**（`UFS_DARWIN_FIRST`），`mov w,#0xfffb; movk w,#0x5f,lsl#16` = **0x5ffffb = 6,291,451**（`UFS_DARWIN_BLOCKS`）。
- **与 dipper 参考 sha `01bc508a…56ca0` 不同是预期**：本内核 `cbef0d08…`，有意差异即 `BLOCKS 6291451`（equuleus：30038010−23746560+1）vs dipper `6291454`，再叠加本地树/时间戳差异。
- **`bcm2837` 只是从参考板继承的 `DEVELOPMENT_ARM64_BCM2837` 构建配置名，不是机型名**；设备身份仍由 loader 注入的 `/arm-io/device_type` 与 UEFI 身份 PCD 决定。
- 证据：`g5-kernel-report.md`（日志 `work/hackios/logs/g5-kernel-20261201-155618-build.log`）。

### P11（16:39–16:45）userland 构建 → payload 打包：XNUP 首次真正「有内容」

- **userland（约 16:39 完成）**：入口 `bash tools/build/build-userland.sh`（要求 `THEOS=work/ios-download`、`xnu-deps/host/bin/ld64` 已 stage）。关键依赖：**mesa 25.0.7**（`592272df3cf01e85e7db300c449df5061092574d099da275d19e97ef0510f8a6`）、meson/ninja/bison/flex + venv(Mako)；耗时约 30+ 分钟，**必须 `setsid nohup` 后台跑**（前台会撞超时）。产物 `work/hackios/userland/root.apfs`（10,702,848 B / `dbd85334…`）、`flashboot.apfs`（4,194,304 B / `13fb98d6…`）；完成标志 = 日志出现 `Host compilation completed.`（收尾一句仍提醒 device layout / Wi-Fi inputs / boot args 待复核）。固件注入点（`work/hackios/userland/build.sh`）：`:574-576`（GPU 4 件 → `root/fw/`）、`:579-582`（Wi-Fi `firmware-5.bin` → `root/fw/`，硬闸 `fef6539e…4127`）、`:718-721`（BT `crbtfw21.tlv`+`crnv21.bin` → `flashboot/fw/`）。日志：`work/hackios/logs/g5-userland-20261201-163852.log`。
- **payload 打包（16:41→16:45）**：`build-payload.py` 已参数化（`--boot-img` / `BOOT_IMG`，diff 见 `work/hackios/build-payload-equuleus.diff`），用 `--boot-img work/edk2/boot-equuleus.img` 直接打包，产物目录 `work/runs/g5-equuleus-payload/`（9 文件）。`payload.bin` **26,416,264 B**，XNUP magic `584e 5550`，length 字段 **26,416,256**（= len−8，自洽）；条目 `kernel 15713184 / ramdisk 10702848 / cmdline 127`。**打包前后对比：此前 XNUP 无 payload（`work/runs/` 都不存在、0 字节内容），现在 26.4 MB。**
- **验证（4 层）**：① `img[2048:]` → zlib → 7,340,296 B，其中 `FVMAIN_COMPACT.Fv` 字节与构建件一致（True），尾部 XNUP 头 @7,340,224；② 解压层 `FVMAIN.Fv` 内 `equuleus` ×**52**；③ 同层 `dipper` = **2**（**未增加**，与 P7d 的 2 处残留同源）；④ 打包器自校验全过：GPU 4 件、APFS NXSB、launchd 权限、输入 sha 复制前后一致。
- **本轮未启用 `--wifi`**：cmdline（127 B）仍含打包器 Mi8 默认档 `mi8rp_mss=0 wifi_lx=0 wifi_station=0 bt=0`，Wi-Fi/BT 固件未入包（桌面启动不依赖，见 §5-T3）。
- 证据：`g5-payload-report.md`（日志 `work/hackios/logs/g5-payload-20261201-164128.log`）。

---

## 3. 关键决策记录（含理由）

### 3.1 为什么 `BLOCK_DARWIN_LAST` 用 **30038010** 而不是 dipper 的 30038013

- 8UD 是 **Qualcomm 出厂布局 N−6**：实测 `LastUsable = 30038010 = N−6`，备份条目表在 **N−5 = 30038011**、备份头在 N−1 = 30038015，`num_entries=32`（数组只占 1 个 4K LBA），中间 N−4/N−3（30038012/13）是空洞。证据：`recovery-authoritative.md` §2/§4（原生字节）。
- dipper 的 N−3 是 **`sgdisk` 整表重写后的产物**：`partition-darwin.py:74` 用 `sgdisk --delete/--new/--typecode/--partition-guid` 重写整表，`restore-android-layout.py:50` 把「备份条目 @N−2」写成硬断言 → 重写后 `LastUsable` 自然落到 N−3；dipper 文档 `INSTALL.md:70` 记录的 `darwin 23746560..30038013` 就是重写后的值。证据：`darwin-partition-spec.md` §2.1–§2.3。
- 若照抄 30038013：`darwin` 会**越过 `LastUsable` 3 个 LBA**，并**压到 LBA30038011 的备份条目数组**（该 LBA 同时被备份头引用，会形成两套互相矛盾的元数据）。
- 取值之后的自检闭环：loader 的 `bp->blocks != LAST−FIRST+1` 检查得到 6,291,451，与 GPT 条目、与 `redwood_ufs.c` 的 `UFS_DARWIN_BLOCKS` **三者相等**（preflight 6/6 常量断言实测 OK）。
- 顺带：8UD 与 dipper 的 `N`（30038016）与 userdata start（393216）**完全相同**，差异只有尾部 3 个 LBA —— 所以这不是「机型差异」，纯粹是「谁的 GPT 被 sgdisk 重写过」。

### 3.2 为什么用 python 原地改字节而不是 `sgdisk`

- `sgdisk` 会按标准重算：备份条目表挪到 N−2、`LastUsable` 改成 N−3 或更小、32 条可能被扩成 128 条（挤压可用区）、`first_usable_lba`/`partition_entry_lba` 一并被重写 → 与 Qualcomm 出厂布局**整套不一致**，且与任何已存 GPT 备份都对不上。
- `python` 原地改字节只动 **2 条条目（userdata.last、新增 idx22）+ 4 个 CRC**，其余字节零改动；实测后果：每轮只变化 LBA1/2/30038011/30038015，LBA30038012/13/14 三轮都没被碰（`g4a-report.md` §5「LBA 级差异明细」）。
- 附带收益：改动面可被 16/28 项断言逐字节证明（含「主/备条目数组逐字节相同」「无空洞无重叠」），比 `sgdisk` 的「信任工具」强得多。
- 代价：要自己实现 CRC32 重算与 GUID 混合端序（`uuid.bytes_le`，`darwin-partition-spec.md` §3.5 给了验算例子），并自带 23→27→28 项前置断言。

### 3.3 为什么 `equuleus.dsc` 需要手工补三块

- 上游 `patches/edk2-sdm845.patch` **从未扩写 equuleus**：`equuleus` 在该 patch 里 **0 命中**，被改的只有 `dipper.dsc`。而 `equuleus.dsc` 是上游原样文件，缺三样东西。
- 缺了会怎样：`sdm845.fdf:227` 无条件 `!include $(DEVICE_DXE_FV_COMPONENTS)` = `dipper.fdf.inc`，其 `:31` 的 `INF XnuLoaderPkg/Driver/XnuLoaderDxe/...` 与 `:33` 的 `SECTION PE32 = XnuLoaderPkg/Binary/loader.efi` 无从满足 → `-d equuleus` 在 FDF/DSC 一致性检查处直接失败。
- 补的三块（按 `dipper.dsc:17-20 / :32-33 / :36-41` 原样搬入，**身份 PCD 保持 equuleus**）：① CC/ASM/PP 增 `-I uefi-compat`（ASM/PP 再加 `-I ArmPkg/Include`）；② AARCH64 DLINK 增 `-Wl,--no-relax`；③ 库类 `UniXNULib` + 组件 `XnuLoaderDxe.inf`。独立 diff：`work/edk2/equuleus-dsc.patch`（1,356 B）。
- 为什么不写进 `patches/edk2-sdm845.patch`：`prepare.py` 会做该 patch 的 sha256 校验，改它会破坏上游完整性链 → 保持独立 patch，并由构建脚本 preflight **主动检测、缺了就 `exit 1` 并打印 `git apply` 指引**。
- **重跑 `prepare.py` 会覆盖它** —— 这是本项目最容易踩的一脚（重打 `equuleus-params.diff` SECTION 0 的 2 个 hunk，见 §7.1 F18）。

### 3.4 为什么**保留** loader 里的 `dipper` 字符串（内核 gate，改名会永久失去音频）

- `dipper` 不是「我们构造的 DT token」，它就是 `platform_dipper.name`，被 `dt_prop_str(&w,"device_type",plat->name)` 写进 **loader 自己生成的** `/arm-io/device_type`（`loader.c:3341`）；loader 侧**从不比较**它（无 `strcmp` 分支）。
- 真正拿它当开关的是内核，三处：`pe_bootargs.c:72` 的门 → **33 项 dipper 默认值整表生效**；`mi8_audio_sink.c:193` 与 `:278` → **音频环形 DSP 通道 + 扬声器 sink 的安装闸**。
- 8UD 上 `device_type` 会是 `"dipper"` 且**这是想要的**：`plat` 由硬件特征选（GOP `fb_base == 0x9D400000` 优先，Kryo MIDR `0x802/0x803` 兜底），而 `0x9D400000` 来自 edk2 `sdm845.dsc` 的 `PcdMipiFrameBufferAddress`，**8UD 与 dipper 共用同一份 UEFI dsc** → 必然命中 `platform_dipper`。
- 改名的代价（实测/源码级证据）：33 项默认值全失效 + **`audio=5` 被 `mi8_audio_sink.c:193/278` 硬拒且无法用 bootargs 补回（只能改代码）**；要补回可用性至少 8 个 token（`gpu=1 fb_flip=1 fb_native=2 fb_partial=0 fts=1 fts_steps=6 buttons=1 battery=1`），Wi-Fi 场景再加 9 个 —— 换来的是**永久失去音频**，此交换不成立。
- 正解（若将来确需区分机型）：**新增**属性（如 `/arm-io/platform-name = "equuleus"`），把 gate 改成「接受 dipper 或 equuleus」，而不是把既有 gate 的键值换掉。
- 33 项里只有 **3 项有确定机型差异**（`fts*`：8UD 固件是 `st_fts_e8.ftb` vs dipper `st_fts_e1.ftb`；`torch=3`：8UD 另有 LM3644@0x63；`haptic=3`：未验证）→ 用显式 `=0` 关掉即可（§5-T4）。

### 3.5 为什么 `darwin.img` 可直接复用（sha 与 dipper 逐字节相同，全成员清单无 SDM845 固件）

- 硬证据：本机按同一 IPSW 重跑打包，得到 **`9efb156f…5560`，与 `pack-darwin.py` 内 `EXPECTED` 常量完全相同** → 「本机产物 = dipper 产物」，逐字节。
- 为什么设备无关：`pack-darwin.py` 只吃 **3 个 IPSW 派生件**（rootfs 的 `3.apfs` + cryptex-os + cryptex-app），任何「只换一部分输入」的通路都被硬拒绝（IPSW 摘要不符/任一 dmg 摘要变/字节数不符/段首非 `NXSB` → `SystemExit`；合成期与落盘**双重** SHA256 比对）。它要么产出与 `EXPECTED` 相同的字节，要么失败 —— 所以镜像里不可能有「按机型定制」的内容。
- 直接扫全成员清单（`rootfs.slt`，7,634,426 行）：`a630` **0 命中**、`crbtfw` 0、`crnv21` 0、`tas2557` 0、`firmware-5.bin` 0；`usr/standalone/firmware` 28 命中但全是 **Apple T7000/iOS 自己的固件**（如 `SmartIOFirmwareT7000.bin`），与 SDM845 无关。
- 机型相关固件全在**启动卷**（`root.apfs`/`flashboot.apfs` → payload）：`userland/build.sh:574-582,718-721`、`docs/build/USERLAND.md:55`「重建启动卷」。
- 结论：**darwin.img 与设备无关，可直接复用；重建也只需 86 s，不需要 Theos。**

### 3.6 为什么没有把 `darwin.img` 写进设备

- **recovery 读不到加密 `/data`**：`/data` 是 ext4 + **FBE**（`fileencryption=ice`），recovery 未挂载也不是「解密者」；没有 `/data` 就没有「先在设备上落盘再 dd」这条路。
- **tmpfs 装不下**：recovery 的 `/tmp` 是 tmpfs，镜像 8,365,539,328 B（7.79 GiB），`adb push` 到 `/tmp` 不可能；只能流式直写（`dd` 从 stdin 读），而流式写 7.79 GiB 期间任何一次 adb 断链都会留下**部分写入**的分区。
- **`fastboot flash` 属于不可逆刷写**：一旦写坏，只能靠 GPT 备份 + 重写，而 darwin 分区目前是空的（写坏不丢用户数据，但会破坏「darwin 里是干净镜像」的前提，且无法回读校验原始字节之外的语义）。
- 所以本阶段的正确边界是：**把镜像准备好并逐字节验证 sha，把写入留成需要人在场、可立即校验的一步**（§5-T1 给了两套方案与各自风险）。

### 3.7 G2 的「执行顺序偏差」及如何被消除

- **设备写入顺序 0 偏差**：实际执行 G-0 → G-1（完整备份 + 全部校验）→ G-2（resize2fs 成功）→ G-3（写 GPT）→ G-4，与门禁顺序一致；不存在「fs > 分区」的非法中间态。
- **一处「看似越序」是误判，已用数据否定**：中途有人判断「GPT 已被写回设备」。实测复核：`patch_gpt.py` 的 `patch/verify` 全部运行都是**主机侧演练**（输入 `g2-head.img`/`g2-tail.img` 副本，输出到 `dryrun/`、`g3-patched/`），从未 `dd` 到 `/dev/block/sda`；写前 14:44:5x 再取设备 head/tail sha 仍 = 基线 `7ddd1af4…`/`ba83b154…`、`userdata last=30038010`、`entries_crc32=0x1037001e` → **G-3 之前 GPT 一个字节都没改**。
- **真正的偏差只有一处**：为绕过 recovery RTC(1970) 触发的 `resize2fs` 健全性检查，执行了 `tune2fs -T` 改 `s_lastcheck`（纯时间戳元数据，不改布局、不符合结构），**未使用** `resize2fs -f` 跳过检查。已显式记录在 `g2-report.md` §6。
- 消除方式：把「演练产物 vs 实写字节」做成可判定 —— 每轮写前重新 `dd` 取 sha 比对基线、写后读回再跑全套断言（G2 16/16、G4a 28/28），因此任何越序都会在 sha 层暴露。

---

## 4. 构建过程中踩的坑（供复现：现象 → 根因 → 解法）

### 4-1 `resize2fs` 拒绝执行（`s_lastcheck < s_mtime`）

- **现象**：`resize2fs -p /dev/block/sda21 23353344` → **rc=1**，`Please run 'e2fsck -f /dev/block/sda21' first.`（明明刚跑过 `e2fsck -f -y` rc=0）
- **根因**：recovery 的 RTC 停在 **1970-05-25**，superblock 的 `s_lastcheck`(1970) < `s_mtime`（真实 2025 年挂载时间），resize2fs 的健全性检查因此拒绝。**不是文件系统问题**。
- **解法**：`tune2fs -T 20310101000000 /dev/block/sda21`（rc=0，`Last checked: Wed Jan 1 00:00:00 2031`）→ 同一条 `resize2fs` 一次成功。**没有**用 `resize2fs -f` 跳过检查。

### 4-2 缩容后 quota 记账不一致（`e2fsck -fn` rc=4）

- **现象**：`resize2fs` 成功后 `e2fsck -fn` → **rc=4**，`[QUOTA WARNING] Usage inconsistent …` + `WARNING: Filesystem still has errors`。
- **根因**：`resize2fs` 不同步 quota 记账（结构完好，只是 quota 账目与 block count 不匹配）。
- **解法**：`e2fsck -f -y`（rc=0，问答 `Update quota info for quota type 0/1/2? yes` → `FILE SYSTEM WAS MODIFIED`），再 `e2fsck -fn` → **rc=0**（`9921/5840896 files … 959520/23353344 blocks`）。

### 4-3 BaseTools 的 `-Werror=unused-but-set-variable`（gcc 16）

- **现象**：`make -C work/edk2/Common/edk2/BaseTools` → **rc=2**，`BaseTools/Source/C/Common/StringFuncs.c:139`。
- **根因**：主机 `gcc 16.2.1` 把该 warning 引入/升级，而 edk2 BaseTools 是 2022 年代码且开 `-Werror`。
- **解法**：构建脚本生成 `work/host-bin/{cc,gcc}` shim，在 `-Werror` **之后**追加 `-Wno-error=unused-but-set-variable`（只降级这一条，其余仍是 error；**第三方源码零改动**）→ 0 错误、21 条无害警告。另有仓库自带 `tools/build/cc-gnu17/cc` 处理 C23/K&R 问题。

### 4-4 BootShim Makefile 硬写 `aarch64-linux-gnu-` 前缀

- **现象**：`make -C work/edk2/tools/BootShim UEFI_BASE=0xCE000000 UEFI_SIZE=0x00700000` → **rc=127**，`aarch64-linux-gnu-gcc: 没有那个文件或目录`。
- **根因**：`tools/BootShim/Makefile:1-21` 用**硬赋值** `CROSS_COMPILE = $(TARGET)-`（`TARGET=aarch64-linux-gnu`），**不理会**环境里的 `CROSS_COMPILE`；主机没有该交叉工具链。
- **解法**：在 `work/host-bin/cross/` 里同时提供 `aarch64-linux-gnu-{gcc,objcopy,…}`（`clang --target=aarch64-linux-gnu` 集成汇编器 + `llvm-objcopy`）→ 产出 `BootShim.bin` 192 B / `BootShim.Dualboot.bin` 208 B。

### 4-5 GenFw 三类失败（LLD 22 与 2022 年代码的漂移）

- **现象 A（`r_info==0` 占位重定位）**：`Bad definition for symbol '<unknown>'@0` + `unsupported ELF relocation 0x0`，**全部模块 F002**。
  **根因**：`--emit-relocs` + LTO 在 `.rela.text/.rela.data` 写入符号 0/类型 0 的占位项，旧 GenFw 不认。
  **解法**：`basetools-genfw-reloc.patch` 让 GenFw **跳过**这些空项（主机工具补丁，固件源码零改动）。
- **现象 B（4 KB section alignment，实为 ADRP→ADR 松弛）**：`due to its size (> 1 MB), this module requires 4 KB section alignment`（PrePi/Sec 命中）。
  **根因**：LLD 22 把 ADRP 松弛成 ADR，却把 relocation 记在**前一条**指令上，GenFw 解码到垃圾立即数。
  **解法**：`equuleus.dsc` 的 AARCH64 DLINK 加 **`-Wl,--no-relax`**（已并入 `equuleus-dsc.patch`）。
- **现象 C（孤儿 `.fini_array`）**：GenFw 的「identical ELF and PE/COFF section offsets」检查在 **SimpleInitMain 的 12,234 条段相对 relocation** 上全部报错。
  **根因**：LLD 把 `.fini_array` 放成 `.text` 之后的**孤儿输出段**，使 `.data` 整体后移一页。
  **解法**：`basetools-lds-arrays.patch` 把 `.init_array/.fini_array` **折进 `.text`**。
- 三处都是**主机工具链适配**，不是固件架构/常量改动；构建脚本幂等自动应用。

### 4-6 SimpleInit rootfs 的 `gcc -r -Wl,-b,binary` 是 GNU ld 专有

- **现象**：`${CROSS_COMPILE}gcc -r -Wl,-b,binary rootfs.bin -o rootfs_data.o` 在 LLD 下不可用（LLD 不支持 `-b binary`）。
- **根因**：GNU ld 专有开关。
- **解法**：改用 `llvm-objcopy -I binary -O elf64-littleaarch64 -B aarch64 rootfs.bin rootfs_data.o`，并给 `edk2/build.sh` 传 `--skip-rootfs-gen`。实测产出 5,886,064 B ARM aarch64 目标文件，符号 `_binary_rootfs_bin_start` 正是 `SimpleInit/src/assets/assets.c:22` 声明的那个。

### 4-7 `fetch_all.py` 的两个逻辑缺陷（导致「假性完成」）

- **现象 A**：上个任务会打出「ALL DONE / 7 × PASS」，但 plan §2.1 的**第 3 项 `iPhoneOS16.5.sdk.tar.xz`（必下）根本没下**。
  **根因**：`ITEMS` 只有 7 项，漏了这一项。
  **解法**：补下 + 补进 `ITEMS`（17,446,920 B，sha `5e0fd3f0…` 已记录）。
- **现象 B**：任何「上游无归档摘要」项必然 FAIL 并白白重下 2 次。
  **根因**：`sha_ok = final_sha == dsha`，当 `dsha is None` 时恒 `False`。
  **解法**：改成 `sha_ok = (dsha is None) or (final_sha == dsha)`。
- **附带教训**：「1800 s 超时被杀」的判断是**误判** —— 原进程用 `setsid nohup … &` 启动，超时只杀掉外层 wrapper，`python3 fetch_all.py` 与 `curl` 都还活着（接管时 4 个文件是它自己下完的）。以后判定「下载中断」要先 `ps`。

---

## 5. 待办清单（按优先级；每条给可直接执行的命令）

> 铁律：**动设备前先确认 GPT 备份可用**（`g2-backup/`、`g4a-backup/` 均已校验）。所有 `dd` 写块设备的操作必须在 **recovery + uid=0** 下做。

### T1（最高）把 `darwin.img` 写入 darwin 分区

- **前提**：`darwin` 条目已在 GPT 中（已完成，idx22 = 23746560..30038010）；镜像 8,365,539,328 B = 前 **2,042,368** 个 4096 块（`INSTALL.md:92` 的 Runtime data region 从 2042368 起，由 APFS 运行时管理，**不在镜像内**）。所以写入是「写前 8,365,539,328 B」，分区剩余 17,404,243,968 B 留给运行时数据 —— 这是设计，不是没写完。
- **方案 A：`fastboot flash`（简单、快、不可逆刷写）**
  ```bash
  # 前置确认（必须先看，别盲刷）
  fastboot devices                                  # 应见 <DEVICE_SERIAL>
  fastboot getvar unlocked                          # 期望 unlocked: yes（当前状态 UNKNOWN，见 §7.2 U6）
  fastboot getvar partition-type:darwin             # 若 abl 不认识该分区名，此命令会报错 → 改用方案 B

  cd <WORKSPACE>
  sha256sum work/images/darwin.img                   # 必须 = 9efb156f…5560
  fastboot flash darwin work/images/darwin.img
  ```
  - **风险**：① 不可逆刷写（但 darwin 现在为空，写坏不丢用户数据）；② 若 abl 的 `by-name` 未刷新，`flash darwin` 可能落到错误名字或直接拒绝；③ 刷完**无法**从 Android 侧回读校验（SELinux 拒绝读块设备），只能在 recovery 里校验。
  - **刷后必须校验**（recovery 内）：
    ```bash
    adb -s <DEVICE_SERIAL> reboot recovery && sleep 60 && adb -s <DEVICE_SERIAL> shell id   # 必须 uid=0
    # 前 3 段头必须在偏移 32 处为 NXSB：0 / 5,628,755,968 / 8,355,053,568
    adb -s <DEVICE_SERIAL> shell 'for o in 0 5628755968 8355053568; do dd if=/dev/block/by-name/darwin bs=1 skip=$((o+32)) count=4 2>/dev/null | od -An -c; done'
    # 逐字节校验收尾（8 GiB 全量 sha 在设备上较慢，可分段）
    adb -s <DEVICE_SERIAL> shell 'dd if=/dev/block/by-name/darwin bs=1M count=7978 2>/dev/null | sha256sum'
    ```
- **方案 B：recovery 侧流式 dd（不依赖 fastboot，但**未验证**、需现场盯）**
  ```bash
  adb -s <DEVICE_SERIAL> reboot recovery && sleep 60 && adb -s <DEVICE_SERIAL> shell id   # 必须 uid=0
  adb -s <DEVICE_SERIAL> shell 'ls -l /dev/block/by-name/darwin; blockdev --getsize64 /dev/block/by-name/darwin'
  # 流式写：host 侧 dd 输出 → adb shell dd 的 stdin（不落 /tmp，tmpfs 装不下 7.79 GiB）
  cd <WORKSPACE>
  dd if=work/images/darwin.img bs=4M | adb -s <DEVICE_SERIAL> shell 'dd of=/dev/block/by-name/darwin bs=4M conv=notrunc; sync; echo write_rc=$?'
  # 备选：按绝对 LBA 写同一条路径（等价）
  # dd if=work/images/darwin.img bs=4096 | adb -s <DEVICE_SERIAL> shell 'dd of=/dev/block/sda bs=4096 seek=23746560 conv=notrunc; sync'
  ```
  - **风险/未知**：① **adbd 是否允许 root shell 从 stdin 收二进制**（本机未验证过 8 GB 级流）——先拿 1 MiB 灰度验一遍；② 中途断链 = 部分写入（分区内容脏，需整段重写，不丢其它分区）；③ 写盘期间**不可**让设备休眠/断开；④ 需要 ~30 min 级时间窗口（8 GB / adb 速率未实测，UNKNOWN）。
  - **无论哪条路**：写完先校验 `NXSB` 三段头 + 全量 sha，再把回读结果与 `work/images/SHA256SUMS` 对齐；**并同步更新 `darwin` 分区写的记录文件**（建议落到 `work/8ud-baseline/g5-darwin-write-report.md`）。

### T2（最高）`boot-equuleus.img` 首次引导测试（**未做**；需要用户在场）

- 现状：镜像只做过**主机侧结构验证**（P7d：6/7 PASS + 1 局部 FAIL），**一次都没在真机/QEMU 上跑过**。
- **必须人在场的理由**：需要人决定「卡住时是否继续等」、能物理按键/断电、能看屏幕现象（本机 `dmesg` 被禁、无串口线）。
- 现场步骤（**建议用 `fastboot boot` 临时引导，不写 flash**）：
  ```bash
  cd <WORKSPACE>
  sha256sum work/edk2/boot-equuleus.img              # 必须 = 8f34e2f7…b18aa
  fastboot devices                                   # 见 <DEVICE_SERIAL>
  fastboot getvar unlocked                           # 期望 yes
  fastboot boot work/edk2/boot-equuleus.img          # 只占 RAM，不写 boot 分区
  ```
  - 观察点（按出现顺序）：① 屏幕是否出现 loader 的 `platform dipper` 日志（若打出 `platform qemu-virt` → `fb_base`/MIDR 都没命中，PLAT 兜底错误，33 项默认值全失效 + io_base 错）；② 是否停在 FreeLoader/UEFI 菜单；③ 有无 `XNUP`/payload 相关报错（**当前 payload 只有 72 B 的 `usb=1`，没有 kernel → 预期会在「找不到 kernel」处停住，这是正常现象，不是失败**）。
- **回退方法**：`fastboot boot` 不落盘，**长按电源 10 s 强制重启**即回到 Android；若卡在 fastboot，`fastboot reboot`。**绝不要**用 `fastboot flash boot`（会覆盖 Android 的 64 MiB boot 分区，回退需重刷 Evolution X 的 boot.img）。
- **通过判据**：能进 UEFI 并打印身份/常量 → 说明 loader+FD+GPT 解析链成立；真正「能启动 macOS」所需的内核与 payload 已就绪（§2-P10/P11），下一步是把 `payload.bin` 与镜像一起上机。

### T3（中）需要 `--wifi` 时重跑 `build-payload.py --wifi`（会改变镜像 sha）

- 现状：`work/runs/g5-equuleus-payload/` 是**未启用 `--wifi`** 打的（§2 P11），`cmdline.txt`（127 B）仍含打包器 Mi8 默认档 `mi8rp_mss=0 wifi_lx=0 wifi_station=0 bt=0`，Wi-Fi/BT 固件未入包。
- 脚本输入（`tools/build/build-payload.py` main 的 `inputs`）：`kernel.macho`、`root.apfs` + `flashboot.apfs`（均已有）、`--boot-img`/`BOOT_IMG`（**已参数化**，指向 `work/edk2/boot-equuleus.img`；diff 见 `work/hackios/build-payload-equuleus.diff`）、`loader.efi`；GPU 4 件必须已 pack 进 `root.apfs:/fw/`（脚本会 `apfs-tool cat` 逐件比 sha）；`--wifi` 时再加 `fw-wifi/firmware-5.bin`（硬闸 `fef6539e…4127`）与 `fw-bt/crbtfw21.tlv`+`crnv21.bin`（进 `flashboot.apfs`）。
- 命令（脚本要求 output 目录不存在，故换新目录）：
  ```bash
  cd <WORKSPACE> && setsid nohup python3 tools/build/build-payload.py \
      --output work/runs/g5-equuleus-payload-wifi --boot-img work/edk2/boot-equuleus.img \
      --wifi --seconds 300 \
      > work/hackios/logs/g5-payload-wifi-$(date +%Y%m%d-%H%M%S).log 2>&1 &
  ```
- **注意**：① 会改变 `payload.bin` 的 sha（当前 `4f6878bb…0717`）与条目表，凡已记录的摘要/清单都要同步；② 建议先用现状（无 `--wifi`）做首次引导，确认无线上报再补；③ **不要**用 `--persist`（会写 darwin 的 `>=2042368` 块）。

### T4（中高）关掉 3 个 dipper 默认值 token：`fts=0 torch=0 haptic=0`

- 依据：`loader-dipper-string-analysis.md` §2.3/§2.4/§Q4 —— 参数名就是 **`fts`、`torch`、`haptic`**（33 项默认值表原文：`fts=1 … battery=1 torch=3 haptic=3`）。
- 为什么这三个：33 项里唯一有确定机型差异的三项 —— `fts`（8UD 固件 `st_fts_e8.ftb` ≠ dipper `st_fts_e1.ftb`，FTM5 step-6 时序按 dipper 写）、`torch`（8UD 另有 LM3644@0x63 + rtmv20，后置灯是否走 PMI8998 **未证实**）、`haptic`（8UD 是否 PMI8998 `qpnp-haptics` **未验证**）。
- 怎么加：`build-payload.py` 的 `build_cmdline()` 是**硬编码字符串**（不含这三个 token），所以要么改脚本，要么在 payload 的 `cmdline` 项上追加：
  ```python
  # 方案 A：改 build_cmdline()，在基础 cmdline 末尾加
  cmdline += ' fts=0 torch=0 haptic=0'
  # 方案 B（不改脚本）：打包后用 mkpayload.py 重打 payload，显式传 --cmdline
  python3 work/hackios/xnuloader/mkpayload.py -o /tmp/payload.bin \
      kernel=<out>/kernel.macho ramdisk=<out>/root.apfs \
      --cmdline "$(cat <out>/cmdline.txt) fts=0 torch=0 haptic=0"
  ```
  - **预算**：`build_cmdline` 生成的串 + 608 B 上限的 generated prefix 已被脚本检查；加 20 个字符仍安全（当前 cmdline 远低于上限，实测值见 `cmdline.txt`），但改完必须重跑脚本让它再算一次。
  - 更保守的首检组合（可选，来自 §Q4）：再追加 `audio=0 mi8rp_mss=0 wifi_lx=0 wifi_station=0 bt=0`。
- **禁止**：不要通过把 `loader.c:612` 改成 `"equuleus"` 来「顺手解决」——那会**永久失去音频**（§3.4）。

### T5（中）`fb_native=2` 的面板分辨率 UNKNOWN

- 现状：`fb_native>=2` 的生效条件是 `fFlipOriginal == 0x9d400000u`（本机成立），生效后缓冲区**固定 1125×2436**（`MiniIOMobileFramebuffer.cpp:251` 注释）。8UD 面板实际分辨率/行宽 **UNKNOWN**（`facts.md` D.5 明确未采：`qcom,mdss-dsi-panel-width/height` 不在该节点、`/sys/class/drm` 未展开）。
- 风险等级：**低—中**（画面缩放错，不会挂）。若 8UD 实为 1080×2248（此值为**任务线索，本轮材料未取证**，不得当事实用），则缩放必错。
- 取证命令（下次有 adb 时跑，只读）：
  ```bash
  adb -s <DEVICE_SERIAL> shell 'cat /proc/device-tree/soc/qcom,mdss_dsi_ss_notch_fhd_ea8074_cmd/qcom,mdss-dsi-panel-width /proc/device-tree/soc/*ea8074*/qcom,mdss-dsi-panel-height 2>/dev/null | od -An -tu4'
  adb -s <DEVICE_SERIAL> shell 'wm size; dumpsys display | grep -iE "real|density" | head'
  adb -s <DEVICE_SERIAL> shell 'ls /sys/class/drm; cat /sys/class/drm/*/modes 2>/dev/null | head'
  ```
  取到 width/height 后再决定是否需要在 `MiniIOSurface.cpp:191`（`ffix`）或 `FlexibleFileCache` 侧改缓冲尺寸；否则保留 `fb_native=2` 现状。

### T6（中）`a630_zap.mdt` 与 dipper 声明 SHA256 不同（**G5 首要待验项**）

- 现状：本机 `e1e11d7f124b53efe73c2b03fab613fc1075d4caa5f41f6a19dc2ac56ea736dd`（6,684 B），dipper 文档声明 `f369d5614503a516a6443887f04dd8497cc7127b1ff3429c492666b26a9ab34b`；**设备侧与主机侧 sha 完全一致** → 传输无损，差异在设备文件本身。其余 3 件 GPU 固件与 2 件 BT 固件与声明值**完全一致**。
- 已定位机制：mdt = 148 B 头段（== 松散 `a630_zap.b00`）+ `b01` 内容容器；**本机 b01 段 ≠ dipper V12.5.2.0.QEACNXM 打包的 b01** → mdt 摘要随之不同（ROM 版本差异：本机 `V9.6.6.0.OECCNFD`）。段2 内容不在 mdt 内，由松散 `a630_zap.b02` 提供。
- 必须做的验证（三选一，按代价排序）：
  1. **接受本机值并记录基线**（推荐，代价最低）：`userland/build.sh:34-39` 对 GPU 4 件**只查存在、无摘要闸**，所以能否跑通不取决于这个 sha；把本机 4 件 sha 写进 `work/hackios/fw-gpu/SHA256SUMS` 作为本机基线。
  2. 交叉验证：从设备 ROM 的 `a630_zap.b00/b01/b02` 重新拼 mdt，确认与 `/vendor/firmware/a630_zap.mdt` 逐字节相同（证明本机固件自洽、只是版本不同）。
  3. 若真机 Adreno 630 起不来（`gpu=1` 后仍报 `THE GPU IS NOT STARTED` / zap 认证失败），再去找 dipper 版 mdt 对比 —— 但那是**回退到别人机型固件**，风险更高，不建议默认走这条。
- 验收判据：真机引导后 `mi8_adreno` 无 zap/GMU 报错，且 `mi8gpu_gmuclk=1`、`mi8gpu_zap_keep=1` 两条路径都走通。

> **并入说明**：原先的 T7（`nasm`/系统包结论，已由 §7.1 F20 与 §2-P7b 完全覆盖）与 T8（FD 的 FDF/DTB 仍是 dipper 的，属需人决策的 UNKNOWN，已归入 §7.2 U10/U11）不作为待办条目重复列；T8 的三条处理选项（① 按现状先测并取日志；② 新写 `equuleus.fdf.inc`，需 equuleus 的 DSDT/ButtonsDxe/DTB 来源授权；③ 只换 `FdtBlob_compat/equuleus.dtb`，需一份真正的 equuleus DT）随本条保留。

---

## 6. 回退手册

> 原则：**先恢复到能开机的状态，再谈数据**。所有回退都在 **recovery + uid=0** 下做；每条 `dd` 前先 `sha256sum` 校验源镜像。

### 6.1 GPT 回退

**（a）只撤 G4a（删掉 `darwin` 分区，保留 userdata 89.09 GiB）——最常用**

材料：`g4a-backup/pre-head.img`（sha `8f6ee35a…`）、`pre-tail.img`（sha `f031a18a…`），覆盖 LBA0..33 与 LBA30037982..30038015（`skip` = 目标 LBA − 30037982）。

```bash
cd <WORKSPACE>/work/8ud-baseline/g4a-backup
sha256sum pre-head.img pre-tail.img    # 必须 8f6ee35a…de566b65 / f031a18a…9adfe57
adb -s <DEVICE_SERIAL> reboot recovery && sleep 60 && adb -s <DEVICE_SERIAL> shell id    # 必须 uid=0
adb -s <DEVICE_SERIAL> push pre-head.img /tmp/pre-head.img
adb -s <DEVICE_SERIAL> push pre-tail.img /tmp/pre-tail.img
H=/tmp/pre-head.img; T=/tmp/pre-tail.img
# 顺序与写入相反：主头 → 主条目 → 备份头 → 备份条目
adb -s <DEVICE_SERIAL> shell "dd if=$H of=/dev/block/sda bs=4096 skip=1  seek=1        count=1 conv=notrunc; sync"
adb -s <DEVICE_SERIAL> shell "dd if=$H of=/dev/block/sda bs=4096 skip=2  seek=2        count=1 conv=notrunc; sync"
adb -s <DEVICE_SERIAL> shell "dd if=$T of=/dev/block/sda bs=4096 skip=33 seek=30038015 count=1 conv=notrunc; sync"
adb -s <DEVICE_SERIAL> shell "dd if=$T of=/dev/block/sda bs=4096 skip=29 seek=30038011 count=1 conv=notrunc; sync"
# 校验：读回 head/tail，与 pre 镜像逐字节比 + 重算 CRC 断言
adb -s <DEVICE_SERIAL> shell 'dd if=/dev/block/sda of=/tmp/rb-head.img bs=4096 count=34 2>/dev/null'
adb -s <DEVICE_SERIAL> shell 'dd if=/dev/block/sda of=/tmp/rb-tail.img bs=4096 skip=30037982 count=34 2>/dev/null'
adb -s <DEVICE_SERIAL> pull /tmp/rb-head.img . && adb -s <DEVICE_SERIAL> pull /tmp/rb-tail.img .
sha256sum rb-head.img rb-tail.img      # 必须分别 = 8f6ee35a… / f031a18a…
python3 patch_darwin.py verify pre-head.img pre-tail.img rb-head.img rb-tail.img   # 期望 entries_crc32=0xaf9a98f2、主头 0x0cdb0453、备头 0xaf4a6c85、非空条目 21
```
> 注意：**LBA30038014（陈旧条目数组）既不在 G4a 改动里、也不应回退时改**（pre 备份里的该 LBA 与现值本就相同，写回是幂等的但无必要）。

**（b）回到 G0 出厂基线（撤销 G2 + G4a：userdata 恢复 393216..30038010，无 darwin）**

材料：`g2-backup/g2-head.img`（sha `7ddd1af4…b3f2`）、`g2-tail.img`（sha `ba83b154…28fb`）。

```bash
cd <WORKSPACE>/work/8ud-baseline/g2-backup
adb -s <DEVICE_SERIAL> reboot recovery && sleep 60 && adb -s <DEVICE_SERIAL> shell id
adb -s <DEVICE_SERIAL> push g2-head.img /tmp/g0-head.img && adb -s <DEVICE_SERIAL> push g2-tail.img /tmp/g0-tail.img
H=/tmp/g0-head.img; T=/tmp/g0-tail.img
adb -s <DEVICE_SERIAL> shell "dd if=$H of=/dev/block/sda bs=4096 skip=1  seek=1        count=1 conv=notrunc; sync"
adb -s <DEVICE_SERIAL> shell "dd if=$H of=/dev/block/sda bs=4096 skip=2  seek=2        count=1 conv=notrunc; sync"
adb -s <DEVICE_SERIAL> shell "dd if=$T of=/dev/block/sda bs=4096 skip=33 seek=30038015 count=1 conv=notrunc; sync"
adb -s <DEVICE_SERIAL> shell "dd if=$T of=/dev/block/sda bs=4096 skip=29 seek=30038011 count=1 conv=notrunc; sync"
# 校验：非空条目 21、entries_crc32 必须回到 0x1037001e、主头 0x23057f22、备头 0x809417f4、userdata last=30038010
```
> **副作用（必读）**：GPT 会把 `sda21` 声明成 237,158,360 个 512 扇区，而 fs 只有 23,353,344 个 4096 块（≈ 186,826,752 扇区）→ **fs 小于分区**，这是**合法状态**（只是尾部浪费 ≈24 GiB），可以开机。若要把空间拿回来再跑 `e2fsck -f -y` + `resize2fs /dev/block/sda21`（不带尺寸 = 扩到分区尾）。撤销 G2 后 `darwin` 分区消失 → 分区内数据（目前为空）一并消失。

### 6.2 userdata 回退

- 材料：`work/8ud-baseline/g2-backup/userdata-first89g.img.gz` — **1,281,315,778 B**，sha256 **`a296feb5c721608b959188bce4116b8d6baef7e817e23174baef60677a1865c2`**，覆盖 `/dev/block/sda21` 前 **91,392 MiB = 95,831,457,792 B**（新 fs 只需 95,655,297,024 B）。`gzip -t` rc=0；解压前 100 MiB 与设备 `dd bs=1M count=100` 同 sha（`55d109e9…`）。
- 用途：**只用于「89.09 GiB 版 fs」的数据抢救**。
  ```bash
  cd <WORKSPACE>/work/8ud-baseline/g2-backup
  sha256sum userdata-first89g.img.gz          # 必须 a296feb5…1865c2
  adb -s <DEVICE_SERIAL> reboot recovery && sleep 60 && adb -s <DEVICE_SERIAL> shell id
  adb -s <DEVICE_SERIAL> push userdata-first89g.img.gz /tmp/ud.img.gz    # 1.2 GiB；若 /tmp 是 tmpfs 装不下就改用流式
  # 流式（推荐）：
  gzip -dc userdata-first89g.img.gz | adb -s <DEVICE_SERIAL> shell 'dd of=/dev/block/sda21 bs=1M conv=notrunc; sync; echo rc=$?'
  adb -s <DEVICE_SERIAL> shell 'e2fsck -fn /dev/block/sda21'             # 期望 rc=0（clean）
  ```
- **局限（必须知道）**：① **只覆盖前 89.09 GiB**；② 无法把旧 113.09 GiB 的 fs 原样整盘回滚 → 若已执行 §6.1(b)（GPT 回 G0），把 89 GiB 备份塞进 113 GiB 的 GPT 里只会得到「一个被截断的 fs」，**必须先恢复 post-G2 的 GPT（`g2-backup/post-head.img`/`post-tail.img`，sha `8f6ee35a…`/`f031a18a…`）再恢复 fs**，否则 e2fsck 会报大量错误；③ 备份时的 fs 是 **FBE 加密**的——恢复后能否解锁取决于 `/data` 的 key（在 `keystore`/`metadata` 分区里，本次未动），本环境**无法验证**能否挂载（U14）。
- **兜底（用户已授权）**：`/data` 数据不重要 → 若恢复失败，直接 `mke2fs -t ext4 -b 4096 /dev/block/sda21` 重建（G2 阶段记录：兜底为重建而非从备份恢复，理由「备份只覆盖 89.09 GiB 新边界，无法还原旧 113.09 GiB，重建比部分恢复更干净」）。

### 6.3 设备变砖时的最短恢复路径

1. **强制重启**：长按电源 10–15 s（`fastboot boot` 不落盘，通常这一步就好了）。
2. **能进 fastboot** → `fastboot devices` 有回显 → `fastboot reboot`；若 `boot` 分区被误写，重刷 Evolution X 的 boot：`fastboot flash boot <evolution-17 的 boot.img>`（本机构建产物 `rom/evolution-17/out/target/product/equuleus/boot.img` 67,092,480 B，**是否等于设备现值 UNKNOWN**）。
3. **能进 recovery**（`adb reboot recovery`，或按住 音量下+电源）→ 确认 `id` = uid=0 → **立刻做 §6.1(b)（回 G0 基线）** → 校验 `entries_crc32 == 0x1037001e`、`userdata last == 30038010` → `reboot`。
4. **GPT 恢复后仍起不来** → 说明问题不在 GPT：检查 `boot`/`vbmeta`/`dtbo` 是否被动过（本任务链**只改了 sda 的 GPT**，未写 `sde*` 任何分区；若这三块也没动过，则问题在别处）。
5. **最坏情况**：`/data` 挂不上 → 按 §6.2 兜底 `mke2fs` 重建（会丢 `/data`，用户已声明可接受）。

---

## 7. 已知事实与 UNKNOWN 分栏

### 7.1 实测确认（可直接引用，含证据位置）

| # | 事实 | 证据 |
| --- | --- | --- |
| F1 | `sda` 的 GPT LBA 单位 = **4096 B** | `recovery-authoritative.md` §1（`EFI PART` 只在 byte 4096；4096 下双 CRC PASS，512 下 entries CRC FAIL；pMBR size = N−1） |
| F2 | `N = 30,038,016`；`FirstUsable=6`；**`LastUsable=30038010`（N−6）**；`num_entries=32`、`sizeof=128`；`entry_lba` 主 2 / 备 **30038011**；备份头 **30038015** | 同上 §2/§4 |
| F3 | 尾部 LBA30038012/13 全零；**LBA30038014 = 陈旧条目数组**（userdata first=26607616，比现状低 100 GiB），三轮改写均未触碰 | 同上 §4；`g4a-report.md` §5 |
| F4 | `/data` = **ext4**（`s_magic=0xEF53`），`Block count=29,644,795`（= 原分区全长，无 FDE footer） | `recovery-authoritative.md` §6.1（tune2fs + `od` 原始字节双证） |
| F5 | `/data` 加密形态 = **FBE（fscrypt + ICE）**，非 FDE | 同上 §6.2（`ro.crypto.state=encrypted` + `/data` 直挂 sda21 + `fileencryption=ice`） |
| F6 | 缩容后 fs = **23,353,344 blocks**，`e2fsck -fn` rc=0，`stat -f` inodes 5,840,896 未变 → **原地缩容、未重建** | `g2-report.md` §3；`g2-verify.md` §1.2/§1.6 |
| F7 | GPT 未被 bootloader 扩回（两次重启后 `sda21` 仍 186,826,752） | `g2-report.md` §5；`g2-verify.md` §1.3 |
| F8 | **`darwin` 分区已存在且内核已识别**：`sda22` + `by-name/darwin`，24.00 GiB（6,291,451 LBA） | `g4a-report.md` §6 + `g4a-backup/logs/g4-3_nodes.log` |
| F9 | `darwin` 分区内**目前是空的**（未格式化/未写 cryptexes/darwin.img） | `g4a-report.md` §9 |
| F10 | `darwin.img` sha = **`9efb156f…5560`**，与 dipper `EXPECTED` **完全相同**；三段 `NXSB` 结构自洽 | `darwin-img-plan.md` §2/§4；本轮 `sha256sum` 复跑一致 |
| F11 | `darwin.img` 全成员清单 **无 SDM845 固件**（`a630`/`crbtfw`/`crnv21`/`tas2557`/`firmware-5.bin` 各 0 命中） | `darwin-img-plan.md` §1.3（`rootfs.slt` 7,634,426 行扫描） |
| F12 | `boot-equuleus.img` 6,567,936 B / sha `8f34e2f7…b18aa`；`loader.efi` 72,704 B / sha `cc4e117c…be362`；**FV 内嵌入的就是这个 72,704 B 件（不是 68,096 B 预置件）** | `g4b-build-report.md` §1；`g4b-artifact-verify.md` §3.3（本轮 sha 复跑一致） |
| F13 | FD `FvLength=0x700000=7,340,032` == FD_SIZE == BlockMap 1792×4096；FFS **85** 个 | `g4b-artifact-verify.md` §4 |
| F14 | 身份 PCD = `Xiaomi` / `MI 8 UD` / `equuleus`（连续块 @FVMAIN+0x470068）；裸 `MI 8` 仅 1 次 | 同上 §5.1 |
| F15 | `XNUP` 头存在（72 B，`usb` 标记 + 字段 2/49），**头之后无 payload 字节** | 同上 §6 |
| F16 | loader 二进制内 `dipper` **只 1 处**（`.rdata` @0xC50C，与 `ranges/super/hyp/arm-io/chosen` 同字面量池）；`equuleus` 0 次、`MI 8` 0 次 | `loader-dipper-string-analysis.md` §1.3/附录 |
| F17 | 33 项 dipper 默认值在 equuleus 上**会生效**（`device_type` 由 loader 用 `fb_base=0x9D400000`/Kryo MIDR 选定 `platform_dipper`） | `g4b-report.md` §4；`EQUULEUS-PARAMS.md` §5 |
| F18 | 6 个常量已落位且 preflight 6/6 PASS：`BLOCK_DARWIN_FIRST 23746560`、`LAST 30038010`、`TYPE 7c3457ef-…`、`UNIQ 3cdc8b69-…`、`UFS_DARWIN_FIRST 23746560`、`UFS_DARWIN_BLOCKS 6291451` | `EQUULEUS-PARAMS.md` §3；`build-env-report.md` §6 |
| F19 | 构建可复现：`bash work/hackios/build-equuleus-loader-uefi.sh` **rc=0，端到端 29 s** | `g4b-build-report.md` §3（日志 `g4b-build-20261201-153648.log` 541 KB） |
| F20 | `nasm` **不需要**（AARCH64-only 构建实证）；`iasl`/`dtc`/`clang`/`lld-link` 均取自 ROM prebuilts，无需装包 | `g4b-build-report.md` §2；`build-env-report.md` §2.2 |
| F21 | iOS 侧 8 个必下文件全部 COMPLETE；7/7 可校验摘要 `sha256sum -c` OK | `DOWNLOAD-REPORT.md` §1 |
| F22 | 设备固件 6/6 设备侧==主机侧 sha；`a630_zap.mdt` 与 dipper 声明值**不同**（ROM 版本差异，机制已定位到 b01 段） | `firmware/README.md` |
| F23 | 设备当前（最后记录）为 **Android 17**，`boot_completed=1`，`/data` RW_OK，darwin 节点存在 | `g4a-backup/logs/g4-1_devices.log`、`g4-2_android_state.log` |
| F24 | **XNU 内核已构建**（不再是 UNKNOWN）：`mach.development.bcm2837` 15,713,184 B / `cbef0d08…`，`.unstripped` 19,632,912 B / `603d3a22…`，`.dSYM` 63 MB，`Mach-O 64-bit arm64`，构建日志 `error:` 0 次 | `g5-kernel-report.md` §5/§6（日志 `g5-kernel-20261201-155618-build.log`）；本轮 `sha256sum` 复跑一致 |
| F25 | 内核常量经**反汇编**确认：`_redwood_ufs_init` 内 `mov w,#0x5800; movk w,#0x16a,lsl#16` = 23,746,560，`mov w,#0xfffb; movk w,#0x5f,lsl#16` = 6,291,451；与 dipper 参考 sha `01bc508a…56ca0` 不同属**预期**（BLOCKS 6291451 vs 6291454） | `g5-kernel-report.md` §6/§7 |
| F26 | userland 与 payload 均已产出：`root.apfs` 10,702,848 B / `dbd85334…`、`flashboot.apfs` 4,194,304 B / `13fb98d6…`（日志收尾 `Host compilation completed.`）；`payload.bin` **26,416,264 B**，XNUP magic `584e 5550` + length 字段 26,416,256，条目 `kernel 15713184 / ramdisk 10702848 / cmdline 127` | `g5-payload-report.md` §1/§3/§4；本轮 `xxd`/`stat` 复跑一致 |
| F27 | `build-payload.py` **已参数化**（`--boot-img` / `BOOT_IMG`），硬编码 `boot-dipper.img` 已消除 | `tools/build/build-payload.py:50-52,71-81`；`work/hackios/build-payload-equuleus.diff` |

### 7.2 仍是 UNKNOWN（逐条给原因）

| # | UNKNOWN | 原因 / 为什么现在拿不到 |
| --- | --- | --- |
| U1 | lpdump 的 **logical partition group 明细** | recovery 内**无 `lpdump`/`lptools` 二进制**（只有 `liblp.so`），且 `by-name` **无 `super`** 节点（retrofit 三块拼装）→ 不是权限问题；本轮按约束未自解析 super metadata |
| U2 | **LBA30038014 陈旧条目表的来历**（userdata first=26607616） | 只能证明「本盘曾被切过 100 GiB 区间并回滚过」，谁在何时做的、是否有关键副作用：无日志可查 |
| U3 | **8UD 面板实际分辨率/行宽** | `facts.md` D.5 未采到（`qcom,mdss-dsi-panel-width/height` 不在该节点、`/sys/class/drm` 未展开）；直接影响 `fb_native=2` 的 1125×2436 缓冲是否正确（§5-T5） |
| U4 | 8UD **后置闪光灯**到底走 PMI8998 还是 LM3644 | `redwood_torch.c` 未定、DT 只有 `leds-lm3644@0x63` + `rtmv20@0x34`；`haptic` 同理由 → 故在 §5-T4 用 `torch=0 haptic=0` 先关掉 |
| U5 | 8UD `haptic` 是否 PMI8998 `qpnp-haptics` | 未采到 8UD 的 haptic DT 节点/SPMI 从地址 |
| U6 | 设备 **bootloader 解锁状态** | 数据自相矛盾：`ro.boot.flash.locked=1`（锁定）却能跑自编 Evolution X；`ro.boot.verifiedbootstate=green` 而 `/proc/cmdline` 写 `orange`。**`fastboot boot/flash` 前必须先 `fastboot getvar unlocked` 实测** |
| U7 | `fts=1 fts_steps=6` 与 8UD `st_fts_e8.ftb` 的 FTM5 时序**是否兼容** | 需真机日志（本链禁 adb 时未取得）；故首检先 `fts=0` |
| U8 | `gpu=0` 时 iOS 能否进可用桌面 | 上游只说「用软件渲染器画」，`docs/` 无实测记录 |
| U9 | darwin 分区在 UEFI 侧的四项校验能否通过（`unit==0`、`block_size==4096`、`blocks==6291451`、`read_only==0`） | 需真机进 UEFI 才能验（`g4a-report.md` §9 明列） |
| U10 | FDF 复用 `dipper.fdf.inc` 的真实后果（ButtonsDxe/DSDT/polaris DTB） | 结构已证实（DTB 1,033,382 B 在 FV 内 offset `0x1cfc64c`，机型名 `Xiaomi Mi MIX 2S`），但**按键映射/ACPI 在 8UD 上会怎样**无实测 |
| U11 | `FdtBlob_compat/equuleus.dtb` 与 `dipper.dtb` 字节相同 → 传给 macOS 的 DT 是 dipper 的，**是否可接受** | 需决策 + 真机；无 equuleus 专用 compat DTB 来源（设备 `boot` 分区不可读） |
| U12 | `a630_zap.mdt` 差异**是否影响 GPU 启动** | 机制已定位（b01 段不同），但「换成 V9.6.6.0 的 mdt 能不能跑」只能靠真机（§5-T6） |
| U13 | **此刻**的设备状态（Android / recovery / fastboot / 关机） | 本任务禁 adb/fastboot；最后一次记录是 15:46 的 Android 17（见 F23） |
| U14 | `userdata-first89g.img.gz` 恢复后**能否挂载**（FBE key 是否仍在 `keystore`/`metadata`） | 需真机 recovery 实测；FBE 的 key 未备份（本链只备份了 sda21 的前 89 GiB 原始字节） |
| U15 | `payload.bin`（26,416,264 B）**未上机验证** | 本轮禁 adb/fastboot；主机侧只证明了打包链路自洽与身份字符串（§2-P11），设备侧 RAM 引导 / 内核加载未测 |
| U16 | `boot-equuleus.img` **能否真机引导** | 一次都没跑（只做过主机侧结构验证） |
| U17 | `/vendor/etc/fstab.qcom` 中「无 `metadata_encryption`」 | 沿用上一轮 Android 内采集值；本轮 recovery 内 `/vendor` 未挂载，无法现场复核 |
| U18 | T1 方案 B（流式 dd 8 GB）的**可行性与速率** | 未实测；adbd 是否允许 root shell 从 stdin 收 8 GB 二进制未验证 |
| U19 | `boot-equuleus.img` 尾部 **DTB 追加段（496,944 B）的实际内容** | 本轮仅校验了位置与 magic，**未细查**段内节点/机型；它与 U10/U11 同源（很可能仍是 dipper DT） |

---

## 附：一致性自检（写这份报告时实跑的只读命令）

```
$ sha256sum work/images/darwin.img
9efb156f417e32b6f92d709af33c0e8e584693c3fbd29eaf139b57eee3735560   # == dipper EXPECTED ✔
$ sha256sum work/edk2/boot-equuleus.img work/hackios/xnuloader/loader.efi work/packages/xnuloader-usb.bin
8f34e2f7…2b18aa / cc4e117c…debe362 / e2e38c86…8dc41d               # 与报告一致 ✔
$ sha256sum g2-backup/{g2-head,g2-tail,post-head,post-tail}.img g4a-backup/{pre-head,pre-tail,post-head,post-tail}.img
7ddd1af4… / ba83b154… / 8f6ee35a… / f031a18a… / 8f6ee35a… / f031a18a… / 95500a93… / b5915b63…
# 交叉验证成立：g2 的 post == g4a 的 pre ✔（证明 G2→G4a 之间 GPT 未被改写）
```

> 本轮未执行：任何 `adb`/`fastboot`、任何构建、任何设备写入。唯一写入的文件 = 本报告。