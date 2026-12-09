# equuleus 移植档案（过程记录与复现脚本）

**English** | [简体中文](zh-CN/README.md)

本目录是 Xiaomi Mi 8 UD / Mi 8 Pro（代号 **equuleus**，SDM845）上 iOS 双系统移植工作的**公开过程记录与可复现脚本存档**。

来源为本地证据目录 `work/8ud-baseline/`（61 份 `.md` 报告）与 `work/runs/*/`（8 个 `build.sh` + 9 个 `verify_*.py`），经**副本导出 + 脱敏**后发布于本目录。**原始证据文件保持不变**，本目录只承载可在公开仓库中审阅的部分。

## 脱敏说明（Important: Sanitization）

所有文件在导出时已做下列替换，**不是原始字节**：

| 类别 | 原值 | 本目录中的占位符 |
|---|---|---|
| 设备 Wi-Fi MAC | 真实单播 MAC | `00:11:22:33:44:55` |
| adb 设备序列号 | 真实 8 位 hex 序列号 | `<DEVICE_SERIAL>` |
| 工作区绝对路径 | 本地家目录下的仓库路径 | `<WORKSPACE>` |
| 家目录路径 | 本地家目录 | `<HOME>` |
| 主机名 | 本地主机名 | `<HOSTNAME>` |
| 本地用户名 | 本地账户名 | `<USER>` |
| 上游提交者邮箱 | 真实邮箱 | `<UPSTREAM_AUTHOR_EMAIL>` / `<UPSTREAM_COMMITTER_EMAIL>` |

说明与边界：

- 脱敏只做**文本替换**，不改变命令结构；因此直接照抄含 `<DEVICE_SERIAL>` / `<WORKSPACE>` 的命令**不会执行成功**，必须替换回自己的设备序列号与工作区路径。
- 报告中的 `local/` 路径分两类，**均按原样保留**，因为它们属于项目规范或设备侧路径，不含个人隐私：
  - 仓库规范的本地目录（如 `local/wifi-mac`、`local/ios-reference`、`local/theos`、`local/edk2-sdm845`）——见 `docs/development/DEVELOPMENT.md` 的 `local/` 管理规则；
  - 设备侧 Android 临时目录（如 `/data/local/tmp/...`）。
- 型号标识（`M1807E8A` 认证串、`RMX5010` 无关设备型号）属于公开机型信息，未替换。
- 报告中的 SHA-256 校验值、GPT 分区表 LBA 常量、LBA 区间等**技术常量未做改动**，它们是复现所必需的，且不构成个人标识。

## 目录结构

```
docs/equuleus/
├── README.md                  # 本文件
├── zh-CN/README.md            # 中文版
├── reports/                   # 61 份移植过程报告（.md，来自 work/8ud-baseline/）
└── scripts/                   # 复现脚本，按 work/runs/ 轮次分子目录
    ├── b1-official-shape/     #   build.sh + verify_shape.py
    ├── dd1-gcc5/              #   build.sh + verify_dd1.py
    ├── jj1-loader-fix/        #   build.sh + verify_jj1.py
    ├── kk1-payload-embedded/  #   build.sh + verify_kk1.py
    ├── m1-dtb-format-fix/     #   verify_fmtfix.py
    ├── rr1-logdump/           #   build.sh + verify_rr1.py
    ├── vv1-flashboot-ramdisk/ #   build.sh + verify_vv1.py
    ├── xx1-combined-apfs/     #   build.sh + verify_xx1.py
    └── yy1-stage0-md0/        #   build.sh + verify_yy1.py
```

## 报告索引（按主题分组）

报告文件名保持原样（如 `g4b-build-report.md`），与正文中的交叉引用一致。**先读** `reports/README.md`、`reports/ARCHIVE-MANIFEST.md`、`reports/pending-report.md` 三份元文档。

### 0. 总览与里程碑

| 文件 | 内容 |
|---|---|
| `FINAL-REPORT-20261201.md` | 移植全过程最终报告（权威总览） |
| `MILESTONE-xnu-booted.md` | XNU 内核首次在 equuleus 上启动 |
| `MILESTONE-ios-booted.md` | iOS 16.5 在 equuleus 上完整运行 |
| `README.md` / `ARCHIVE-MANIFEST.md` | 归档说明与全部文件清单 |
| `pending-report.md` | 无人值守阶段交接（待办 / 不确定项 / 下一步） |
| `CLEANUP-LOG.md` | 工作目录清理记录 |

