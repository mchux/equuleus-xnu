# iOS 侧下载清单 · 来源 · 校验 · 空间核算（只读调研，未执行任何下载）

- 目标机型：equuleus（小米 8 屏幕指纹版，SDM845 / A630 / WCN3990）
- 参考基线：dipper（小米 8）iOS 16.5 / 20F66
- 本文件性质：**计划**。所有命令均为草案，标注「待用户确认后执行」，本次调研未下载、未克隆、未安装任何东西。
- 引用别名（下同）：
  - `LAB` = `/tmp/mi8-dualboot-lab` （浅克隆，HEAD `9dfb6f9`）
  - `DIPPER` = `<WORKSPACE>/tmp/pi-github-repos/runtime-tUh3Gc/a1a619b3dbb62810cc2184c4a5ce6f06e7b63929beb594752e5d5e44c9069009` （dipper-xnu，**本地浅克隆 HEAD = `5fcd752`**；文档中锁定的 `f7cd0f0` 在本地不存在，见「不确定项 U1」）

---

## 0. 结论先行

1. `fetch_ios_reference.py` **不下载任何 iOS 文件**，它只 `git clone --no-checkout` 一个固定提交的公开仓库（dipper-xnu）再 checkout 该 commit。iOS 材料完全不在它的职责内（`LAB/tools/fetch_ios_reference.py:2,9`）。
2. iOS 侧真正需要下载的是 **1 个 Apple IPSW + 若干公开 SDK/工具链/源码包 + 1 个 60 字节 Wi-Fi 特性文件**；`darwin.img` **不是公开产物，必须自建**（依据见 §2）。
3. GPU 4 个固件 + 蓝牙 2 个固件 + TAS2557 音频固件**只能从目标手机 dump**，且 dipper 文档里的 SHA256 是 dipper MIUI `V12.5.2.0.QEACNXM` 的基线，**不能对 equuleus 直接套用**。
4. 空间：下载量 ≈ 6.2 GiB（IPSW 为主，其余 2 项精确、3 项量级未知），后续完整构建文档要求 ≈ 80 GiB。主机可用 **543 GiB**（`df -h /`），够用。

---

## 1. `fetch_ios_reference.py` 全量解读

`LAB/tools/fetch_ios_reference.py`（全文 11 行）：

| 行号 | 原文 | 说明 |
|---|---|---|
| 2 | `"""Fetch pinned public porting reference only; never downloads OS inputs or touches a phone."""` | 自述：只取固定公开参考，**从不下载 OS 输入**，不碰手机 |
| 5 | `p.add_argument('--out',type=Path,default=Path('local/ios-reference'))` | 唯一参数 `--out`，默认 `local/ios-reference` |
| 6 | `if not out.is_relative_to((repo/'local').resolve()):raise SystemExit('Output must be under local/')` | 输出必须在 `local/` 下 |
| 7 | `if out.exists():raise SystemExit('Destination exists; preserve it and review before reuse')` | 已存在即拒绝（不覆盖、不续用） |
| 8 | `lock=json.loads((repo/'UPSTREAM_SOURCES.json').read_text())['dipper_xnu_reference']` | 读锁定清单 |
| 9 | `subprocess.run(['git','clone','--no-checkout',lock['url'],str(out)],check=True);subprocess.run(['git','-C',str(out),'checkout','--detach',lock['commit']],check=True)` | 克隆→detach 到锁定 commit |
| 10 | `actual=...rev-parse HEAD...;assert actual==lock['commit']` | 校验 HEAD == 锁定 commit |
| 11 | `print('Pinned public reference ready. ... No system payload or phone operation was performed.')` | 明确「未下载系统载荷」 |

锁定来源 `LAB/UPSTREAM_SOURCES.json:18-21`：

```json
"dipper_xnu_reference": {
  "url": "https://github.com/youzjuzi/dipper-xnu.git",
  "commit": "f7cd0f0a61b97c12d9518f0b3fa53bc062c1f6f9"
}
```

**它做什么**：接收 `--out`；从公开 GitHub 仓库 `youzjuzi/dipper-xnu` 克隆源码（不含 `local/`、`work/` 载荷），detach 到 `f7cd0f0…`，断言 HEAD 一致后打印就绪。

