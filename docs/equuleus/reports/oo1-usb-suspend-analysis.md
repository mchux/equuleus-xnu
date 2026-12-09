# OO-1 转向分析：USB 卡在 DEV_STATE_SUSPENDED（主机侧只读分析）

日期：2026-12-01
执行者：ds-exec（子代理）
前置任务：刷 jj1-loader-fix.img → 拉内核日志（**失败**，见 §0）

---

## 0. 前置任务结果：内核日志未拿到

| 步骤 | 命令 | 结果 |
|---|---|---|
| 刷机 | `fastboot -s <DEVICE_SERIAL> flash boot work/runs/jj1-loader-fix/boot-equuleus-jj1.img` | **OKAY**（Sending 6520KB OKAY 0.160s / Writing OKAY 0.037s） |
| reboot | `fastboot -s <DEVICE_SERIAL> reboot` | OKAY |
| 等 xnuloader | 轮询 3 次 / ~30s | **出现**（22:48:31，`xnuloader  fastboot`） |
| getvar version | `timeout 60 fastboot -s xnuloader getvar version` | **exit=124 超时 60s** |
| getvar product | `timeout 60 fastboot -s xnuloader getvar product` | **exit=124 超时 60s** |
| getvar 重试 | `timeout 30 ...` | **exit=124** |
| oem log | `timeout 115 fastboot -s xnuloader oem log` | **exit=124**，输出仅 `< waiting for xnuloader>` |

- 镜像：`work/runs/jj1-loader-fix/boot-equuleus-jj1.img`
  - size = **6,676,480 B**
  - sha256 = **bd45c013788712d73a6c7c2b58207a2df82012af1495fb5273eec43bcb7b6c37**
- 主机枚举完全正常：`/sys/bus/usb/devices/1-7` → product=`xnuloader`, 18d1:d00d, speed=480,
  runtime_status=`active`, control=`on`, autosuspend_delay_ms=2000
- **结论：`get_staged` / `oem log` 全部无法执行 → 内核日志、panic 信息、13 层 lr 回溯符号均未获得。**
  本任务的核心目标（拉完整内核日志）**未达成**，原因就是 USB 协议层不通。

---

## 1. jj1 修复部分成功（错误变化对比）

| 版本 | 屏幕/日志错误 | 含义 |
|---|---|---|
| kk1 / oneshot | `failed to submit data transfer: not ready` | submit 未被调用 → 事件没派发 |
| **jj1（本轮）** | `efi usb msg setup packet not allowed in state dev state suspended` | **submit 已被调用**，但设备状态机处于 SUSPENDED |

**判定：`usb_dispatch_events()`（raise_tpl(TPL_CALLBACK)+restore_tpl）确实生效** —— 事件已经流到
UsbDeviceDxe 并被处理，只是在状态机里被拒。jj1 修的是**上一层的正确问题**，现在暴露的是下一层。

---

## 2. DEV_STATE_SUSPENDED 状态机分析（关键结论）

### 2.1 源码不可得（不是编译问题，是根本没有源码）
```
$ find / -name 'UsbDevSmImpl.c'   →  (无结果)
```
二进制里内嵌的原始路径（官方构建）：
```
/usr/local/google/buildbot/src/googleplex-polygon-android/crosshatch-qpr1/boot_images/QcomPkg/Drivers/UsbDeviceDxe/UsbDevSmImpl.c
.../Build/SDM845LA_Core/RELEASE_CLANG39LINUX/AARCH64/QcomPkg/Drivers/UsbDeviceDxe/UsbDeviceDxe/DEBUG/UsbDeviceDxe.dll
```
**`UsbDeviceDxe` 在本仓库中是预编译二进制**（`Platform/EFI_Binaries/Drivers/sdm845/UsbDeviceDxe/UsbDeviceDxe.efi`），
在 `dxe.fdf.inc:143-145` / `Apriori.fdf.inc:203-205` 里以 `SECTION PE32` 直接打包，**不参与编译**。
→ **"改 UsbDevSmImpl.c 的挂起逻辑"这条路在当前树里不可行（无源码）。**

### 2.2 错误打印位置（精确）
反汇编定位（PE32, AArch64，imagebase 0，`.text` va=0x1000）：

| 符号/字符串 | VA | 说明 |
|---|---|---|
| `"%a: %a not allowed in state %a"` | 0x798d | 错误格式串 |
| `"Dev_EventError"` | 0x79ad | 填入 %a（事件名） |
| `Dev_EventError` 函数体 | **0x3390** | `mov w0,#-0x80000000(EFI_INVALID_PARAMETER); bl DebugPrint` → `mov w0,#7` 返回 |

