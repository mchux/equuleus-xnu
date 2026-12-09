# `work/8ud-baseline/`：equuleus（小米 8 屏幕指纹版 / Mi 8 UD）iOS 双系统移植 —— 基线与报告归档目录

本目录是 2026-12-01 全部移植工作（基线采集 → 分区改造 → 主机侧构建 → 引导测试 → 根因分析）的**报告与证据归档**，以 `.md` 报告 + `raw/` 原始抓取为主，**文件位置已固定，请勿移动或重命名**（报告之间存在大量相对路径与文件名交叉引用）。

- 完整文件清单（谁在哪、多大、可否重建）：**`ARCHIVE-MANIFEST.md`**
- 无人值守阶段交接（待办 / 不确定项 / 下一步）：**`pending-report.md`**
- 本次目录清理记录（删了什么、为什么可删、回收多少）：**`CLEANUP-LOG.md`**

## 关键报告导航（按主题）

### 1. 基线 / 设备事实
- `facts.md` —— 只读实机基线事实清单（采集于 13:54–14:00）
- `recovery-authoritative.md` —— recovery 下 `sda` GPT / `lpdump` / userdata 的权威只读结论
- `correction-lba-units.md` —— GPT LBA 口径（512 vs 4096）与 dipper patch 的 `BLOCK_DARWIN_*` 口径复核
- `diff-vs-dipper.md` —— 8UD(equuleus) vs 小米8(dipper) 差异表
- `panel-resolution-verify.md` —— 面板真实分辨率实测 + `fb_native` 语义核实
- `zap-mdt-analysis.md` —— `a630_zap.mdt` 版本差异是否导致 A630 ZAP 认证失败

### 2. 分区改造（G2 / G4a）
- `g2-report.md` —— `/data` 缩容 113.09 → 89.09 GiB + 原地改 GPT（userdata `last_lba`）
- `g2-verify.md` —— G2 独立只读复核
- `g2-backup/`（含 `BACKUP-MANIFEST.md`、`raw/`）—— G2 前的备份物
- `g4a-report.md` —— 在设备 GPT 新建 `darwin` 分区（idx22，仅新增 1 条条目）
- `g4a-backup/` —— G4a 前的备份物
- `gpt-authoritative/`（含 `raw/`）—— 权威 GPT 转储
- `darwin-partition-spec.md` —— darwin 分区的 GPT 身份与 8UD 最小改动集（只读调研）

### 3. 主机侧构建
- `ios-download-plan.md` —— iOS 侧下载清单 / 来源 / 校验 / 空间核算
- `darwin-img-plan.md` —— `darwin.img` 能否复用 dipper 产物 + 实建记录（含 APFS 段布局与校验口径）
- `g4b-report.md` —— hackios 源码树 + dipper patch + equuleus 常量
- `g4b-build-report.md` —— 构建 `loader.efi` + equuleus UEFI，产出 `boot-equuleus.img`
- `g4b-artifact-verify.md` —— `boot-equuleus.img` / `loader.efi` 独立复核
- `g5-kernel-report.md` —— XNU 内核构建（15:56→16:03，约 7 分钟 / 24 核）
- `g5-payload-report.md` —— payload 打包（接管超时中断的 50fa3418）
- `g6-candidates-report.md` —— 两个 payload 候选（A 保守 / B `--wifi`）
- `edk2-check.md` —— 上游 edk2-sdm845 是否存在 equuleus / sdm845-generic port（G1 结论）
- `uefi-base-investigation.md` —— BootShim 的 `UEFI_BASE` / `UEFI_SIZE` 在 equuleus 上应取何值
- `loader-dipper-string-analysis.md` —— loader 内 `dipper` 字符串用途与 8UD 处理结论
- `token-semantics.md` —— dipper 默认 token 真实语义（首引导决策依据）
- `kcxt-fork-analysis.md` —— kcxt / edk2-sdm845 fork 的 equuleus 支持分析