**它不做什么**：不解包、不提取 IPSW、不生成 `darwin.img`、不下载任何 Apple 材料或设备固件。

**「必须用自己 dump 的 iOS 文件」约束？**
- **IPSW 不需要**。公开可下，Apple CDN 有固定 URL + 固定 SHA256（`DIPPER/docs/build/INPUTS.md:28`、`28` 行的 URL；摘要见 `:42`）。
- **设备固件必须自备**。`LAB/docs/IOS-REPRODUCTION.md:5` 原文：「全流程需要使用者合法自备的系统/SDK、原机固件和字库，本仓库不托管这些文件。」`DIPPER/docs/build/INPUTS.md:5` 原文：「These inputs are not distributed with the repository.」
- 因此「自 dump」只针对 GPU / Wi-Fi / 蓝牙 / 音频固件，**不针对 iOS 系统本体**。

---

## 2. 文件清单表

### 2.1 公开下载项（必下）

| 文件名 | 用途 | 大小 | SHA256 | 来源 | 必下 |
|---|---|---|---|---|---|
| `iPhone10,3,iPhone10,6_16.5_20F66_Restore.ipsw` | iOS 16.5/20F66 系统材料（唯一系统输入） | ≈ **5.7 GiB / 5.74 GB**（第三方镜像站标注，未在本机核；精确字节 UNKNOWN，见 U2） | `c1091c401f67e3aa7cdfeb2cc19e6c79be3c957aae4e097a019e9ccea07d52f2` | Apple CDN：`https://updates.cdn-apple.com/2023SpringFCS/fullrestores/032-85130/6AB0D10A-8AF9-4F6C-8CF5-A1B315CABE88/iPhone10,3,iPhone10,6_16.5_20F66_Restore.ipsw` | 是 |
| `iOSToolchain-x86_64.tar.xz` | Theos Linux 交叉链接器 + 签名工具（Clang 11.1.0） | **86,163,280 B**（文档明载） | `a72a7a577e2fbe2838b6b5e9c72034fa7d114af96f0e1d4b016f18730ce4056e` | `https://github.com/L1ghtmann/llvm-project/releases/download/test-210562a/iOSToolchain-x86_64.tar.xz` | 是 |
| `iPhoneOS16.5.sdk.tar.xz` | iOS SDK（8,867 个文件，解包后由 `check-sdk.py` 校验） | UNKNOWN（见 U3） | **无归档摘要**；改用解包树校验 | `https://github.com/theos/sdks/releases/download/master-146e41f/iPhoneOS16.5.sdk.tar.xz` | 是 |
| `MacOSX13.3.sdk.tar.xz` | XNU DriverKit 生成头（只取 `Kernel.framework`） | UNKNOWN（U3） | `518e35eae6039b3f64e8025f4525c1c43786cc5cf39459d609852faf091e34be` | `https://github.com/joseluisq/macosx-sdks/releases/download/13.3/MacOSX13.3.sdk.tar.xz` | 是 |
| `linux-7.0.14.tar.xz` | ath10k 源码 | UNKNOWN（U3） | `de9999b784d2293f00d39c62d8f92a08ab8a54bc4e80ffd250a0c09cb07a0f98` | `https://cdn.kernel.org/pub/linux/kernel/v7.x/linux-7.0.14.tar.xz` | 是（Wi-Fi 阶段可延后） |
| `freebsd-15.1-src.txz` | LinuxKPI 源码；下载后按左列重命名 | UNKNOWN（U3） | `cf5762da53fd52e1eaf0f9ceee9bf58cbe314c821031d0d9ffa76823185a89e1` | `https://download.freebsd.org/releases/amd64/15.1-RELEASE/src.txz` | 是 |
| `mesa-25.0.7.tar.xz` | 图形用户态源码 | UNKNOWN（U3） | `592272df3cf01e85e7db300c449df5061092574d099da275d19e97ef0510f8a6` | `https://archive.mesa3d.org/mesa-25.0.7.tar.xz` | 是 |
| `firmware-5.bin` | WCN3990/hw1.0 ath10k 特性标志（**不是** DSP 固件） | **60 B**（文档明载，实测日期 2026-10-30） | `fef6539e0127579536bc977be57a90d018b83f2931fedc3a8870fbe38d6c4127` | `https://gitlab.com/kernel-firmware/linux-firmware/-/raw/main/ath10k/WCN3990/hw1.0/firmware-5.bin` | 是（Wi-Fi 阶段） |

