# darwin.img：能否复用 dipper 产物 + 实建记录

- 任务：D 任务（纯主机，禁止 adb/fastboot）
- 结论日期：2026-12-01
- 参考仓库：`DIPPER/` = `<WORKSPACE>/tmp/pi-github-repos/runtime-tUh3Gc/a1a619b3dbb62810cc2184c4a5ce6f06e7b63929beb594752e5d5e44c9069009`（`origin https://github.com/youzjuzi/dipper-xnu.git`，HEAD `5fcd752`）
- 本机工程树：`work/hackios`（`hackios-xnu-kernel`，含 `ios165/fetch.sh`、`userland/build.sh`）

## 0. 结论摘要

| 问题 | 结论 |
| --- | --- |
| `darwin.img` 是否与设备无关 | **是（设备无关）** |
| 能否直接复用 dipper 的构建产物 | **可以，且已用字节证据证明**：本机自建得到 SHA256 `9efb156f…5560`，与 dipper 文档固定摘要**完全相同**，即 dipper 产物与本机产物**逐字节相同** |
| 是否需要重建 | 无需「替换设备固件后重建」；只需「用同一份 IPSW 重跑 pack 脚本」（86 秒），**不需要 Theos、不需要 userland 编译** |
| 本次是否已建出 | **是**：`work/images/darwin.img`，8,365,539,328 B，SHA256 完全匹配 |
| G5 影响 | iOS 侧重心不在 darwin.img；剩余工作量在 loader/GPT/启动参数与 boot 卷设备固件（fw-gpu / fw-wifi / fw-bt） |

`darwin.img` 与设备无关，可直接复用 dipper 产物（等价于：用同一 IPSW 在主机上重跑 `pack-darwin.py`，产出与 dipper 字节相同）。

## 1. 「能否复用」逐项依据

### 1.1 `prepare-ios.py`（`DIPPER/tools/prepare/prepare-ios.py`，82 行）

提取什么 / 产出什么：

- `:15` `IPSW_SHA256 = 'c1091c401f67e3aa7cdfeb2cc19e6c79be3c957aae4e097a019e9ccea07d52f2'`
- `:16-20` 三个 dmg 的范围（成员名 → 输出名 → 字节数）：

```python
PARTS = (
    ('096-04088-077.dmg', 'rootfs.dmg', 4728546953),
    ('096-04666-078.dmg', 'cryptex-os.dmg', 2726297600),
    ('096-03536-083.dmg', 'cryptex-app.dmg', 10485760),
)
```

- `:34-35` 整包摘要闸：`if digest(ipsw) != IPSW_SHA256: raise SystemExit('IPSW SHA256 mismatch; no inputs extracted. ...')`
- `:37-42` 读 `BuildManifest.plist`，强制 `ProductVersion == '16.5'`、`ProductBuildVersion == '20F66'`、`SupportedProductTypes == {iPhone10,3, iPhone10,6}`
- `:43-45` 逐成员字节数闸（`archive.getinfo(member).file_size != size` 即退出）
- `:46-51` 拒绝目标为符号链接；先写 `.extracting` 临时文件
- `:53-67` 流式复制同算 SHA256，复核「落盘大小 + 摘要」与 IPSW 成员一致
- `:70` 记录 `{member, file, size, sha256}`
- `:72-73` 写 `work/hackios/ios165/input-provenance.json`（**在 fetch.sh 之前**，故 fetch.sh 失败也不影响后续打包）
- `:75-76` 以 `KEEP=1` 执行 `ios165/fetch.sh`，产出 `rootfs/`、`cryptex/`、`cryptex-app/`、`20F66__iPhone10,3_6/`（供 userland 编译用，**不进入 darwin.img**）

### 1.2 `pack-darwin.py`（`DIPPER/tools/build/pack-darwin.py`，78 行）

接受哪些输入：只接受 **3 个 IPSW 派生件**，全部来自 `work/hackios/ios165/`：

- `:21-22` `ios = ROOT/'work/hackios/ios165'`，`out = ROOT/'work/images'`
- `:23-25` 读 `input-provenance.json`，并要求 `ipsw_sha256 == 'c1091c40…52f2'`
- `:26-31` 白名单 `rootfs.dmg / cryptex-os.dmg / cryptex-app.dmg` 且逐个复核 sha256
- `:32-33` 必需三项齐全
- `:52-53` 拼接顺序与尺寸：