### 4. 引导测试 / 刷写
- `d1-flash-darwin-report.md` —— **`darwin.img` 刷写成功**（经 fastbootd 路径），附回读记录 `d1-readback*.log`
- `f1-boot-test-report.md` —— 首次 `fastboot boot` 引导测试（dipper DTB 版 A 候选）
- `i1-boot-test-with-real-dtb.md` —— 真实 equuleus DTB 版引导测试
- `dtb-fix-report.md` —— 用真实 DTB 替换 dipper DTB，重建 UEFI / boot 镜像（未刷写）
- 过程日志：`d1-flash.log`、`d1-flashd.log`、`h-build.log`、`dtc-fs.warn.log`、`dtdump/`

### 5. 根因分析 / 结论
- `f1-boot-test-report.md` §9 —— 引导链在 BootShim/UEFI 最早段即失败（USB 零枚举）
- `i1-boot-test-with-real-dtb.md` §7 —— **换真实 DTB 未改变引导行为 ⇒ DTB 不是根因**
- `uefi-base-investigation.md` —— `UEFI_BASE`/`UEFI_SIZE` 无默认值，须命令行显式传入
- `pending-report.md` §7 —— 不确定项汇总（U1…U13，含 bootloader 解锁状态、当前设备状态 UNKNOWN）

### 6. 二进制素材
- `boot-backup.img`（64 MiB）—— 设备 `boot` 分区原始备份
- `equuleus-real.dtb` / `equuleus.dtb.bak-dipper-copy` —— 真实 DTB 与 dipper 副本对照
- `backups/`（含 `README.md`）—— 其他设备侧备份

## 当前设备状态（最后已知）

| 项 | 状态 |
|---|---|
| 设备 | Xiaomi Mi 8 UD / `equuleus` / serial `<DEVICE_SERIAL>`（SDM845，A-only，retrofit 动态分区） |
| 最后记录（15:46） | Android 17 正常启动（`adb devices` = `<DEVICE_SERIAL> device`，`boot_completed=1`） |
| 此后动作 | D-1 已刷 `darwin.img` 到 `darwin` 分区；F 任务与 I 任务两次 `fastboot boot` 测试**均失败**（USB 零枚举、卡 logo），F 任务事后已把 `boot` 分区按字节恢复原样 |
| **此刻状态** | **UNKNOWN**（本轮清理禁 adb/fastboot，未触碰设备，见 `pending-report.md` U13） |
| `darwin` 分区内容 | 已写入 `darwin.img`（sha256 `9efb156f…5560`），内容回读校验未做（UNKNOWN） |

### 恢复 / 下一步命令（**注意：本轮清理未执行任何设备命令**）

```bash
# 1) 回到 Android（若卡在 logo / fastboot）
#    长按电源 10–15 s 强制重启；fastboot 界面下：
fastboot reboot

# 2) 物理按键进 recovery（Evolution X）恢复 boot 分区（i1 失败后必需）
#    或用备份镜像从主机恢复（需解锁且用 fastbootd/recovery 的 dd 路径）
fastboot flash boot work/8ud-baseline/boot-backup.img   # 绝不要覆盖 Android 的 64 MiB boot 分区，除非确认要回退

# 3) 仅临时引导、不落盘（推荐，掉电即回 Android）
fastboot boot work/edk2/boot-equuleus.img

# 4) 主机侧重建设备侧产物（本轮已删 rootfs.apfs，4 秒可再生）
head -c 5628755968 work/images/darwin.img > work/images/rootfs.apfs
```

> ⚠️ `fastboot boot` 不写盘；`fastboot flash boot` 会覆盖 Android 的 boot 分区，回退需重刷 Evolution X 的 `boot.img`。设备 bootloader 解锁状态存在数据矛盾（`pending-report.md` U6），下发 `fastboot` 前先 `fastboot getvar unlocked` 实测。