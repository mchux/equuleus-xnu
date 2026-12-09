# g6 两个 payload 候选报告（A 保守 / B 带 --wifi）

纯主机生成与验证；**全程未用 adb / fastboot**，未安装任何包，未下载任何文件。
Token 语义依据见同目录 `token-semantics.md`（结论：33 项 dipper 默认值在 8UD 上**全部保持默认**，
清单里的 `fts=0 / torch=0 / haptic=0` 三条**均不采用**）。唯一的取舍是 profile 级 4 个 token，
即 `build-payload.py` 的既有行为：不带 `--wifi` 会显式写 `mi8rp_mss=0 wifi_lx=0 wifi_station=0 bt=0`，
带 `--wifi` 则写 `wifi_mac=<本地管理单播>`、让这 4 项回落到 dipper 默认值（6/2/1/7）。

## 0. 生成命令（真实执行，exit=0）

```
# A
python3 tools/build/build-payload.py --output work/runs/g6-a-conservative \
  --boot-img work/edk2/boot-equuleus.img --seconds 300 \
  > work/hackios/logs/g6a-20261201-171123.log 2>&1        # exit=0
# B
python3 tools/build/build-payload.py --output work/runs/g6-b-wifi \
  --boot-img work/edk2/boot-equuleus.img --seconds 300 --wifi \
  > work/hackios/logs/g6b-20261201-171125.log 2>&1        # exit=0
```

两个日志尾部均为打包器的标准完成两行，无 `Missing / stale / refused` 字样。

## 1. 候选 A：`work/runs/g6-a-conservative`（首引导推荐）

| 项 | 值 |
|---|---|
| payload.bin 大小 | **26,416,264 B** |
| payload.bin sha256 | **a2d1f6cb6ff52370b28d06e3f0a2ac9ee952e7a94bfd90703a1983dc62f7122c** |
| cmdline（126 B） | `loader_return_after=300 epoch=1796116283 bootcpu=7 cpus=7 ufs=2 root_apfs=ufs_darwin mi8rp_mss=0 wifi_lx=0 wifi_station=0 bt=0` |
| XNUP | magic `0x50554E58`（`b'XNUP'`），length 字段 26,416,256 = 文件长度−8 ✔ |
| 条目 | kernel 15,713,184 / ramdisk 10,702,848 / cmdline 127（含 NUL，16 B 对齐） |
| SHA256SUMS | `sha256sum -c` → 6/6 全部"成功" |

## 2. 候选 B：`work/runs/g6-b-wifi`（功能完整）

| 项 | 值 |
|---|---|
| payload.bin 大小 | **26,416,248 B** |
| payload.bin sha256 | **809e0b795cbd9cc0001beb6cfd9e64308ba0464d0770c9515e3af6097f2c1aac** |
| cmdline（111 B） | `loader_return_after=300 epoch=1796116285 bootcpu=7 cpus=7 ufs=2 root_apfs=ufs_darwin wifi_mac=00:11:22:33:44:55` |
| XNUP | magic `0x50554E58`，length 字段 26,416,240 = 文件长度−8 ✔ |
| 条目 | kernel 15,713,184 / ramdisk 10,702,848 / cmdline 112（含 NUL） |
| SHA256SUMS | `sha256sum -c` → 6/6 全部"成功" |
| `--wifi` 硬闸 | **全部通过（wifi_ok=true）**，详见 §2.1 |

### 2.1 `--wifi` 的四道闸（逐一实测）

| 闸 | 检查 | 结果 |
|---|---|---|
| WCN3990 特性文件 | `fw-wifi/firmware-5.bin` 的 sha256 必须 = `fef6539e0127579536bc977be57a90d018b83f2931fedc3a8870fbe38d6c4127`（60 B） | 通过（`sha256sum` 实测一致）；且 `root.apfs /fw/firmware-5.bin` 同 sha | 
| BT 固件入包 | `flashboot.apfs /fw/{crbtfw21.tlv,crnv21.bin}` 必须与 `fw-bt/` 同 sha | 通过（4,591 B / 222,988 B 均在） |
| BT daemon | `root.apfs` 需有 `/LaunchDaemons/com.apple.bluetoothd.plist`、`BlueTool.plist`、`/etc/bluetool/BCM4357B1_placeholder.hcd` | 三者 `apfs-tool stat` 全部 present |
| MAC | `local/wifi-mac` 本地管理单播 MAC | 由打包器新建（18 B，mode 600，`00:11:22:33:44:55`），未覆盖任何既有文件 |