```python
parts = [(raw, 5628755968), (ios / 'cryptex-os.dmg', 2726297600),
         (ios / 'cryptex-app.dmg', 10485760)]
```

`EXPECTED` 常量：`:12` `EXPECTED = '9efb156f417e32b6f92d709af33c0e8e584693c3fbd29eaf139b57eee3735560'`

`8365539328 bytes` 的校验在哪：

- 字节数不是独立常量，而是 `:52-53` 三段尺寸之和 = 5,628,755,968 + 2,726,297,600 + 10,485,760 = **8,365,539,328**
- 代码内的落地断言在 `:72-74`：`partial.rename(image)` 后 `print(... + ': 8365539328 bytes, SHA256 ' + EXPECTED)`；而 `:70-71` 是真正的闸：`if digest.hexdigest() != EXPECTED or sha256(partial) != EXPECTED: raise SystemExit('Combined SHA256 mismatch; retained .partial, do not flash it')`

是否拒绝输入不符：**是，硬拒绝，不存在「只换一部分输入」的通路**：

- `:24-25` IPSW 来源不符 → 退出
- `:30-31` 任一 dmg 摘要变化 → `SystemExit('Input SHA256 changed: ...')`
- `:32-33` 缺件 → 退出
- `:37-38` 输出/`.partial` 已存在 → `SystemExit('Output already exists; preserve it before retrying')`
- `:42-43` `rootfs.apfs` 为符号链接 → 退出
- `:54-56` 任一段字节数不符 → `SystemExit('Wrong APFS size: ...')`
- `:57-60` 段首 32 字节后必须为 `NXSB` → 否则退出
- `:61-71` 合成期流式 SHA256 与落盘全文件 SHA256 **双重**比对 `EXPECTED`，不等则保留 `.partial` 且明确「do not flash it」

含义：任何设备特定替换（例如换 GPU 固件）都**不可能**走这条路 —— 脚本要么产出与 `EXPECTED` 字节相同的镜像，要么失败。反过来说，既然本机用同一 IPSW 得到了 `EXPECTED`，就证明 **darwin.img 里没有任何可变的、按设备定制的内容**。

### 1.3 关键判断：darwin.img 与设备无关

组成部分（`pack-darwin.py:41-53`；`DIPPER/docs/install/INSTALL.md:85-92`）：

| 段 | 来源 | 起始块 | 块数 | 字节 |
| --- | --- | --- | --- | --- |
| Root APFS container | `096-04088-077.dmg` 内 `3.apfs`（`7z x -tDmg -so rootfs.dmg 3.apfs`） | 0 | 1374208 | 5628755968 |
| OS cryptex | `096-04666-078.dmg` 原样 | 1374208 | 665600 | 2726297600 |
| App cryptex | `096-03536-083.dmg` 原样 | 2039808 | 2560 | 10485760 |
| Runtime data region | 运行时由 APFS 管理（**不在镜像里**） | 2042368 | 余下 | — |

`INSTALL.md:92` 原文：`| Runtime data region | 2042368 | Remaining | Managed at runtime |`（即镜像只占前 2042368×4096 = 8,365,539,328 B，分区必须更大以留运行数据）

是否含设备特定驱动/固件 —— **不含本机 SoC 的设备固件**，且固件根本不进 darwin：

1. 实际扫描 `3.apfs` 全成员清单（`work/hackios/ios165/rootfs.slt`，7,634,426 行）：
   `a630` 0 命中、`crbtfw` 0、`crnv21` 0、`tas2557` 0、`firmware-5.bin` 0。