来源行号：`DIPPER/docs/build/INPUTS.md:20-28`（URL 表）、`:32-43`（校验 heredoc）、`:46`（工具链 86,163,280 B 与 Content-MD5）、`:78-82`（firmware-5.bin 60 B + 摘要）。等价清单也见 `LAB/docs/MATERIALS.json:5-60`（逐项 URL/sha256）与 `LAB/docs/FROM-ZERO.md:76-89`（中文表格）。

### 2.2 IPSW 具体是哪个设备型号 —— 确认

- 文件名同时覆盖 **`iPhone10,3`（d22，iPhone X Global/CDMA）与 `iPhone10,6`（d221，iPhone X GSM）**，Apple 对两者发布同一 `Restore.ipsw`。
- 代码级硬校验（`DIPPER/tools/prepare/prepare-ios.py:39-42`）：
  `manifest.get('ProductVersion')=='16.5' and ProductBuildVersion=='20F66'` 且
  `set(manifest['SupportedProductTypes'])=={'iPhone10,3','iPhone10,6'}`，否则 `raise SystemExit('Unexpected BuildManifest identity')`。
- 结论：**必须是 iPhone10,3/iPhone10,6 的 16.5 (20F66) 合并 IPSW**，不能换成 iPhone11,x 等同版本包（`prepare-ios.py:44` 还逐个校验内部 dmg 字节数）。

### 2.3 必须从真机 dump 的固件（非下载项）

| 文件名 | 用途 | 大小 | SHA256（dipper 基线，equuleus 需重算） | 来源 | 必下（可下载？） |
|---|---|---|---|---|---|
| `a630_gmu.bin` | A630 GMU 固件 | UNKNOWN | `b07f90299ff2ae33948fcfd6ed67f53fbd287b5bf85ff2d43db11d4d32c1621f` | `/vendor/firmware/` 真机 | 否（不可公开下载） |
| `a630_sqe.fw` | A630 SQE 固件 | UNKNOWN | `34edacb6fdedfbfc07ed5cd1d29b0b57a3543ef5be6ab34a43bd64686826fa1e` | 同上 | 否 |
| `a630_zap.mdt` | A630 zap shader 头 | UNKNOWN | `f369d5614503a516a6443887f04dd8497cc7127b1ff3429c492666b26a9ab34b` | 同上 | 否 |
| `a630_zap.b02` | A630 zap shader 分片 | UNKNOWN | `519b5538809f54ee566246b0520746a8ea82ca9384ea6bddb0b0e0d3c2de520c` | 同上 | 否 |
| `crbtfw21.tlv` | WCN3990 BT ROM 0x21 固件 | **222,988 B** | `2ce84e4dc3267f8401e2f4dbf6137c3902a734ee0011541a3b4d7385bbc07dce` | `/bt_firmware/image/`（bluetooth 分区） | 否 |
| `crnv21.bin` | WCN3990 BT NVRAM | **4,591 B** | `cf5eef9879a381d1edd0be8aedbe41c765b82ce1edb18eed96ff314c66406a2d` | 同上 | 否 |
| TAS2557 音频固件 | 扬声器功放（方法见上游 STARTUP 扬声器章节） | UNKNOWN | 文档未给固定摘要（只要求「记录本机原文件摘要」） | 真机 | 否 |

行号：GPU 4 项 `DIPPER/docs/install/DEVICE_PREPARATION.md:115-120`、抽取脚本 `:155-177`；BT 2 项 `:217-220`；TAS2557 `LAB/docs/FROM-ZERO.md:139`（原文：「TAS2557路径和提取方法以该提交STARTUP扬声器章节为准，记录本机原文件摘要」）。

**equuleus 侧已核实的存在性证据（本次只读引用既有采集，未碰设备）**：`work/8ud-baseline/raw/20261201T135617_firmware_names.txt:3-9` 显示 equuleus 的 `/vendor/firmware/` 里确有 `a630_gmu.bin`、`a630_sqe.fw`、`a630_zap.mdt`、`a630_zap.b02`（另含 `.b00/.b01/.elf`）；同文件 `:1` 显示 `/vendor/firmware_mnt/image` 为 `Permission denied`（root 不可读），`:10` 甚至出现 `dipper_ois.coeff`，说明该 vendor 与 dipper 有共用文件，但**不能由此推定 4 个 a630 摘要与 dipper 相同**。

