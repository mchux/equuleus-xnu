# dipper 默认 token 真实语义核实（供 8UD / equuleus 首引导决策）

纯主机核实，未接触设备（无 adb / fastboot）。
源码基线：`work/hackios/xnu-src/xnu-8796.121.2/`（下文行号均针对该树）；host 侧：
`tools/build/build-payload.py`、`work/hackios/userland/src/inject_sb.c`。

## 0. 机制（先钉死，后面所有结论都建立在它上面）

- 默认表：`pexpert/arm/pe_bootargs.c:13-47`（33 项）；gate：`pe_bootargs.c:69-73`
  （`SecureDTLookupEntry("/arm-io")` + `device_type == "dipper"`）。
- 注入语义：`pe_bootargs.c:78-92` —— **仅当 cmdline 里"没出现"该 token 时才追加默认值**；
  显式 `=0` 会 `PE_parse_boot_argn` 命中 → `default_used[i]=FALSE` → 不追加，`=0` 生效。
- 所以：**「不写」= 用 dipper 默认值；「写 =0」= 关闭**。"保持默认" = 从 cmdline 里删掉该项。
- 该 gate 由 loader 注入（`work/hackios/xnuloader/loader.c:3338-3341`，`plat->name`），
  8UD 上同样成立 → 8UD 确实吃这 33 项默认值。**不要改 loader**。

## 1. 结论速览

清单里「关掉 `fts=0` / `torch=0` / `haptic=0`」的三条理由**均不成立或过度保守**：

| 清单说法 | 核实结果 |
|---|---|
| `fts=0` 因为 8UD 固件是 `st_fts_e8.ftb`（dipper 是 `e1`） | **半错**：`mi8_fts.c` 全文**不出现任何固件文件名**（`grep -n 'ftb\|st_fts' bsd/dev/mi8_fts.c` → 0 命中），驱动假设芯片"已在跑 FTM5 固件"（`mi8_fts.c:24-25`）。固件名差异是 Android 侧 `fts,default-fw-name` 属性，**不是内核 boot-arg 的输入**。而 `fts=0` 的真实语义是**整个触摸驱动不启动**（`mi8_fts.c:1874`）→ 首引导将完全无触摸。**绝不能设 0**。 |
| `torch=0` 因为 8UD 走 lm3644+tlmm119（dipper 是 tlmm96/135） | **错**：`redwood_torch.c` **不碰任何 SoC GPIO**（`grep -in 'tlmm\|gpio\|pin' ` 仅命中 `spin_us`），它只走 SPMI arbiter 驱动 **PMI8998 自身的 flash-LED 外设**（`:1-12`），并且写前先按 peripheral id 校验（`:691` `id[0]!=0x18` 即拒绝）。8UD 与 dipper 共用 PMI8998 → 引脚方案差异与本 token 无关。 |
| `haptic=0` 因"未验证" | **参数名正确**（`haptic` 确实存在于表中，`:46`），语义同 torch：`haptic=0` = 振动马达驱动不启动（`redwood_haptic.c:963`）。它与 LED 无关，也不碰 GPIO。未验证 ≠ 必须关闭；写前同样有 id/读回校验。 |

**因此第一部分结论：33 项默认值在 8UD 上无需改动（全部"保持默认"）。**
唯一的取舍是 profile 级的 4 个 token（`mi8rp_mss/wifi_lx/wifi_station/bt`），见 §2 与
`g6-candidates-report.md`。

## 2. 逐项表

动作三选一：**保持默认 / 改为 X / 必须关闭(=0)**。默认值取自 `pe_bootargs.c:13-47`。