2. 唯一命中的固件目录是 Apple 自有：`rootfs.slt` 中 `usr/standalone/firmware` 28 命中，样例 `Path = usr/standalone/firmware/SmartIOFirmwareT7000.bin` —— 这是 **Apple T7000/iOS 设备**的固件，与 SDM845 无关，且属于 Apple 只读 root 卷内容（iPhone10,3/10,6 共用同一份）。
3. 本机 SoC 固件全部走 **boot 卷**（`root.apfs` / `flashboot.apfs`，最终进 payload.bin），有源码证据：
   - `work/hackios/userland/build.sh:574-576`：`if [ -d ../fw-gpu ]; then ... cp ../fw-gpu/* root/fw/`
   - `work/hackios/userland/build.sh:579-582`：`firmware-5.bin` 校验 `fef6539e…4127` 后 `install -m 0644 ../fw-wifi/firmware-5.bin root/fw/`
   - `work/hackios/userland/build.sh:718-721`：`cp ../fw-bt/crbtfw21.tlv ../fw-bt/crnv21.bin flashboot/fw/`（注释：`the WCN3990, pulled from the phone into ../fw-bt (never in the repository)`）
   - `DIPPER/tools/build/build-userland.sh:34-39`：GPU 4 件缺失检查发生在 `root.apfs` / `flashboot.apfs` 构建**之后**（`:31-32` 先 build 再 `sha256sum`），说明 GPU 固件只与启动卷相关
   - `DIPPER/docs/build/USERLAND.md:55`：「**GPU firmware**: Stage … into `work/hackios/fw-gpu/`, verify hashes, and **rebuild boot volumes**.」
   - 中文版 `docs/zh-CN/docs/build/USERLAND.md:57-58`：「GPU 固件：在 `work/hackios/fw-gpu/` 放置 … 记录 … 后**重建启动卷**」；「`firmware-5.bin`，经校验后**装入 root.apfs**」

结论句：**「darwin.img 与设备无关，可直接复用 dipper 产物」**。设备相关件（GPU/BT/Wi-Fi/TAS2557）全部在 boot 卷，不在 darwin.img。

### 1.4 若必须重建：USERLAND.md 步骤与前置（备查，本次未用到）

`DIPPER/docs/zh-CN/docs/build/USERLAND.md`：

- `:5` 前置：先按 BUILD.md 完成源码准备/内核依赖/编译，并设置 `DIPPER_PROJECT_ROOT`、`DIPPER_INPUTS`、`THEOS`（**仅 build-userland.sh 需要 THEOS；pack-darwin.py 不需要**）
- `:9` 「需要支持 APFS 的 7-Zip（23 或更新版本）」
- `:12-14` `python3 tools/prepare/prepare-ios.py --ipsw "$DIPPER_INPUTS/iPhone10,3,iPhone10,6_16.5_20F66_Restore.ipsw"`
- `:16` 脚本先验整包 SHA256 与 BuildManifest，再提 3 镜像；已有镜像逐个比对；随后跑 `ios165/fetch.sh`；来源记 `input-provenance.json`
- `:18` 不要符号链接指向别的工作树
- `:23-25` userland：`export BUILD_TIMEZONE=Asia/Tokyo`、`export BUILD_JOBS=8`、`bash tools/build/build-userland.sh`（需 Theos/SDK，**本任务未执行**）
- `:28` 固定 `umask 022`（launchd 拒绝组可写）；`BT=1` 把 `fw-bt` 固件放进启动卷
- `:42` `python3 tools/build/pack-darwin.py`
- `:45-49` 输出 `8,365,539,328` B + 固定摘要 `9efb156f…`
- `:51` 必须是 `7z x -tDmg -so … 3.apfs` 只取 APFS 分区，不能拼压缩 DMG 或带 GPT 的整盘展开物

## 2. 输入清单与校验值（本次实测）

| 项 | 字节 | SHA256 | 来源/位置 |
| --- | --- | --- | --- |
| IPSW `iPhone10,3,iPhone10,6_16.5_20F66_Restore.ipsw` | 6,165,698,198 | `c1091c401f67e3aa7cdfeb2cc19e6c79be3c957aae4e097a019e9ccea07d52f2` | `work/ios-download/ipsw/`（**实测相符** `prepare-ios.py:15`） |
| `rootfs.dmg` (096-04088-077) | 4,728,546,953 | `64354ba3475d3c34d6fc531f75585a7b24af0fdb7a3a8a2bdf95c7f351a3f290` | `work/hackios/ios165/` |
| `cryptex-os.dmg` (096-04666-078) | 2,726,297,600 | `2279bf443856fcb6a3f00b1fa06a32ba02a66fdf6ab6b12019462c7498aafdd3` | 同上 |
| `cryptex-app.dmg` (096-03536-083) | 10,485,760 | `6b9d1f09e9b181cd4524df4cebe33be33000cb14bfd06ab4deb50590507a04e5` | 同上 |
| `3.apfs`（从 rootfs.dmg 抽出） | 5,628,755,968 | （无独立闸，由合成摘要背书） | `work/images/rootfs.apfs` |
| **合成 darwin.img** | **8,365,539,328** | **`9efb156f417e32b6f92d709af33c0e8e584693c3fbd29eaf139b57eee3735560`** | `work/images/darwin.img` |
| 7-Zip | — | 版本 **26.06**（≥23 ✓） | `7z i` |
| `cc` | — | `/usr/bin/cc` 存在（`fetch.sh` 编译 `unzbm` 用） | `command -v` |