注意：`firmware-5.bin` 只有 60 B 是**正确的**——它是 linux-firmware 的 WCN3990/hw1.0 特性位文件，
不含可执行 DSP 固件（`docs/build/INPUTS.md:78-84`）；真正的 modem/wlan 固件在运行时从手机
`modem` 分区读（`mi8_rproc.c` step 5）。

## 3. 身份校验（两个候选共用同一 boot img）

- `boot-equuleus.img` 在 A / B / g5 三者 sha **完全一致**：`8f34e2f7dcc99dd8bb9d4999edf7b4a301d9a1a5f86e7d7892de82b6702b18aa`（6,567,936 B）。
- 逐层实测：`img[2048:]` → zlib gzip → 7,340,296 B；其中
  **offset 192 起 7,340,032 B 与 `work/edk2/workspace/Build/equuleus/RELEASE_CLANG38/FV/FVMAIN_COMPACT.Fv`
  逐字节相同**（sha `720a3563…`，`dec[192:192+7340032] == bv` → True）；
  其后 72 B 为 shim 的 `XNUP` 头，再后是 payload。
- 计数（`grep -a -o -i`）：
  - `FVMAIN.Fv`（30,590,720 B，同一次构建产物）→ **equuleus = 52、dipper = 2** ✔（与 g5 报告一致）
  - `FVMAIN_COMPACT.Fv`（7,340,032 B，即 img 内嵌层）→ equuleus = 1（唯一命中是构建路径字符串
    `<HOME>/.../Build/equuleus/RELEASE_CLANG38/...`）、dipper = 0
  - 结论：**dipper 计数仍为 2，未增加**；equuleus 身份未变。两个候选的 boot img 与 g5 同一字节，故该结论对 A/B 同等成立。
- 打包目录文本层：`manifest.json` / `cmdline.txt` / `SHA256SUMS` 中 `dipper` 出现 0 次。

## 4. A vs B vs 当前 `g5-equuleus-payload`

| 项 | g5（当前） | A 保守 | B 带 wifi |
|---|---|---|---|
| payload.bin 大小 | 26,416,264 | 26,416,264（+0） | 26,416,248（**−16**） |
| payload.bin sha256 | 4f6878bb35bf41fe… | a2d1f6cb6ff52370… | 809e0b795cbd9cc0… |
| cmdline 长度 | 126 B | 126 B | **111 B（−15）** |
| 与 g5 的 token 差异 | — | **仅 `epoch`**（1796114474 → 1796116283） | 删 `mi8rp_mss=0 wifi_lx=0 wifi_station=0 bt=0`（42 B）、加 `wifi_mac=…`（27 B）、`epoch` 变 |
| 生效的 4 个 profile token | mss=0 lx=0 station=0 bt=0（显式） | 同 g5（显式 0） | **mss=6 lx=2 station=1 bt=7（回落默认）** |
| kernel / root.apfs / flashboot.apfs / loader.efi / boot-equuleus.img | 见 g5 | **全部同 sha（未重建）** | **全部同 sha（未重建）** |
| manifest `wifi_enabled` / `bluetooth_enabled` | false / false | false / false | **true / true** |
| manifest `wifi_feature_metadata` | `{}` | `{}` | `{firmware-5.bin: fef6539e…}` |
| SHA256SUMS 校验 | 6/6 成功 | 6/6 成功 | 6/6 成功 |

> 说明：payload 大小差 16 B 只是 cmdline 条目长度差在 16 B 对齐后的结果（126+1=127 → 128；111+1=112 → 112）。
> **A 与 g5 唯一差异是 epoch**，因此 A 与 g5 的运行时行为应完全一致（同一份 kernel/root/flashboot/loader/boot img）。