### 1. 实机基线与差异调研（只读）

| 文件 | 内容 |
|---|---|
| `facts.md` | 8UD 只读实机基线事实清单（分区、`/proc/cmdline`、SoC 常量） |
| `diff-vs-dipper.md` | equuleus 与 dipper（Mi 8）差异表 |
| `panel-resolution-verify.md` | 面板真实分辨率实测 + `fb_native` 语义核实 |
| `recovery-authoritative.md` | Evolution X recovery 下 GPT / lpdump / userdata 权威只读核对 |
| `correction-lba-units.md` | GPT LBA 口径（512 vs 4096）复核 |
| `zap-mdt-analysis.md` | `a630_zap.mdt` 版本差异与 A630 ZAP 认证 |
| `ddd1-magic-address-safety.md` | warm-reset magic 地址在 equuleus 上的安全性 |
| `token-semantics.md` | dipper 默认 33 项 device token 的真实语义 |

### 2. 构建环境与工具链

| 文件 | 内容 |
|---|---|
| `aa1-docker-setup.md` / `cc1-docker-image-ok.md` | Docker 构建环境搭建与镜像重建 |
| `toolchain-options.md` | 可用老工具链调查 + 免补丁重编方案 |
| `dd1-gcc5-build.md` | 容器内 GCC5 编译「零 BaseTools 补丁」UEFI |
| `edk2-check.md` | edk2-sdm845 上游是否存在 equuleus / sdm845-generic port |
| `kcxt-fork-analysis.md` | kcxt/edk2-sdm845 fork 的 equuleus 支持分析 |
| `uefi-base-investigation.md` | BootShim 的 `UEFI_BASE` / `UEFI_SIZE` 取值 |
| `bbb1-bootmenu-design.md` | 双系统引导设计分析 |
| `ios-download-plan.md` | iOS 侧下载清单 · 来源 · 校验 · 空间核算（未执行下载） |

### 3. 分区改造与备份恢复

| 文件 | 内容 |
|---|---|
| `darwin-partition-spec.md` | darwin 分区 GPT 身份与 8UD 最小改动集 |
| `g2-report.md` / `g2-verify.md` | `/data` 缩容 113.09 → 89.09 GiB + 原地改 GPT |
| `g4a-report.md` | 在 GPT 中新建 darwin 分区 |
| `d1-flash-darwin-report.md` | fastboot 写入 `darwin.img` → darwin 分区 |
| `darwin-img-plan.md` | darwin.img 能否复用 dipper 产物 + 实建记录 |
| `t1-restore-boot-after-4th-attempt.md` / `u1-restore-boot-via-fastbootd.md` / `gg1-restore-after-xnuloader.md` / `z1-restore-after-official-test.md` | 各次 boot 分区恢复路径（fastboot / fastbootd / 备份回写） |

### 4. DTB 与 boot 镜像形状

| 文件 | 内容 |
|---|---|
| `dtb-fix-report.md` | 用设备真实 equuleus DTB 替换 dipper DTB |
| `dtb-format-fix.md` | 复刻 boot 镜像的 18 份串联 DTB 格式 |
| `official-vs-ours.md` | 官方 `boot-equuleus.img` 与自建镜像结构对比 |
| `v1-official-shape-build.md` | 把 UEFI 打成官方形状（仅生成、不刷写） |
| `loader-dipper-string-analysis.md` | loader 内 `dipper` 字符串用途与处理结论 |
| `g4b-artifact-verify.md` | `boot-equuleus.img` / `loader.efi` 产物独立复核 |

### 5. UEFI / loader / payload 构建

| 文件 | 内容 |
|---|---|
| `g4b-report.md` / `g4b-build-report.md` | hackios 源码树 + patch + equuleus 常量；loader.efi 构建 |
| `jj1-loader-fastboot-fix.md` | loader.c 里 fastboot「枚举成功但不响应」的定位与修复 |
| `g5-kernel-report.md` | XNU 内核构建 |
| `g5-payload-report.md` | payload 打包 |
| `g6-candidates-report.md` | 两个 payload 候选（A 保守 / B 带 `--wifi`） |
| `kk1-payload-embedded.md` | 把 payload 打进 XNUP 容器 |
| `uu1-ramdisk-vs-rootapfs.md` | payload 的 `ramdisk` 与 `root_apfs` 优先级 |
| `vv1-flashboot-ramdisk.md` | 把 `flashboot.apfs` 装进 `ramdisk` 槽（md0） |
| `xx1-combined-apfs.md` | `flashboot.apfs` + `root.apfs` 合并成单个 APFS 容器 |
| `yy1-stage0-md0.md` | stage0 挂载 `/dev/md0` 的 redwood 卷 |