## 3. 执行记录（已执行）

前置自检：`df -h /` → 可用 535 G（≥40 GiB ✓）；`7z i | head -5` → `7-Zip 26.06`（≥23 ✓）；`cc`/`python3` 存在 ✓。

脚本就位（`ROOT = __file__.parents[2]` 要求工程根含 `work/hackios`）：

- 复制（保持路径形状、sha 与上游一致）：`work/darwin-build/tools/prepare/prepare-ios.py`（`0ac7f84e…abf1`）、`work/darwin-build/tools/build/pack-darwin.py`（`8a81d7cc…19ad`）
- 软链：`work/darwin-build/work -> <WORKSPACE>/work`，使 `ROOT/work/hackios`、`ROOT/work/images` 落到真实工程树

| # | 命令 | 退出码 | 关键输出 | 耗时 |
| --- | --- | --- | --- | --- |
| 1 | `python3 tools/prepare/prepare-ios.py --ipsw …/iPhone10,3,iPhone10,6_16.5_20F66_Restore.ipsw` | 0 | `Verified cryptex-os.dmg` / `Verified cryptex-app.dmg` / `fetch.sh: 43324 files, 2943 MB` / `fetch.sh: done: 2.9G rootfs, 24M cryptex, 11M App cryptex, 2.6G dyld shared cache` | **53.1 s** |
| 2 | `python3 tools/build/pack-darwin.py` | 0 | `…/work/images/darwin.img: 8365539328 bytes, SHA256 9efb156f417e32b6f92d709af33c0e8e584693c3fbd29eaf139b57eee3735560` | **33.3 s** |
| 3 | `sha256sum work/images/darwin.img` | 0 | 同摘要（独立复核） | ~10 s |
| 4 | 自定义解析（Python，读 3 段头 + 段尾） | 0 | 见 §4 | — |

合计主机耗时 **86.4 s**（远低于预估；`3.apfs` 在 UDIF 内非压缩，`7z -so` 基本是直拷）。

## 4. 产物与内部结构（实测）

- 路径：`<WORKSPACE>/work/images/darwin.img`
- 大小：`8,365,539,328` B（= 7.79 GiB）
- `sha256sum`：`9efb156f417e32b6f92d709af33c0e8e584693c3fbd29eaf139b57eee3735560` → `sha_matches_expected: true`
- `work/images/SHA256SUMS`：`9efb156f…5560  darwin.img`

内部结构（每段第 32 字节起应为 `NXSB`）：

```
           0 +5628755968  magic=b'NXSB' block_size=4096 block_count=1374208 span=5628755968 end=5628755968
  5628755968 +2726297600  magic=b'NXSB' block_size=4096 block_count=665600  span=2726297600 end=8355053568
  8355053568 +10485760    magic=b'NXSB' block_size=4096 block_count=2560    span=10485760   end=8365539328
file size 8365539328  sum of parts 8365539328
```

三段 `block_size*block_count` 恰等于各自段长，无截断/缝隙，段尾 4 字节为 0；与 `INSTALL.md:89-91` 的块表逐项一致（1374208 / 665600 / 2560；起点 0 / 1374208 / 2039808）。

## 5. 磁盘占用核算（实测）