## 5. 推荐

**首引导用 A（`work/runs/g6-a-conservative`）**，理由：

1. A 与已被采纳的 g5 在硬件路径上**零差异**（只换了 epoch），任何"起来了/没起来"的现象都能直接与 g5 的经验对照。
2. B 会让 `mi8rp_mss=6` 真正拉起 **MSS(modem) + WLFW**，并在 `mss==6` 时提前 `lx_os_reserve_radio_memory`
   + `redwood_lx_net_early()`（`mi8_rproc.c:4778-4795`）；这些步骤是按 **dipper 的 modem 分区固件集**
   调校的，8UD 的 modem 分区装的是 equuleus 自己的固件（`mi8_rproc.c:1098` 的 step 5 只读枚举
   `image/mba.mbn`、`wlanmdsp.mbn`、`bdwlan.102/104`、`qdsp6m.qdb`）——**未在 8UD 上验证**。
3. B 的 `bt=7` 依赖 dipper 抽出的 `crbtfw21.tlv/crnv21.bin`；`bt` 默认值还有额外闸
   （`mi8_bt.c:1982`：默认值 + 无 `wifi_mac`/`mi8rp_mss=0` → 直接跳过），B 里正好解锁它。
4. B 会让音频在等 `FW_READY` 时最多等 90 s（`docs/install/STARTUP.md:132`），首引导观感更差。

**顺序建议**：先刷 A 拿到一次干净的启动日志（触摸/面板/按键/手电/振动都在默认值下生效），
确认 viper 稳定后再用 B 做"Wi-Fi 是否可复用"的单变量实验（B 与 A 的差异已被隔离成 1 个 token 组 + 1 个 MAC）。

## 6. 残留风险

- **R1（B 专属）modem/WLAN 固件集**：`mi8rp_mss=6` 走 dipper 调校的 MSS 步骤，8UD 的 modem 分区固件
  是否满足 `mi8_rproc.c:1098` 的枚举与 WLFW 服务，无实机证据。失败模式预计为"Wi-Fi 不工作 + 日志报错"，
  但 `mi8rp_hold=90` 会拖慢首引导。
- **R2 音频 `audio=5`**：8UD **无 spk_id 引脚**（`work/8ud-baseline/diff-vs-dipper.md:13` 第 4 行、`:28`）；默认值未改，若音频驱动在
  spk_id 判定上硬失败，表现为无声（不是硬件风险），日志可判。
- **R3 `fts=1` step 3 的供电假设**：驱动会写 PM8998 **L28** 与 **GPIO23**（`mi8_fts.c:15-16,414-439`）；
  8UD 是否同为主机侧未采证（UNKNOWN，见 `token-semantics.md` §2）。写前有 arbiter channel 类型校验，
  最坏是 step 3 失败并停在该步 → 无触摸。**A 与 g5 在此完全同路径**，故不引入新风险。
- **R4 `--wifi` 不等于 `wifi=1`**：`redwood_wifi.c`（SM8350/WCN6750 那套）需要 `wifi=1`/`wifi_step=N`
  才会启动（`:4270-4277`），而打包器不写这两个 token；因此 B 的 `wifi_lx=2/wifi_station=1` 在 8UD 上
  实际是**惰性**的，真正的 Wi-Fi 只能走 `mi8rp_mss` → MSS/WLFW → 用户态 ath10k 这条 dipper 路径。
  换言之 **B 的"wifi_ok=true"只是打包闸通过，不代表 8UD 上 Wi-Fi 可用**。
- **R5 torch/haptic**：均在写前按外设 id 校验 + 逐写读回（`redwood_torch.c:691`、`redwood_haptic.c:15-20`），
  外设不符即放弃；但"8UD 的 PMI8998 是否真有该外设"仍属未采证（facts.md 明写 haptics UNKNOWN）。
- **R6 本链禁 adb**：以上全部为主机静态验证；A/B 的实机行为（触摸是否出事件、灯/马达是否被拒绝、
  B 的 modem 是否起来）**只有刷写后的启动日志能回答**，本报告不对实机结果作任何断言。