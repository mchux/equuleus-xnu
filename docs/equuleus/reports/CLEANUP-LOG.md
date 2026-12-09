# CLEANUP-LOG：工作目录清理记录（N 任务）

- 执行时间：2026-12-01 18:47–18:55 CST（主机时钟）
- 性质：**只删「可快速重建的临时物」**；未移动/重命名任何已有文件；未执行任何 `adb` / `fastboot`；未装包、未下载。
- **`rom/evolution-17/`（433 GB AOSP 树）全程只读，未删/未改/未移动任何内容**（证明见 §3）。

## 1. 逐项处置表

| 路径 | 删除前大小 | 是否删除 | 验证结果（实测） | 重建命令 | 备注 |
|---|---|---|---|---|---|
| `work/images/rootfs.apfs` | 5,628,755,968 B（5.24 GiB） | ✅ 已删 | **强证明**：`sha256(rootfs.apfs)` = `sha256(head -c 5628755968 darwin.img)` = `9f430a582b86dd422bba74b66b16b1e0311af570a533b87e4b17014e996579a3`；offset 32 处 4 字节 = `NXSB`；同时 `darwin.img` 完好（sha256 = `9efb156f…5560` = `work/images/SHA256SUMS` 记录值） | `head -c 5628755968 work/images/darwin.img > work/images/rootfs.apfs`（实测 4.2 s，逐字节等价） | 该文件就是 `darwin.img` 的第 1 个 APFS 段，故删它**不改动** `darwin.img`。注意 `pack-darwin.py` 在 `darwin.img` 已存在时会直接拒绝（"Output already exists"），所以重跑它必须先移走 `darwin.img`；日常重建用上面的 `head -c` 即可 |
| `work/ios-download/sources/mesa-25.0.7.tar.xz` | 46,849,080 B | ✅ 已删 | 已解包且有构建产物：`work/hackios/xnu-deps/build/mesa/mesa-25.0.7/` 存在（`ls -d` 退出码 0） | 重下：`https://…/mesa-25.0.7.tar.xz`，`sha256 = cf5762…`（见 `work/ios-download/SHA256SUMS`、`ios-download-plan.md:66-67`） | 解包树与 build 产物均保留，删 tarball 不影响现有构建 |
| `work/ios-download/sources/linux-7.0.14.tar.xz` | 157,262,664 B | ✅ 已删 | **本地从未解包**（全盘 `find` 无 `linux-7.0.14*` 目录），用途是 ath10k 源码（Wi-Fi 阶段，`ios-download-plan.md:66` 标注"可延后"） | 重下：`https://cdn.kernel.org/pub/linux/kernel/v7.x/linux-7.0.14.tar.xz`，`sha256 = de9999b7…`（已记录于 `SHA256SUMS` + 计划表） | ⚠️ 重建**依赖网络**，本地无副本。Wi-Fi（g6-b）阶段开始前需先重下 |
| `work/ios-download/sources/freebsd-15.1-src.txz` | 253,039,000 B | ✅ 已删 | **本地从未解包**（全盘 `find` 无 `freebsd-15.1*` 目录），用途是 LinuxKPI 源码参考 | 重下：`https://download.freebsd.org/releases/amd64/15.1-RELEASE/src.txz`，`sha256 = cf5762da…` | ⚠️ 同上有网络依赖 |
| `tmp/edk2-sdm845-check/`（`repo` = edk2-porting/edk2-sdm845 @ `e195262`） | 149,726,562 B（142 MiB） | ✅ 已删 | G1 结论已落盘（`edk2-check.md`）；`work/edk2/` 是同一 commit（`e195262`）的本地工作树，`tools/BootShim/Makefile` 仍可查；无任何脚本/构建引用该 tmp 路径（`grep -l` 无命中） | `git clone --depth 1 https://github.com/edk2-porting/edk2-sdm845 tmp/edk2-sdm845-check/repo` | 只读核查副本，非构建输入 |
| `work/runs/g5-equuleus-payload/` | 63,669,277 B（56 MiB） | ❌ **未删** | **验证不通过**：`boot-equuleus.img` 与 `g6-a-conservative/` 相同（`8f34e2f7…b18aa`），但 **`payload.bin` 不同**：g5 = `4f6878bb35bf41fe…20b0717`，g6-a = `a2d1f6cb6ff52370…c62f7122c`；`cmdline.txt`/`manifest.json`/`SHA256SUMS` 亦不同 | — | 按任务规则「哪怕差 1 字节也不删」。差异定位：g6-a 是 `--wifi` 之外的保守版重建（cmdline/manifest 时间戳与新 `build-payload.py`），payload 内容确为不同产物，保留作溯源 |
| `tmp/pi-github-repos/runtime-m46R4x/` | 38,728,332 B（33 MiB） | ❌ **未删** | 分析结论已落盘（`kcxt-fork-analysis.md`，39 KB，18:43，为最新报告），但该目录 **remote = `youzjuzi/dipper-xnu.git`**（HEAD `5fcd752`），正是任务要求"保留（后续查 patch 细节）"的 dipper-xnu 参考仓；且 `runtime-tUh3Gc/` 在本机**已不存在** | `git clone --depth 1 https://github.com/youzjuzi/dipper-xnu.git` | 身份冲突（任务把 m46R4x 当 kcxt fork、把 tUh3Gc 当 dipper-xnu，实测相反/仅存其一）→ 保守不删；仅 33 MiB，回收价值不足以承担"参考仓消失"的风险 |
| `tmp/pi-github-repos/runtime-tUh3Gc/` | — | ➖ 不存在 | `ls tmp/pi-github-repos/` 只有 `runtime-m46R4x` | — | 报告（`darwin-img-plan.md:5`、`correction-lba-units.md:218` 等）引用了该已不存在的路径，属既有悬空引用，本任务不新增也不修复 |