**校验强度差异（重要）**：
- `firmware-5.bin` 有**硬编码摘要闸**：`DIPPER/tools/build/build-payload.py:106-111`（`expected='fef6539e…'`，不匹配即 `SystemExit`）。
- GPU 4 项**没有固定摘要闸**：`tools/build/build-userland.sh:34-37` 只检查文件存在；`tools/build/build-payload.py:95-101` 只比对「打包进 root.apfs 的副本」与「fw-gpu/ 里的本地文件」一致（`expected=sha256(source)`），即**只校验自一致性**。
- BT 2 项：`build-payload.py:117-120` 只检查存在。
- 推论：equuleus 用自己的 a630 固件**不会**被脚本拒绝，但 dipper 文档里的 4 个 SHA256 **不能当作 equuleus 的验收标准**，必须重新记录本机摘要（`FROM-ZERO.md:139`「记录本机原文件摘要」）。

### 2.4 `darwin.img` 来源判定 → **self_build（必须自建，不可下载）**

判定依据（逐条原文）：

1. `DIPPER/docs/build/USERLAND.md:37-47`：「## 3. Build Raw `darwin.img`」→ `python3 tools/build/pack-darwin.py`；「Outputs `work/images/darwin.img`（`8,365,539,328` bytes）」+ 固定摘要 `9efb156f417e32b6f92d709af33c0e8e584693c3fbd29eaf139b57eee3735560`。
2. `DIPPER/docs/install/INSTALL.md:85-101`：布局表 + 「After extracting the IPSW per Userspace Guide, run … `pack-darwin.py`」+ 「Verified SHA-256 (matching 2026-10-30 build): `9efb156f…`」。
3. 组成可验证：`INSTALL.md:87-92` 三段 = 5,628,755,968 + 2,726,297,600 + 10,485,760 = **8,365,539,328 B**；代码侧 `DIPPER/tools/build/pack-darwin.py:41-53`（`7z x -tDmg -so rootfs.dmg 3.apfs` + 追加两个 cryptex dmg）、`:12`（`EXPECTED='9efb156f…'`）、`:70-74`（合成后双重摘要校验并打印 `8365539328 bytes`）。
4. 上游明确**不分发**：`LAB/docs/PUBLICATION.md:11` 原文「不上传：- IPSW、XNU/内核二进制、iOS root/APFS/cryptex、Apple 私有组件及包含它们的完整 boot 镜像。」；`:21`「Release 是 UI 应用/FFS 与交接组件，不是完整手机系统包。」；`LAB/docs/INSTALL.md:13` 原文亦为「**不要把 `.efi` 或 `.ffs` 直接刷到手机 boot 分区。** 本仓库不提供可直接刷入的完整 iOS 整包。」
5. `LAB/docs/FROM-ZERO.md:162` 原文：「darwin.img为原始APFS组合，不是压缩DMG、RAM system.apfs或整盘GPT展开物。此固定版本应为8365539328字节，SHA256 `9efb156f…`；不同输入版本不得沿用该摘要或偏移。」

补充：`darwin.img` 是**确定性组合**（同输入 → 同摘要），`DIPPER/docs/validation/REPRODUCTION.md:46` 原文「Except for the deterministic Apple composite `darwin.img`, host-built artifacts embed timestamps/paths/APFS metadata and are not proven byte-identical across machines」。所以在正确 IPSW + 正确 3.apfs + 两个 cryptex 的前提下，自建应能得到 `9efb156f…`；若不同，说明输入/工具版本不对。

**含义**：equuleus 迁移路径里，iOS 侧最重的一步不是「下载 darwin.img」，而是「下 IPSW → 解包 → （可选）自建 darwin.img」，需 7z ≥23 + APFS 支持（`LAB/docs/FROM-ZERO.md:51`「必须支持APFS，版本>=23」）。

---

## 3. 合规与可行性