| 参数 | 默认值 | 语义（0 与 1/N 的行为） | 8UD 该设什么 | 依据(文件:行号) | 理由 |
|---|---|---|---|---|---|
| `fts` | 1 | 0 = `mi8_fts_init` 直接 return，ST FTS 触摸**完全不启动**（无触摸事件）；1 = 起线程跑 1..`fts_steps` 步 | **保持默认(1)**（绝不设 0） | 表 `pe_bootargs.c:14`；消费 `bsd/dev/mi8_fts.c:1874`（`if (!PE_parse_boot_argn("fts",...) \|\| !enabled) return;`）、`:1868` | 8UD 与 dipper 是**同 IC（ST FTS）、同 i2c 0x49、同 irq tlmm31、同 reset tlmm32**（`work/8ud-baseline/facts.md:162-165`）。驱动不读固件名，`e8 vs e1` 差异不构成关闭理由。设 0 = 首引导无触摸，Setup 界面无法操作 |
| `fts_steps` | 6 | 1..5 = 只做探测（时钟/引脚/供电/GENI/0x49 地址探测），**不产生触摸**；6 = 额外执行 step 6：复位→等 controller ready→读 id→开扫描→把触摸投到 `/dev/redwood-touch` | **保持默认(6)** | `mi8_fts.c:15-31`（步骤说明）、`:1877`（解析）、`:1699`（`if (fts_steps >= 6)` 的 step 6）、`:1863`（提前停） | 只有 6 才出触摸；1..5 是纯诊断。改成 5 等于自废触摸，无收益 |
| `fts_raw` | 0 | 打印原始 FIFO 事件的条数上限（缺省代码里是 40：`:1379`，被本默认值覆盖为 **0 = 不打 raw**） | **保持默认(0)** | `mi8_fts.c:27`（说明）、`:1379`、`:1704`（解析） | 纯日志量控制，非功能开关。0 = 安静，适合首引导 |
| `torch` | 3 | 0 = `redwood_torch_init` return（无 `/dev/redwood-torch`，iOS 手电筒按钮无效）；1 = 只读查看；2 = 开机点一次灯；3 = 开机不点灯、常驻为 iOS 服务（`/dev/redwood-torch` 0..1000） | **保持默认(3)** | `redwood_torch.c:22-30`（等级语义）、`:768-775`（init 与 `level==0` return）、`:691`（外设 id 校验） | 只驱动 PMI8998 flash 外设、与 8UD 的 lm3644/tlmm119 **不在同一路径**（驱动零 GPIO 访问）；3 开机不点灯，最坏情况是无手电筒 |
| `haptic` | 3 | 0 = 马达驱动不启动；1 = 只读；2 = 播 Android 三效果一次；3 = 常驻为 iOS Actuator 服务 | **保持默认(3)** | `redwood_haptic.c:21-27`、`:959-963` | 参数名就是 `haptic`（清单无误）；PMI8998 与 dipper 共用；写前 id 校验 + 逐写读回（`:15-20`） |
| `buttons` | 1 | 0 = 侧键/音量键驱动不启动；1 = 读 PMIC PON/GPIO（**只读**）并投按键事件 | **保持默认(1)** | `redwood_buttons.c:3`、`:34`（步骤）、`:675-695`（init：未显式给 `buttons` 时看 `touchscreen`，本 profile 未设 `touchscreen` 故依赖本默认值）、`:15-20`（**只读**） | 只读驱动，最坏情况是键不响应；8UD 的键同样在 PM8998/PMI8998 PON 上 |
| `buttons_steps` | 5 | 1..4 = 逐步探测并打印；5 = 持续轮询（唯一能出按键的值）；0 = 直接 return | **保持默认(5)** | `redwood_buttons.c:34-40`、`:692`（解析） | 只有 5 会真的工作 |
| `gpu` | 1 | 0 = 不启 GPU（纯软件渲染）；1 = 自启动 Adreno 630（`mi8_gpu_start_by_itself`），即 `adreno=21 adreno_skip=0x1c00 adreno_keep=1` 的等价短写 | **保持默认(1)** | `bsd/dev/mi8_adreno.c:5275-5288`（init/`gpu` 解析）、`:2404`；redwood 侧同名的 `gpu` 走 `redwood_adreno.c:4113` 但先找 **a660_** 固件（`:4076`），本 root.apfs 只有 a630_* → 自动放弃（`fw/` 缺失即打印 NOT STARTED） | GPU 是 SDM845/A630，与面板/指纹等差异项无关；桌面需要它。两条 `gpu` 消费路径已核实不会互相踩 |
| `mi8gpu_gmuclk` | 1 | 0/未给 = GMU 用默认时钟；1 = 先 `gmu_clock_200()` 提到高时钟，**若提不上则整个 GMU 启动被判失败并中止** | **保持默认(1)** | `mi8_adreno.c:1721`（`... && fast_clock && !gmu_clock_200()` → return false） | GPUCC 属同一 SoC；dipper 上已实测走通；改成 0 只是少一点性能，但没必要动 |
| `mi8gpu_zap_keep` | 1 | 0 = 不显式保持 zap 认证结果；1 = 保持 zap shader 认证状态（slumber 时不关） | **保持默认(1)** | `mi8_adreno.c:5040-5041` | zap 用 root.apfs 里的 a630_zap.mdt/b02（本轮已确认 mdt 差异无害、固件不需换） |
| `sb_fps_clamp` | 1 | 0 = 不干预；1 = SpringBoard 里"上限 ≤30 fps"的 CADisplayLink 范围被改成 60..60 | **保持默认(1)** | `work/hackios/userland/src/inject_sb.c:154`、`:252-262`（`strstr(kern.bootargs,"sb_fps_clamp=1")` 才挂钩） | 面板已实测 **1080×2248@60Hz**，把 ≤30 的请求抬到 60 正是想要的；纯用户态 hook，不碰硬件 |
| `mi8rp_mss` | 6 | 0 = **完全不碰 modem**（MSS）；1..3 = 到 `mss_w2a/w2bc`；4 = `mss_w2d`；5/6 = 起 `mss_w2e_thread` 全量起来；6 还额外 `lx_os_reserve_radio_memory` + `redwood_lx_net_early` | **A(首引导)=0；B(功能完整)=保持默认 6** | `bsd/dev/mi8_rproc.c:4696-4800`（init）、`:4725`/`:4746`（解析）、`:4778-4800`（mss==6 → lx reserve + 线程） | 这是 Wi-Fi/BT 侧的"总闸"。8UD 的 modem 分区固件集是 equuleus 的（不是 dipper 的），dipper 调校的 MSS 步骤在 8UD 上未验证；首引导必须关 |
| `mi8rp_hold` | 90 | 起 MSS 后最多等 90 s（等 FW_READY 之类） | 保持默认 | `mi8_rproc.c:3769-3770` | 只在 `mi8rp_mss/mi8rp_step` 生效时才被读；A 里等于无效 |
| `mi8rp_svc` | 1 | servreg 服务注册步骤（1 = 做） | 保持默认 | `mi8_rproc.c:3886` | 同上，仅步骤内消费 |
| `mi8rp_servreg` | 1 | 同上的 servreg 级别 | 保持默认 | `mi8_rproc.c:3598` | 同上 |
| `mi8rp_wlfw` | 1 | WLAN 固件服务（wlfw）级别；`=4` 是"先开射频四路供电"的实验分支 | 保持默认 | `mi8_rproc.c:3600`、`:4761-4768`（`pre == 4` 分支） | 同上；8UD 的 WLAN 固件来自其自身 modem 分区，未验证 |
| `mi8rp_bdf` | 1 | 是否让 WLFW 下发 board data（bdf） | 保持默认 | `mi8_rproc.c:3483` | 同上 |
| `mi8rp_wsmmu` | 3 | WLFW 的 SMMU 级别（0 = 不碰） | 保持默认 | `mi8_rproc.c:3495` | 同上 |
| `mi8rp_lx` | 1 | `mi8rp_mss==6` 时是否提前预留 LX 无线内存池并 `redwood_lx_net_early()` | **A 中因 `mi8rp_mss=0` 而天然失效；B 保持默认** | `mi8_rproc.c:4783-4795` | 与 mss 强绑定 |
| `mi8rp_lxirq` | 1 | LX 的中断模式开关 | 保持默认 | `mi8_rproc.c:3497` | 同上 |
| `mi8rp_step` | **无默认**（不在表中） | 0/未给 = 不跑诊断步骤线程；N = 跑 1..N 步 | 不设 | `mi8_rproc.c:4824`（`!PE_parse_boot_argn(...) \|\| last == 0 → return`） | 不在 33 项内；本 cmdline 未给 → 诊断线程不启动 |
| `wifi_lx` | 2 | `redwood_wifi_option()` 的取值：**2 = 由内核按 ath11k 顺序亲自驱动 radio**；0 = 走 `redwood_wlfw` 的交换流程；仅在 `wifi=1`/`wifi_step=N` 且 `wifi_lx=2` 时走到 `step_exchange`→`step_driver` | **A=0（显式）；B 保持默认 2** | `bsd/dev/redwood_wifi.c:344-368`（解析/`stands_for` 兜底）、`:3355-3370`（`wifi_lx` 决定 step 的走法）、`:4270-4277`（**没有 `wifi=1`/`wifi_step` 就直接 return**）、`:121-129`（`wifi_station=1` 语义） | 关键事实：`build-payload.py --wifi` **不会**在 cmdline 里写 `wifi=1`，因此 `redwood_wifi.c`（SM8350/WCN6750 的那套）在 8UD 上本就不启动；dipper 的 WCN3990 走 `mi8rp_*` + 用户态。这两个 token 在 8UD 上实际是**惰性**的 |
| `wifi_station` | 1 | 仅在 `wifi_lx=2` 且 radio 起来后：1 = 驱动常驻、station 交给内核（配合 `wifi_scan`/`wifi_join`） | **A=0；B 保持默认** | `redwood_wifi.c:121-129`、`:351` | 同上，惰性 |
| `wifi_quiet` | 1 | `redwood_wifi_init` 的 `quiet` 标志（`wifi_loud=1` 逆转），只影响日志量 | 保持默认 | `redwood_wifi.c:355-357`、`:4295` | 纯日志 |
| `bt` | 7 | 0 = BT 不启动；N = 跑 1..N 步（6 = 3.2 Mbaud）；**默认值还有额外一闸**：`PE_boot_arg_is_default("bt")` 且（`mi8rp_mss==0` 或 无 `wifi_mac`）时打印 "default skipped" 并返回 | **A=0（显式）；B 保持默认 7** | `bsd/dev/mi8_bt.c:6-12`（WCN3990/qup6/引脚 45-48）、`:1972-1985`（init、默认闸） | 与 Wi-Fi 共用射频供电；8UD 是同 SoC 的 qup6/WCN3990，但 BT 固件 `crbtfw21.tlv/crnv21.bin` 是 dipper 抽的，首引导先关 |
| `audio` | 5 | 5 = 常驻扬声器会话；0 = 关；另 `audio=2/3/4` 是诊断流 | 保持默认(5) | 表 `:41`；`mi8_rproc.c:4707-4760` | 不在清单内；8UD 的 TAS2557（i2c 0x4c/irq30/rst76）与 dipper 可复用（`diff-vs-dipper.md:31`），但 8UD **无 spk_id 引脚**——见风险 R2 |
| `battery` | 1 | 1 = 读电池（loader 提供的共享内存地址） | 保持默认 | 表 `:44`；`redwood_battery.c` | 8UD 双电池 profile 只影响容量/电流常量（`diff-vs-dipper.md:15`），不改变 token 语义 |
| `fb_partial` / `fb_flip` / `fb_native` | 0 / 1 / 2 | framebuffer 部分刷新/翻转/native 缩放 | 保持默认（`fb_native=2` 已确认） | 表 `:22-24` | 面板 1080×2248@60Hz 已实测匹配 |
| `thermgov` / `ffix` | 66 / 1 | 温控调速阈值 / 帧修正开关 | 保持默认 | 表 `:38-39` | 无 8UD 证据要求改 |