## 2. 回收汇总

| 指标 | 值 |
|---|---|
| `work/` 删除前 | 39,366,005,221 B（`du -sh` = 38G） |
| `work/` 删除后 | 33,280,098,509 B（`du -sh` = 32G） |
| `work/` 实际回收 | **6,085,906,712 B ≈ 5.67 GiB** |
| `tmp/` 额外回收（不在 `work/` 内） | 149,726,562 B ≈ 0.14 GiB |
| **合计回收** | **6,235,633,274 B ≈ 5.81 GiB** |
| 删除后 `work/` 内部构成 | `work/images` 7.8 G（仅 `darwin.img`）、`work/hackios` 14 G、`work/ios-download` 7.0 G、`work/edk2` 1.5 G、`work/8ud-baseline` 1.4 G、`work/runs` 181 M |
| 文件系统余量 | `/home` 897G 中已用 385G、可用 511G（43%） |

## 3. `rom/` 未动确认

- `ls rom/evolution-17` 仍正常可读，顶层条目数 **31 → 31**（删除前后一致）。
- `stat rom/evolution-17`：mtime `1795453048`、size `462` —— 删除前后**完全相同**。
- `du -sh rom` = 433G（与任务描述一致）。
- 说明：`git -C rom/evolution-17 status --porcelain` 该路径**没有独立 `.git`**，`git -C` 会向上回退到 `<WORKSPACE>` 这个父仓库，因此该命令输出的是父仓库改动（`M tools/build/build-payload.py`、`?? .pi/`、`?? _android_pre_baseline.txt`），**与本任务无关**，不能作为 `rom/` 状态依据；故改用上面的条目数 + `stat` 作为只读证明。

## 4. 报告与素材计数校验

| 计数项 | 删除前 | 删除后 | 说明 |
|---|---|---|---|
| `work/8ud-baseline/*.md`（顶层） | 29 | 29 | 删除过程未触及任何 `.md`；本任务新增 `CLEANUP-LOG.md` + `README.md` → 31 |
| `work/8ud-baseline/**/*.md`（递归） | 31 | 31 | 同上，新增后 33 |
| `work/8ud-baseline/raw/` 文件数 | 72 | 72 | 未变 |
| `work/8ud-baseline/gpt-authoritative/raw/` | 1 | 1 | 未变 |
| `work/8ud-baseline/g2-backup/raw/` | 0 | 0 | 未变 |

> 「27 份报告」口径澄清：顶层 `.md` 实为 29 份；若扣除索引类 `ARCHIVE-MANIFEST.md` 与交接类 `pending-report.md` 恰为 27，推测任务书的 27 即此口径。本表按实测数列出，不做裁剪。

## 5. B 组：只报告，未删除（待用户确认）

| 路径 | 大小 | 重建耗时 | 重建依赖 | 备注 |
|---|---|---|---|---|
| `work/hackios/ios165/` | 13 GiB | 约 53 s（+ 上游 `fetch-from-ipsw.py`/`select-system.py` 步骤） | **IPSW**（`work/ios-download/ipsw/*.ipsw`，5.8 GiB） | 从 IPSW 解出的中间物；`rootfs.dmg`(4.4 GiB)、`cryptex-os.dmg`(2.6 GiB)、`cryptex-app.dmg`(10 MiB)、`20F66__iPhone10,3_6/` 解包树；**删它就会让 `rootfs.apfs`（本次已删）也失去次要重建路径**，故建议保留 |
| `work/ios-download/ipsw/iPhone10,3,iPhone10,6_16.5_20F66_Restore.ipsw` | 5.8 GiB（6,165,698,198 B） | 重新下载（数十分钟，视带宽） | 网络 + Apple 服务器 | sha256 `c1091c40…52f2` 已记录；是 `ios165` 与 `darwin.img` 的总源头 |
| `work/images/darwin.img` | 7.79 GiB（8,365,539,328 B） | **约 85 s** | **需 IPSW + `work/hackios/ios165/`**（`pack-darwin.py` 校验 `input-provenance.json` 与三份 dmg 的 sha256） | 当前唯一已验收产物（sha256 `9efb156f…5560`），已刷入设备 darwin 分区。**不建议删**，除非确认不再需要重刷 |
| `work/hackios/xnu-deps/build/` | 571 MiB | mesa 源码构建（分钟级，24 核） | mesa 源码（本次已删的 tarball，需重下）+ macOS SDK | XNU 构建依赖的头文件/库产物；删则内核重建（`work/hackios/xnu-src/*/BUILD/` 保留仍需这些 dep） |
| `work/runs/g6-b-wifi/` | 56 MiB | payload 重打包（秒级，`tools/build/build-payload.py --wifi`） | `work/runs` 内 kernel/loader/rootfs 产物 | 带 `--wifi` 的功能完整候选，可能还要用于 Wi-Fi 阶段引导测试 |
| `work/runs/h1-real-dtb/` | 6.8 MiB | 重打包（秒级，产物来自 `work/edk2/workspace/`） | edk2 构建产物 | 真实 equuleus DTB 版候选；I 任务实测"换真实 DTB 未改变引导行为"，结论已落盘，但产物可能仍要复测 |

### 绝对未动（任务硬约束）
`rom/evolution-17/`、全部 `.md`、`raw/`、`gpt-authoritative/`、`g2-backup/`、`g4a-backup/`、`boot-backup.img`、`darwin.img`、`equuleus-real.dtb`、`equuleus.dtb.bak-dipper-copy`、`work/hackios/xnu-src/*/BUILD/`、`work/edk2/workspace/Build/`、`work/ios-download/toolchain/`、`sdks/`、`ipsw/`、`work/hackios/ios165/`。