- **IPSW**：Apple 官方 CDN 直链，匿名可访问（`INPUTS.md:28`）。Apple 对该版本已 **unsigned（不签名）**，只用于本地解包，不涉及任何 Apple 账号或授权绕过。第三方镜像站核对同一 SHA256 `c1091c40…`（交叉印证见 U2 来源说明）。
- **SDK/工具链/源码**：全部 GitHub Releases / kernel.org / FreeBSD 官方 / mesa3d archive / linux-firmware GitLab，公开匿名可下（`INPUTS.md:20-30`）。
- **需要设备 dump 的部分**：仅 GPU 4 件、BT 2 件、TAS2557（以及 Wi-Fi 的基带 `modem` 分区板级数据由内核运行时直接读，**无需手动 pull**，`DEVICE_PREPARATION.md:205-209`）。这需要 **equuleus 真机 + 已解锁/已 root 的 Android 或 TWRP**；`MODE=root` 需 `su` 已安装（`:124`、`:226` 记载 dipper 上 `MODE=root` 抽取 4 件已在硬件验证，`MODE=android`/TWRP 路径「Not tested separately」见 `:233`）。
- **无「必须用自己 dump 的 iOS」要求**：`LAB/docs/IOS-REPRODUCTION.md:5,17` 只要求「合法自备」并按清单核对摘要，`INPUTS.md:30` 明确「Reused archives are valid only when filename, version, and SHA-256 match exactly」。
- **本任务期间禁止 adb/fastboot**：设备 G2 正在做不可逆操作，本文件**不含**任何 adb/fastboot 抽取命令作为可立即执行项，仅在第 2.3 节引用文档原文说明来源路径。

---

## 4. 落盘路径与空间核算

### 4.1 建议结构（`<WORKSPACE>/work/ios-download/`）

```text
work/ios-download/
├── archives/                 # 原始下载物，只读保留（不重命名，ipsw 保持原名）
│   ├── iPhone10,3,iPhone10,6_16.5_20F66_Restore.ipsw
│   ├── iOSToolchain-x86_64.tar.xz
│   ├── iPhoneOS16.5.sdk.tar.xz
│   ├── MacOSX13.3.sdk.tar.xz
│   ├── linux-7.0.14.tar.xz
│   ├── freebsd-15.1-src.txz
│   ├── mesa-25.0.7.tar.xz
│   └── firmware-5.bin
├── SHA256SUMS                # 见 §5 生成的校验清单
├── logs/                     # curl 日志、sha256sum -c 输出（保存退出码）
└── PROVENANCE.md             # URL / 下载日期 / 字节数 / 摘要 / 退出码
```

理由：与 dipper 文档约定一致（`INPUTS.md:5-13` 的 `$DIPPER_INPUTS` 独立目录、`DEVICE_PREPARATION.md:40` 的「不含 `work/`、不提交 Git」）；且不污染 `work/8ud-baseline/`、不改动任何既有文件。

### 4.2 空间核算（`df -h /`：897G 总 / 543G 可用 / 40% 已用）

**阶段 A —— 仅下载（本任务范围）**

```text
IPSW                      ≈ 5.7 GiB   （第三方镜像站标注 5.7 GiB / 5.74 GB，精确值 UNKNOWN，取 6.2 GiB 保守上限）
iOSToolchain              = 86,163,280 B = 0.080 GiB
iPhoneOS16.5.sdk.tar.xz   ≈ 0.4  GiB   （UNKNOWN，按 Theos SDK 归档常见量级取值，待实测替换）
MacOSX13.3.sdk.tar.xz     ≈ 0.1  GiB   （UNKNOWN）
linux-7.0.14 / freebsd / mesa  ≈ 0.4 GiB（UNKNOWN）
firmware-5.bin            = 60 B
------------------------------------------------------------
合计估算                  ≈ 6.2 – 6.8 GiB
543 GiB 可用 − 7 GiB 上限 = 536 GiB 剩余  → 充裕（约 1.3% 占用）
```

**阶段 B —— 若继续解包/自建（未来，非本任务）**

```text
三个 dmg 解出       = 4,728,546,953 + 2,726,297,600 + 10,485,760 = 7,465,330,313 B ≈ 6.95 GiB
3.apfs (rootfs)     = 5,628,755,968 B ≈ 5.24 GiB
darwin.img          = 8,365,539,328 B ≈ 7.79 GiB
work 树（xnu 源码/依赖/mesa/apfs-tool/工具链解包）≈ 数十 GiB
------------------------------------------------------------
文档口径下界（DIPPER/docs/build/BUILD.md:29）：「Reserve at least ~80 GiB」
LAB 口径（FROM-ZERO.md:15）：「至少预留80GiB（建议更多，非实测最低）」
543 GiB 可用 vs 80 GiB 要求 → 余量 ≈ 463 GiB，OK
```