调用点（唯一）：`0x33bc: add x1,x1,#0x98d` / `0x33c0: add x2,x2,#0x9ad` → `0x33cc: bl DebugPrint`，
函数入口 `0x3390`。**即：`Dev_EventError(state, msg)` 在 `UsbDevSmImpl.c` 的 `Dev_EventError` 里打印。**

### 2.3 状态表（已从二进制精确导出）
状态表数组：`.data` **base=0x9130，5 项，stride=0x60**，`[0]` = 状态名指针。
索引函数 `0x3110`：`cmp w0,#4; b.ls; umull x8,w0,#0x60; ldr x0,[0x9130+x8]`（`cmp #4` → 5 个状态）。

| idx | 状态名 | 结构体地址 |
|---|---|---|
| 0 | DEV_STATE_DETACHED | 0x9130 |
| 1 | DEV_STATE_ATTACHED | 0x9190 |
| 2 | DEV_STATE_DEFAULT_ADDRESSED | 0x91f0 |
| 3 | DEV_STATE_CONFIGURED | 0x9250 |
| 4 | **DEV_STATE_SUSPENDED** | 0x92b0 |

消息名表在 `0x7700`（10 项，`cmp w0,#9; b.hi`）：
`0 None / 1 SetupPacket / 2 EpStatusChangedRx / 3 EpStatusChangedTx / 4 BusEventDetach /
5 BusEventAttach / 6 BusEventReset / 7 BusEventSuspend / 8 BusEventResume / 9 BusEventSpeed`

**DEV_STATE_SUSPENDED 行的处理函数（.data 文件偏移）：**

| 事件 | 偏移 | 处理函数 | 备注 |
|---|---|---|---|
| None | 0x92c8 | 0x3390 | Dev_EventError |
| **SetupPacket** | **0x92d0** | **0x3a70** | 真正的 setup 解析器（`cmp w1,#2`、读 `[x3,#0xc]`、查 `[x19,#0x290]`）|
| EpStatusChangedRx | 0x92d8 | 0x3390 | Dev_EventError |
| EpStatusChangedTx | 0x92e0 | 0x3420 | `mov w0,wzr; ret` |
| BusEventDetach | 0x92e8 | 0x3390 | Dev_EventError |
| BusEventAttach | 0x92f0 | 0x33e0 | `mov w0,#2` → 转 DEFAULT_ADDRESSED |
| BusEventReset | 0x92f8 | 0x3390 | Dev_EventError |
| BusEventSuspend | 0x9300 | 0x412c | `ldr w0,[x0,#0x200]; ret` |
| **BusEventResume** | **0x9308** | **0x0 (NULL)** | 挂起态**没有** Resume 处理 |
| BusEventSpeed | 0x9310 | 0x600000006 | 非代码（数据） |

### 2.4 回答转向清单里的 4 个问题

1. **由什么条件进入 SUSPENDED？**
   由 `EfiUsbMsgBusEventSuspend`（msg 7）驱动。CONFIGURED 行 msg7 槽 = `0x33e0`
   （`mov w0,#2`，返回值即下一状态）——即 **CONFIGURED --BusEventSuspend--> 下一状态**。
   该事件由 **`UsbfnDwc3Dxe`** 上报（其字符串含 `UsbfnDwcHandleU2Enable`、`EnterLPM`/`ExitLPM`、
   `SID_SOFN`、`PLL2 lock`）。**即：DWC3 控制器检测到链路 suspend（U3/L2 或 SOF 中断）→ 上报 BusEventSuspend。**

2. **有没有 idle timeout / 自动挂起？**
   `UsbDeviceDxe` 内**没有** idle timer 字符串（无 `Idle`/`Timeout` 字样）。
   自动挂起能力在 **`UsbConfigDxe`**：字符串 `UsbConfigEnterLPM` / `UsbConfigExitLPM` /
   `%a: failed to enter LPM` / `UsbConfigToggleMode` / `USB Device mode compliance override set`。
   **但 `UsbConfigDxe` 官方与我们 sha 完全相同**（`0169293e228bc6a9…`）。

3. **`SETUP packet not allowed in state` 在哪打印？**
   `UsbDevSmImpl.c` 的 `Dev_EventError`，二进制 VA **0x3390**，格式串 VA 0x798d，
   唯一调用点 **0x33bc/0x33c0**（见 §2.2）。
   （注：SUSPENDED 行 SetupPacket 槽确实指向 0x3a70 这个真解析器，说明**不是**该槽直接报错；
   报错来自"处理函数返回 7"或 `DevSmProcessEvent` 的 `cmp w19,#5` 越界路径。）