| 目录/项 | 字节 |
| --- | --- |
| `work/images/`（darwin.img 8,365,539,328 + rootfs.apfs 5,628,755,968 + SHA256SUMS） | 13,994,295,373（13.03 GiB） |
| `work/hackios/ios165/`（3 dmg 7,465,330,313 + rootfs 2.9G + cryptex 24M + app 11M + dyld 2.6G + 清单） | 13,391,398,747（12.47 GiB） |
| 本次新增合计 | ≈ 27,385,694,120（≈ 25.5 GiB） |
| `df -h /` | 前：361G 已用 / 535G 可用（41%）；后：383G 已用 / 513G 可用（43%） |

可回收项（按需，**本任务未删**）：`work/images/rootfs.apfs`（5.24 GiB，仅打包中间件）、`work/hackios/ios165/rootfs.dmg`（4.4 GiB，改 `select-system.py` 后才会再用）。保留以免影响后续 G5/设备流程。

## 6. 阻塞点与需用户决定项

- 阻塞点：**无**。四项条件全部满足（设备无关 ✓ / 可用 535 G ≥ 40 GiB ✓ / `7z 26.06` ≥ 23 ✓ / 脚本存在可读 ✓）。
- 需用户决定：
  1. **G5 是否把 `work/images/rootfs.apfs` 删掉**（省 5.24 GiB；重建只需 33 s）。
  2. **darwin 分区尺寸**：本镜像仅占 8,365,539,328 B，`INSTALL.md:92` 要求其后留 runtime data；dipper 口径 24 GiB（`work/8ud-baseline/facts.md:121`）。equuleus 是否沿用 24 GiB 需在 GPT 阶段定。
  3. **boot 卷设备固件**（与 darwin 无关但同在 G5 路径上）：`fw-gpu/` 4 件必须用 equuleus 自己的 a630 文件并记录本机摘要（`build-userland.sh:34-39` 只查存在，无摘要闸）；`fw-wifi/firmware-5.bin` 有硬闸 `fef6539e…4127`；`fw-bt/` 2 件只查存在。

## 7. 最小可执行命令草案（可复现；本次已实跑，未再执行）

```sh
# 0) 前置
df -h /            # 需 ≥ 40 GiB 可用
7z i | head -1     # 需 23 或更新

# 1) 就位（ROOT = parents[2]）
mkdir -p work/darwin-build/tools/prepare work/darwin-build/tools/build
cp -p DIPPER/tools/prepare/prepare-ios.py work/darwin-build/tools/prepare/
cp -p DIPPER/tools/build/pack-darwin.py   work/darwin-build/tools/build/
ln -sfn <WORKSPACE>/work work/darwin-build/work
cd work/darwin-build

# 2) 解 IPSW（约 1 分钟；同时产出 userland 用 rootfs/cryptex/dyld cache）
python3 tools/prepare/prepare-ios.py \
  --ipsw <WORKSPACE>/work/ios-download/ipsw/iPhone10,3,iPhone10,6_16.5_20F66_Restore.ipsw

# 3) 打包（约 35 秒；不需要 THEOS）
python3 tools/build/pack-darwin.py

# 4) 校验
sha256sum work/images/darwin.img    # 期望 9efb156f417e32b6f92d709af33c0e8e584693c3fbd29eaf139b57eee3735560
stat -c %s work/images/darwin.img   # 期望 8365539328
```

注意：`pack-darwin.py:37-38` 拒绝覆盖已存在的输出，重跑前须先移走 `work/images/darwin.img`（或复用现有产物，无需重跑）。

**不需要**执行的（本次明确未做）：`bash tools/build/build-userland.sh`（需 Theos/SDK，会大量下载/编译，属重大动作）；任何 `pacman`/`yay`；任何 adb/fastboot。

## 8. 遗留风险

1. 脚本来自 `tmp/pi-github-repos/…` 缓存目录（HEAD `5fcd752`），非长期工程树；若该缓存被清理，需重新 clone 或把 `tools/{prepare,build}` 正式纳入工程树。
2. `work/darwin-build/work` 是被 `prepare-ios.py:47-48` 允许的目录级软链（它只拒绝 `ios165` 内镜像文件本身为软链）；若后续有人把镜像文件做成软链，脚本会按设计直接退出。
3. 摘要匹配证明「本机产物 = dipper 产物」；但若后续 IPSW 换版本（非 20F66），`EXPECTED` 与偏移都不可沿用（`LAB/docs/FROM-ZERO.md:162`）。