**不要动**：`ccache` 21 G（本次核算不需要它，构建阶段才用）；`work/8ud-baseline/` 既有文件一律不改。

---

## 5. 命令草案（**待用户确认后执行；本任务未执行任何一条**）

> 所有命令均为「草案」。执行前请先确认：(a) 允许联网；(b) 目标目录 `work/ios-download/` 可创建；(c) 是否只要 IPSW + 工具链（`STAGE=A`）还是全量（`STAGE=ALL`）。
> 与上游约定一致：`curl --fail --location --retry 3`、先下 `.partial`、摘要通过后再改名（`INPUTS.md:30`、`FROM-ZERO.md:91`）。

### 5.1 准备 + 校验清单

```bash
# 待用户确认后执行
set -euo pipefail
DL=<WORKSPACE>/work/ios-download
mkdir -p "$DL/archives" "$DL/logs"

cat > "$DL/SHA256SUMS" <<'SUMS'
c1091c401f67e3aa7cdfeb2cc19e6c79be3c957aae4e097a019e9ccea07d52f2  iPhone10,3,iPhone10,6_16.5_20F66_Restore.ipsw
a72a7a577e2fbe2838b6b5e9c72034fa7d114af96f0e1d4b016f18730ce4056e  iOSToolchain-x86_64.tar.xz
518e35eae6039b3f64e8025f4525c1c43786cc5cf39459d609852faf091e34be  MacOSX13.3.sdk.tar.xz
de9999b784d2293f00d39c62d8f92a08ab8a54bc4e80ffd250a0c09cb07a0f98  linux-7.0.14.tar.xz
cf5762da53fd52e1eaf0f9ceee9bf58cbe314c821031d0d9ffa76823185a89e1  freebsd-15.1-src.txz
592272df3cf01e85e7db300c449df5061092574d099da275d19e97ef0510f8a6  mesa-25.0.7.tar.xz
fef6539e0127579536bc977be57a90d018b83f2931fedc3a8870fbe38d6c4127  firmware-5.bin
SUMS
# 注：iPhoneOS16.5.sdk.tar.xz 上游不发布归档摘要，只能解包后 check-sdk.py 校验（INPUTS.md:19,32）
```

### 5.2 下载（逐个，可中断续传）

```bash
# 待用户确认后执行
set -euo pipefail
DL=<WORKSPACE>/work/ios-download
A="$DL/archives"

fetch() { # fetch <url> <filename>
  curl --fail --location --retry 3 --continue-at - \
       "$1" -o "$A/$2.partial" 2>&1 | tee -a "$DL/logs/curl.log"
  echo "curl-exit=$? url=$1 file=$2" >> "$DL/logs/exit-codes.txt"
}

# 1) Apple IPSW（最大件，≈5.7 GiB）
fetch 'https://updates.cdn-apple.com/2023SpringFCS/fullrestores/032-85130/6AB0D10A-8AF9-4F6C-8CF5-A1B315CABE88/iPhone10,3,iPhone10,6_16.5_20F66_Restore.ipsw' \
      'iPhone10,3,iPhone10,6_16.5_20F66_Restore.ipsw'

# 2) Theos 交叉工具链
fetch 'https://github.com/L1ghtmann/llvm-project/releases/download/test-210562a/iOSToolchain-x86_64.tar.xz' \
      'iOSToolchain-x86_64.tar.xz'

# 3) iOS 16.5 SDK（无归档摘要，见 5.4）
fetch 'https://github.com/theos/sdks/releases/download/master-146e41f/iPhoneOS16.5.sdk.tar.xz' \
      'iPhoneOS16.5.sdk.tar.xz'

# 4) macOS 13.3 SDK（只取 Kernel.framework）
fetch 'https://github.com/joseluisq/macosx-sdks/releases/download/13.3/MacOSX13.3.sdk.tar.xz' \
      'MacOSX13.3.sdk.tar.xz'

# 5) ath10k / LinuxKPI / Mesa 源码
fetch 'https://cdn.kernel.org/pub/linux/kernel/v7.x/linux-7.0.14.tar.xz' 'linux-7.0.14.tar.xz'
fetch 'https://download.freebsd.org/releases/amd64/15.1-RELEASE/src.txz'  'freebsd-15.1-src.txz'
fetch 'https://archive.mesa3d.org/mesa-25.0.7.tar.xz'                     'mesa-25.0.7.tar.xz'

# 6) WCN3990 特性文件（60 B，注意 GitLab raw 需 -L）
fetch 'https://gitlab.com/kernel-firmware/linux-firmware/-/raw/main/ath10k/WCN3990/hw1.0/firmware-5.bin' \
      'firmware-5.bin'
```