4. **有没有 resume 路径？谁应触发？**
   - DETACHED/ATTACHED/DEFAULT_ADDRESSED/CONFIGURED 行都有 Resume 槽（值 0x33e0 / 0x3418 / 0x3c94）。
   - **SUSPENDED 行 Resume 槽 = NULL(0x0)** → 挂起后无法靠 BusEventResume 退出。
   - 退出挂起的唯一途径：`BusEventAttach`(0x33e0 → 状态 2) 或 `BusEventDetach`。
   - 应由 `UsbfnDwc3Dxe` 在检测到 resume 时上报 `EfiUsbMsgBusEventResume`。

---

## 3. 可配置项（PCD）清单：**没有**

```
$ grep -rniE 'PcdUsb|Suspend|IdleTimeout|Lpm|U1|U2' Platform/Qualcomm/sdm845/sdm845.dsc   → 0 命中
$ grep -rn 'PcdUsb' Silicon/Qualcomm/QcomPkg/*.dec QcomCommonDsc.inc                        → 0 命中
```
- `sdm845.dsc` 只有 69 行，`[PcdsFixedAtBuild.common]` 段全是内存/GIC/栈地址，
  **无任何 USB 挂起 / LPM / U1U2 相关 PCD**。
- `UsbDeviceDxe` 在本树**不参与编译**（见 §2.1），因此 `.dsc` 里也没有它的 PCD 作用域。
- **结论：无法通过改 `.dsc` PCD 关闭挂起。**

---

## 4. 官方 vs 我们的 UsbDeviceDxe 对比：**逐字节完全相同**

提取方法：boot.img → 解压 kernel gzip → 找 `_FVH` 外层 FV → FFS 链找 GUID `9E21FD93`(FVMAIN_COMPACT)
→ LZMA 解压（dataoff=0x14, props=0x5d, dict=0x1000000）→ 内层 FV（GUID `8C8CE578-8A3D-4F1C-9935-896185C32DD3`）
→ 按 GUID `3299A266-15F0-4346-8318-716336736D3E` 取 PE32 段。

| | 值 |
|---|---|
| 官方 `UsbDeviceDxe` PE32 | 45056 B, sha256 = `267f404d40a513b7d1730631832dd50365d2b9efc39160c4a04472484e14750f` |
| 我们 `UsbDeviceDxe` PE32 | 45056 B, sha256 = `267f404d40a513b7d1730631832dd50365d2b9efc39160c4a04472484e14750f` |
| **same_or_diff** | **SAME（完全一致）** |

**重要修正：转向指令里"官方是否用了不同的 UsbDeviceDxe"这一假设不成立 —— 二进制完全相同。**

### 4.1 全部 USB 相关模块对比

| 模块 | 官方 sha(前16) | 我们 sha(前16) | 结论 |
|---|---|---|---|
| **UsbDeviceDxe** | 267f404d40a513b7 | 267f404d40a513b7 | **相同** |
| UsbfnDwc3Dxe | 5cc9724a8e8131a8 | 5cc9724a8e8131a8 | **相同** |
| UsbInitDxe | 8634f160168c906c | 8634f160168c906c | **相同** |
| UsbConfigDxe | 0169293e228bc6a9 | 0169293e228bc6a9 | **相同** |
| UsbPwrCtrlDxe | 9a57b2d69e809727 | 9a57b2d69e809727 | **相同** |
| XhciDxe | 4eb32cb51117d5f2 | 4eb32cb51117d5f2 | **相同** |
| XhciPciEmulation | d833027a054a4da3 | d833027a054a4da3 | **相同** |
| UsbKbDxe | 0c5bc8e92495589e | 0c5bc8e92495589e | **相同** |
| UsbMsdDxe | 64d50d4738681f07 | 64d50d4738681f07 | **相同** |
| UsbBusDxe | 93fd0910e59043cb | df826a5737a59017 | **不同**（源码同：MdeModulePkg/Bus/Usb/UsbBusDxe，构建路径/工具链不同；host 侧模块） |
| UsbMassStorageDxe | f7821cd309e7c7ff | c2037f85e5c5d437 | **不同**（同上，host 侧） |
| UsbMouseDxe | 539b79904bf5b995 | 7cdc2e53ec818930 | **不同**（同上，host 侧） |

- 官方内层 FV **83** 个文件；我们 **85** 个，多出的 2 个是：
  - `D82F808B-ECCA-4BB8-8E9F-9B9BAFC490F5` **XnuLoader** (72704 B)
  - `DB99A07E-4E35-4491-957E-EF89C3DD57A0` **XnuLoaderDxe** (28672 B)
- 官方 FD 全程 `RELEASE_CLANG39LINUX`（crosshatch-qpr1 boot_images 产物）；
  我们的 `UsbBusDxe` 内嵌路径是 `.../workspace/Build/equuleus/RELEASE_GCC5/...`。