**UNKNOWN 项（明确标注）**：
- 8UD 触摸模拟供电是否同样是 PM8998 **L28（ldoa28）**、I/O 使能是否同样是 **GPIO23**：本 session 未取到 8UD DT 的对应节点（查了 `work/8ud-baseline/facts.md:160-166`、`diff-vs-dipper.md:12`，二者只记录 i2c/irq/reset/fw-name）。`mi8_fts.c:3-31` 的 step 3 会写 L28/GPIO23，写前有 arbiter channel 类型校验，最坏是 step 3 失败并停在该步。
- 8UD 是否真有 PMI8998 haptics/flash 外设在用（facts.md 明确写"haptics 电压本轮未采，UNKNOWN"）：两个驱动都在写前校验 peripheral id 并逐写读回，最坏是不动作。

## 3. 关键判据的落点

8UD 与 dipper 共享：SoC SDM845、面板 EA8074 1080×2248、**PMI8998**、TAS2557、FTS 触摸 i2c0x49/irq31/rst32。
不同的是：屏下 goodix(irq121)、无 spk_id、`slpi_us`（vs `slpi_dp`）、NDT 双压感节点、
torch 外部芯片 lm3644+tlmm119、触摸固件名 e8/e1。逐项核对后：

- **依赖"触摸固件名"的默认值：不存在**（内核里没有固件名常量，见 `fts` 行）。
- **依赖"torch 外部芯片/引脚"的默认值：不存在**（`redwood_torch.c` 零 GPIO 访问）。
- **依赖"指纹形态（irq121）"的默认值：不存在**（无指纹 token）。
- **依赖"slpi_us"的默认值：不存在，且与 RPROC 拓扑不冲突**。`slpi_us`/`slpi_dp` 是 DT 属性
  `qcom,firmware-name`（Android rproc 用它挑固件名），本内核**从不读**它
  （`grep -rain 'firmware-name' --include=*.c --include=*.h` 与 `slpi_us|slpi_dp` → 均 0 命中）。
  内核里出现的 slpi 只是 **SoC 级 PD 名**，两机同为 SDM845、同名：
  `bsd/dev/mi8_hostsvc.c:57-58`（`msm/slpi/root_pd`、`msm/slpi/sensor_pd`，90 s 超时）与
  `mi8_rproc.c:1085`（把 `SLPI` 前缀的镜像名排除在 modem 固件枚举之外）。这些只在
  `mi8rp_mss`/`mi8rp_step` 生效时才被消费（`mi8_rproc.c:3587` 附近）。
- **依赖"NDT 双压感"的默认值：不存在**（无压感 token）。
- **依赖"无 spk_id"的默认值：`audio` 一族**（风险 R2，未改）。
- 剩下的差异（modem/Wi-Fi/BT 的固件集）**由 profile 层显式控制**（`mi8rp_mss`/`bt`），不靠默认值猜。

## 4. 一份可复核的最小证据清单

```
grep -n '{ "' work/hackios/xnu-src/xnu-8796.121.2/pexpert/arm/pe_bootargs.c     # 33 项 + 行号
grep -n 'ftb\|st_fts' .../bsd/dev/mi8_fts.c                                     # 0 命中（无固件名）
grep -in 'tlmm\|gpio\|pin' .../bsd/dev/redwood_torch.c .../redwood_haptic.c     # 仅 spin_us
grep -rain 'slpi_us\|slpi_dp\|firmware-name' --include=*.c --include=*.h \
  work/hackios/xnu-src/xnu-8796.121.2                                          # 0 命中（PD 名 "slpi" 另有，见 §3）
grep -n 'PE_parse_boot_argn' .../bsd/dev/mi8_rproc.c | wc -l                    # 20+ 处，全部在步骤函数内
```