### 5.3 校验（摘要通过才改名；失败即停）

```bash
# 待用户确认后执行
set -euo pipefail
DL=<WORKSPACE>/work/ios-download
A="$DL/archives"
cd "$A"

# 先按名字把 .partial 校验（sha256sum -c 需要真实文件名）
for f in *_Restore.ipsw iOSToolchain-x86_64.tar.xz MacOSX13.3.sdk.tar.xz \
         linux-7.0.14.tar.xz freebsd-15.1-src.txz mesa-25.0.7.tar.xz firmware-5.bin; do
  [ -f "$f.partial" ] && mv -- "$f.partial" "$f.verify"  # 仅临时改名以便校验
done
sha256sum -c "$DL/SHA256SUMS" | tee "$DL/logs/sha256sum-check.log"
echo "sha256sum-exit=$?" >> "$DL/logs/exit-codes.txt"
```

> 更干净的做法：直接按 §5.2 下载到正式文件名（不要 `.partial` 后缀），下载完立刻 `sha256sum -c`；若失败则删除并重下。`.partial` 机制只用于「防止半截文件被误用」，校验通过后再 `mv`（`DIPPER/docs/build/INPUTS.md:30` 与 `LAB/docs/FROM-ZERO.md:91` 都要求「摘要匹配后改名」）。执行时二选一，不要两边混用。

### 5.4 SDK 无摘要时的等效校验

```bash
# 待用户确认后执行（需先跑过 INIT；iOS 目录树校验依赖上游 check-sdk.py）
cd "$DIPPER_PROJECT_ROOT"   # = <LAB>/local/ios-reference（fetch_ios_reference.py 产物）
THEOS="$DIPPER_PROJECT_ROOT/local/theos"
mkdir -p "$THEOS/sdks" "$THEOS/toolchain"
tar -xJf "$DL/archives/iPhoneOS16.5.sdk.tar.xz" -C "$THEOS/sdks"
python3 tools/prepare/check-sdk.py "$THEOS/sdks/iPhoneOS16.5.sdk"   # 8,867 文件/符号链接/可执行位
"$THEOS/toolchain/linux/iphone/bin/clang" --version
```

### 5.5 不要做的（本阶段明确排除）

```bash
# 不要执行 —— 会让 90+ 分钟的重活和 >20 GiB 空间在未确认前跑掉
# python3 tools/prepare/prepare.py --prepare          # 会克隆 XNU/子模块并打补丁
# bash tools/build/build-userland.sh                  # 生成 root.apfs / flashboot.apfs
# python3 tools/build/pack-darwin.py                  # 生成 darwin.img
# 任何 adb / fastboot 命令（设备 G2 正在不可逆操作中）
```

---

## 6. 不确定项清单