- **device-mode（fastboot gadget）用到的整条链 —— UsbfnDwc3Dxe → UsbDeviceDxe → UsbInitDxe → UsbConfigDxe —— 全部逐字节相同。**
  所以"官方能跑我们不能"**不能**归因于这几个模块的编译差异。

---

## 5. 改动方案

### 5.1 被否掉的方案
- ❌ **改 `UsbDevSmImpl.c`**：源码不在树里（`find / -name UsbDevSmImpl.c` 无结果），
  `UsbDeviceDxe` 是预编译 PE32 直接进 FDF，**不参与编译**。
- ❌ **改 `.dsc` PCD 关挂起**：无任何 USB suspend/LPM PCD（§3）。
- ❌ **换官方 `UsbDeviceDxe.efi`**：已与我们的完全相同，换了也没变化。

### 5.2 唯一可行的二值补丁（若仍要走 UsbDeviceDxe 路线）
因为 `UsbDeviceDxe` 有 **完整的 `.reloc` 段**，`.data` 里的函数指针可被重定位，所以可以
**直接二值补丁 PE32 的 `.data` 状态表**，把 SUSPENDED 行的 SetupPacket 槽改指向
DEFAULT_ADDRESSED 行的 SetupPacket 处理函数。

- 目标：`UsbDeviceDxe.efi` 文件偏移 **0x92d0**（= `.data` va 0x92d0，`rawptr==va`）
- 现值：`70 3a 00 00 00 00 00 00`（0x3a70，SUSPENDED.SetupPacket）
- 改为：`28 34 00 00 00 00 00 00`（0x3428，DEFAULT_ADDRESSED.SetupPacket）
- **不需要**改 `.reloc`（0x3428 与 0x3a70 同属 `.text` 页，页基址相同；该页已存在重定位项）
- 改完重新打包进 FDF：`Platform/EFI_Binaries/Drivers/sdm845/UsbDeviceDxe/UsbDeviceDxe.efi`
  （FDF 用 `SECTION PE32 = <该文件>`，直接替换文件即可，**无需重编 EDK2**，只需重新 GenFds 生成 FD）
- 预期：挂起态收到 SETUP 时不再 `Dev_EventError`，而走 `0x3428` 的 setup 解析；
  但这**不会**让状态机离开 SUSPENDED（仍无 Resume），只是不再拒绝 SETUP。

**⚠️ 该补丁是绕过症状、不是修根因**，且我**没有执行**（按转向指令：不改 loader、不刷机）。

### 5.3 建议的根因方向（未验证，供决策）
状态机与官方完全相同、却进了 SUSPENDED，说明**差异在"谁在上报 BusEventSuspend"或"谁没有上报 Resume"**：
1. **DWC3 侧**：`UsbfnDwc3Dxe` 相同，但 DTB / 时钟 / PHY 初始化时序可能不同（`PLL2 lock`、
   `UsbfnDwcHandleU2Enable`）。若 SOF 中断长期不到，DWC3 会报 suspend。
2. **CPU 占用**：jj1 的 `usb_wait` 每 16 圈派发事件、`usb_command_loop` 200ms 连接等待，
   如果 loader 主循环长期不调用 DWC3 事件泵（或长时间关中断），控制器会自行进 suspend。
   **→ 建议下一步：在 loader 里加"每轮必调 UsbConfigExitLPM / 派发 BusEventResume"的保底逻辑，
   或把 `usb_dispatch_events()` 的派发间隔从 16 圈降到 1 圈。**（属于 loader.c，本轮按指令未改）
3. **主机侧**：`/sys/.../power/control` 已是 `on`、`runtime_status=active`，host autosuspend 已关闭，
   **主机侧 autosuspend 不是主因**。

---

## 6. 结论汇总

| 项 | 结果 |
|---|---|
| jj1 事件派发修复 | ✅ **生效**（错误从 "not ready" → "SETUP not allowed in SUSPENDED"） |
| 内核日志 / panic 信息 | ❌ **未获得**（getvar/oem log 全部超时） |
| `UsbDevSmImpl.c` 源码 | ❌ 不存在于本树 |
| SUSPENDED 进入条件 | `EfiUsbMsgBusEventSuspend`（msg7），由 `UsbfnDwc3Dxe` 上报 |
| 错误打印位置 | `Dev_EventError` @ VA **0x3390**，调用点 **0x33bc/0x33c0** |
| 可配置 PCD | ❌ **无** |
| 官方 vs 我们 UsbDeviceDxe | ✅ **逐字节相同**（`267f404d…`） |
| 可行改动 | 仅二值补丁 `.data`@0x92d0（症状级，未执行） |

**needs_user：无新增硬件操作需求。** 但若要拉内核日志，USB 协议必须先通；
在此之前 `oem log` / `get_staged` 一律不可用。