### 6. 真机引导测试序列（按时间顺序）

| 文件 | 内容 |
|---|---|
| `f1-boot-test-report.md` | 首次引导测试（`fastboot boot` 候选 A） |
| `w1-boot-test-b1-shape.md` | 第 5 次：官方形状 header + dipper DTB |
| `i1-boot-test-with-real-dtb.md` | 刷入真实 DTB 后的引导测试 |
| `p1-boot-test-18dtb.md` / `q1-boot-test-18dtb.md` | 18-DTB 新镜像刷写与引导测试 |
| `nn1-oneshot-boot-test.md` | oneshot 镜像刷写测试（无 usb 标记） |
| `rr1-logdump-enable.md` / `ss1-logdump-capture.md` | 打开 `logdump`（sda16）并成功取回内核日志 |

### 7. 根因分析

| 文件 | 内容 |
|---|---|
| `oo1-usb-suspend-analysis.md` | USB 卡在 `DEV_STATE_SUSPENDED` 的主机侧分析 |
| `qq1-dipper-usb-strategy.md` | dipper-xnu 对 USB 问题的实际处理方式 |

## 脚本用途

`scripts/<run>/` 下每个子目录对应 `work/runs/` 的一轮构建/校验，目录名与报告编号一致（`b1`、`dd1`、`jj1`、`kk1`、`rr1`、`vv1`、`xx1`、`yy1`、`m1`）：

- **`build.sh`**：该轮的镜像/产物构建脚本（调用 UEFI、XNU、payload 打包或 boot 镜像组装流程）。开头通常以 `${WS:-<WORKSPACE>}` 声明工作区根，可用环境变量 `WS` 覆盖，不必改文件。
- **`verify_*.py`**：该轮产物的主机侧校验脚本（长度、magic、DTB 串联数、sha256、APFS 容器结构等断言），用于在**不接触设备**的前提下复现“产物是否符合预期”的判定。

复现前置条件（缺一不可，脚本本身不含这些输入）：

1. 已按 `docs/development/DEVELOPMENT.md` 检出对应上游 commit 与 `patches/`；
2. 已构建出该轮依赖的 UEFI / XNU / payload 中间产物（报告中有 sha256 可对照）；
3. 需要设备侧操作时，由设备持有者本人执行；脚本**不含**任何自动刷写/擦除逻辑。

脚本语法已在本仓库验证通过（`bash -n` 全部通过，`python3 -m py_compile` 全部通过），但**未在本目录内实跑**（缺少 `work/` 下的中间产物）。实跑结论请以 `reports/` 中对应报告为准。

## 明确不包含的内容（Scope）

本目录**不包含任何镜像、固件、IPSW、APFS 容器、内核缓存、SDK、系统镜像或原始设备日志**：

- 无 `*.img`、`*.bin`、`*.efi`、`*.fd`、`*.apfs`、`*.dtb`、`*.gz` 等二进制/大体积文件；
- 无 `*.log`、`raw/` 原始抓取目录、`dmesg` 转储；
- 无 Apple 版权材料（IPSW、iBoot、kext 二进制）与 Qualcomm/Xiaomi 专有固件。

本目录只含**文本报告与构建/校验脚本**，用于记录过程与复现方法。所有二进制产物必须由读者从合法来源自行取得或自行构建；报告中的 sha256 仅用于校验，不可用于分发。

### 已知断链（Dangling references）

报告正文保留了原始记录，因此会引用**本目录不存在的路径**，这是刻意为之：

- 约 320 处引用 `work/...` 下的产物（`*.img` / `*.efi` / `*.fd` / `*.apfs` / `*.dtb` / `*.gz`）——属于本地构建产物，需自行重建；
- 约 60 处引用 `raw/` 原始抓取目录（`adb`/`dmesg` 转储）——属于原始设备日志，未导出；
- 报告之间的相对路径引用（如 `pending-report.md §6.1`）在本目录内**依然有效**，因为文件名未改。

阅读时请把上述引用当作「复现时需要自行生成的输入」，而不是仓库内缺失的文件。

## 相关文档

- `docs/STATUS.md` — 产品能力现状
- `docs/validation/VALIDATION.md` — 验证记录与证据索引
- `docs/development/DEVELOPMENT.md` — 目录规范与当前开发交接