| 编号 | 不确定项 | 现状 | 影响 / 处理建议 |
|---|---|---|---|
| U1 | **本地 dipper-xnu 是 `5fcd752`，不是锁定 `f7cd0f0`** | `git rev-parse HEAD` = `5fcd752…`；`.git/shallow` 只有该 commit，`git cat-file -t f7cd0f0…` 报「could not get object info」 | 本文所有 `DIPPER/docs/*` 行号为 `5fcd752` 版本；`MATERIALS.json:63-71` 记录了 `f7cd0f0` 版本的 docs 摘要（`docs-build-INPUTS.md` = `6c91e0ec…`，而本地 `SHA256SUMS:31` 为 `ef16c2a8…`），证明两版文档确有差异。**执行前应重新浅取 `f7cd0f0` 并复核行号/摘要** |
| U2 | IPSW 精确字节数 | 上游文档只给 SHA256 不给 bytes；第三方站标注 5.7 GiB（ipsw.me）/ 5.74 GB（ipsw.info、ipsw.pro、ipswfiles），并交叉印证同一 SHA256 `c1091c40…` | 空间核算按 ≤6.2 GiB 保守取；精确值可在下载前 `curl -sIL` 读 `Content-Length`（本任务未执行网络请求），或用 `stat -c %s` 下载后回填 |
| U3 | 4 个非 iOS 归档（SDK×2、linux、freebsd、mesa）大小 | 文档只给摘要不给体积 | 只影响阶段 A 估算（±1 GiB 级），不影响结论；下载后 `stat -c %s` 回填 |
| U4 | `iPhoneOS16.5.sdk.tar.xz` 无归档 SHA256 | `INPUTS.md:19,32` 明说「no archive digest asserted」，改用 `check-sdk.py` 树校验 | 无法在下载时点做传输完整性校验；只能解包后校验。**这也意味着中间人篡改只能靠毒化检测**，建议 `curl --proto '=https' --tlsv1.2` 并核对 GitHub release asset 的 Content-MD5 |
| U5 | equuleus 的 a630/BT 固件摘要 | 只有 dipper MIUI `V12.5.2.0.QEACNXM` 的 4+2 摘要（`DEVICE_PREPARATION.md:115-120,217-220`）；equuleus 上仅确认**文件名存在**（`work/8ud-baseline/raw/20261201T135617_firmware_names.txt:3-9`） | 构建脚本只做存在/自一致校验（`build-userland.sh:34-37`、`build-payload.py:95-101`），不会拒绝 equuleus 固件；但 dipper 摘要**不可作 equuleus 验收**。需在授权时机实机 dump 并记录本机 SHA256 |
| U6 | `/vendor/firmware_mnt/image` 在 equuleus 上不可读 | `raw/20261201T135617_firmware_names.txt:1` = `Permission denied` | 若 GPU/BT 固件只存在于 `firmware_mnt`（`/vendor/firmware_mnt/image`）而非 `/vendor/firmware/`，普通 adb 读不到，需 root 或 TWRP（`DEVICE_PREPARATION.md:124-125`）。当前证据显示 `/vendor/firmware/` 中已有 a630 四件，风险降为「摘要不确定」而非「拿不到」；BT 的 `crbtfw21.tlv`/`crnv21.bin` 是否存在于 equuleus **UNKNOWN**（现有 `firmware_names.txt` 只有 21 个文件名，未见 bt 文件） |
| U7 | Wi-Fi 基带固件 | 内核运行时直接读 `modem` 分区板级数据（`DEVICE_PREPARATION.md:205-209`），无手动 pull 步骤 | 无需下载；但 equuleus 的 modem 分区内容/版本未核 → 属后续实机项 |
| U8 | `youzjuzi/dipper-xnu` 公开可访问性、`f7cd0f0` 是否可达 | 本地 clone 的 `origin` = `https://github.com/youzjuzi/dipper-xnu.git`；本次**未联网**验证远端是否存在该 commit | 若上游被删/改，`fetch_ios_reference.py` 会在 clone 阶段失败；届时需保留本地 `5fcd752` 副本作为替代基线（并记录差异） |
| U9 | 7z 是否 ≥23 且支持 APFS | `LAB/docs/FROM-ZERO.md:51` 要求；本任务未检测本机版本 | 只影响阶段 B（解 dmg / 生成 3.apfs），不影响阶段 A 下载 |

---

## 7. 与 equuleus 迁移的直接关联（一句话风险）

iOS 侧材料**与机型无关**（IPSW/SDK/工具链全通用），真正需要 equuleus 专属处理的是 ①`darwin` 分区尺寸/边界/GUID（已有 `work/8ud-baseline/facts.md:114-121` 的 8 GiB+ 可行性核算）②本机 GPU/BT/TAS2557 固件摘要 ③`loader.c`/`redwood_ufs.c` 的 BLOCK/UFS 边界重建（`FROM-ZERO.md:183`、`IOS-REPRODUCTION.md:37-43`）。下载清单本身可先按 dipper 基线跑通并校验摘要。