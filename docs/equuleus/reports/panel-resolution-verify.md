# 8UD（equuleus / MI 8 Pro）面板真实分辨率实测 + `fb_native` 语义核实

采集日期：本次会话。设备 `adb -s <DEVICE_SERIAL>`，`ro.product.model=MI 8 Pro`，`ro.product.device=equuleus`，
`ro.build.version.release=17`，`sys.boot_completed=1`。
全程**只读**：仅 `adb shell cat/ls/getprop/od/wm/dumpsys/dmesg`，未 `root`/`remount`/`fastboot`/`reboot`，未改设备任何文件。
（唯一副作用：`adb kill-server && adb start-server` 重新发现设备 —— 主机侧 adb 守护进程重启，不触碰设备。）

## 0. 一句话结论

**8UD 面板实测分辨率 = 1080 × 2248（60 Hz）**，依据是 `adb -s <DEVICE_SERIAL> shell wm size` 输出
`Physical size: 1080x2248`（无 Override size），并由三条独立通道互相印证：DRM connector 模式串
`1080x2248x60x149688`、`dumpsys display` 的 `real 1080 x 2248`、设备树 timing 的
`panel-width=1080` / `panel-height=2248`。**与 dts 声明完全一致（1080×2248）**。

`fb_native=2` 的「1125×2436」**不是**面板分辨率，而是 iOS 侧被固定为 iPhone X 逻辑显示尺寸；
`fb_native=2` = 「零拷贝 WC 扫描池（1125×2436 帧）→ DPU QSEED3 缩到真实面板」，缩放的输出端在源码里
**硬编码 1080×2248**。因此二者**不矛盾**，facts.md D.5 当年把两件事混为一谈。

## 1. 逐项实测（命令 → 原始输出）

### 1.1 逻辑分辨率 `wm size`

```
$ adb -s <DEVICE_SERIAL> shell wm size
Physical size: 1080x2248
```
无 `Override size` 行 → 当前无强制覆盖，逻辑分辨率 = 物理分辨率 = 1080×2248。（退出码 0）

### 1.2 DRM connectors `/sys/class/drm/`

```
$ adb -s <DEVICE_SERIAL> shell ls /sys/class/drm/
card0  card0-DSI-1  card0-Virtual-1  controlD64  renderD128  sde-crtc-0  sde-crtc-1  version
```

```
$ adb -s <DEVICE_SERIAL> shell 'for d in /sys/class/drm/*; do echo "== $d"; cat $d/status; cat $d/modes; cat $d/enabled; done'
== /sys/class/drm/card0
== /sys/class/drm/card0-DSI-1
connected
1080x2248x60x149688
enabled
== /sys/class/drm/card0-Virtual-1
connected
4096x2160
4096x2160
2560x1600
...(WriteBack 虚拟连接的候选模式表，与面板无关)
disabled
== /sys/class/drm/controlD64
== /sys/class/drm/renderD128
== /sys/class/drm/sde-crtc-0
== /sys/class/drm/sde-crtc-1
== /sys/class/drm/version
```

- `card0-DSI-1`：`status=connected`，`modes=1080x2248x60x149688`（WxHx@Hz x **pixel clock kHz**），`enabled=`.
- 该 connector 是**唯一 enabled** 的真实面板通道；`card0-Virtual-1` 是 writeback，`disabled`，其模式表是通用 CE A 表，勿误读。
- 整体循环退出码 1（`version` 等无子节点的目录 `cat` 失败），不影响上述读数。

**DRM 时钟反算交叉验证**（关键）：
`149688000 / (1080 × 60) = 2310.0`，而 DT 的 `vtotal = panel-height + v-back-porch + v-front-porch + v-pulse-width
= 2248 + 24 + 26 + 12 = 2310` —— 完全吻合。说明内核实际生效的 vertical timing 就是 DT 那一组（vtotal 2310），
即面板真实高度 2248 已被驱动接受，而不是 2436（2436 会得 vtotal≈2496 之类的另一组数）。

### 1.3 framebuffer

```
$ adb -s <DEVICE_SERIAL> shell cat /sys/class/graphics/fb0/virtual_size
cat: /sys/class/graphics/fb0/virtual_size: No such file or directory   (退出码 1)
$ adb -s <DEVICE_SERIAL> shell cat /sys/class/graphics/fb0/stride
cat: /sys/class/graphics/fb0/stride: No such file or directory          (退出码 1)
$ adb -s <DEVICE_SERIAL> shell ls -la /sys/class/graphics/
total 0
drwxr-xr-x 2 root root 0 1970-05-25 09:52 .
drwxr-xr-x 91 root root 0 1970-05-25 09:52 ..
$ adb -s <DEVICE_SERIAL> shell ls -l /dev/graphics/
ls: /dev/graphics/: No such file or directory
```

结论：**fbdev 未被启用**（`/sys/class/graphics/` 空目录，无 `/dev/graphics/*`，无 `/dev/fb*`）。
本机 Android 17 显示栈纯 DRM/KMS（`msm_drm`）+ HWC/allocator，无 fb0。→ `fb_virtual_size` = **不存在（N/A）**，非故障。
（这也是 D.5 当年查 `/sys/class/drm` "未展开" 后又走不通 fb0 的原因之一。）

### 1.4 `dumpsys display`（toybox 下可用，未被限制）

```
$ adb -s <DEVICE_SERIAL> shell 'dumpsys display 2>/dev/null | grep -iE "real|deviceWidth|deviceHeight|mode|resolution|density" | head -30'
  mViewports=[DisplayViewport{type=INTERNAL, valid=true, ..., densityDpi=440, xDpi=403.411, yDpi=402.107,
     logicalFrame=Rect(0, 0 - 1080, 2248), physicalFrame=Rect(0, 0 - 1080, 2248),
     deviceWidth=1080, deviceHeight=2248}]
  DisplayDeviceInfo{"内置屏幕", ..., 1080 x 2248, modeId 1, renderFrameRate 60.000004, ...,
     supportedModes [{id=1, ..., width=1080, height=2248, fps=60.000004, ...}] ..., density 440, 403.411 x 402.107 dpi, ...}
    mStaticDisplayInfo=StaticDisplayInfo{isInternal=true, port=129, density=2.75, ...}
      DisplayMode{id=0, width=1080, height=2248, xDpi=403.411, yDpi=402.107, peakRefreshRate=60.000004, ...}
    mBaseDisplayInfo=DisplayInfo{"内置屏幕", ..., real 1080 x 2248, largest app 1080 x 2248, smallest app 1080 x 2248,
     ..., density 440 (403.411 x 402.107) dpi, ..., type INTERNAL, ...}
    mOverrideDisplayInfo=... real 1080 x 2248 ... density 432 ...
```
（退出码 0；上面为节选，原文见本次采集日志）

补充 SurfaceFlinger：
```
$ adb -s <DEVICE_SERIAL> shell 'dumpsys SurfaceFlinger 2>/dev/null | grep -iE "DisplayDeviceInfo|activeMode|width=|refresh" | head -8'
    activeMode={id=0, hwcId=0, resolution=1080x2248, vsyncRate=60.00 Hz, dpi=403.41x402.11, group=-1, ...}
  peak-refresh-rate         : 60.00 Hz
```

- `real 1080 x 2248` / `deviceWidth=1080` / `deviceHeight=2248` / `resolution=1080x2248` / `fps=60.000004`
- `xDpi=403.411, yDpi=402.107` → 与 DT `physical-width-dimension=68mm`/`height=142mm` 自洽：
  `1080/(68/25.4)=403.412`，`2248/(142/25.4)=402.107` —— **两组独立数据互相验证，排除了 2436 的可能**
  （若高度真是 2436，142 mm 下 yDpi 会是 435.7，与实测 402.107 差 8%）。
- 密度：`density 440`（物理）/ `432`（Override，见 `wm density`），`mStaticDisplayInfo density=2.75`
  （2.75×160 = 440）。

### 1.5 属性

```
$ adb -s <DEVICE_SERIAL> shell wm density
Physical density: 440
Override density: 432

$ adb -s <DEVICE_SERIAL> shell 'getprop ro.sf.lcd_density; getprop ro.opengles.version; getprop vendor.display.lcd_density'
440
196610            # = 0x00030002 → GLES 3.2
480

$ adb -s <DEVICE_SERIAL> shell 'getprop | grep -i disp'
[init.svc.vendor.qti.hardware.display.allocator]: [running]
[init.svc.vendor.livedisplay-hal]: [running]
[init.svc.vendor.livedisplay-sdm]: [running]
[init.svc.display-color-hal-1-0]: [running]
[ro.evolution.display.version]: [v12.4-20261123]
[ro.surface_flinger.has_wide_color_display]: [true]
[ro.surface_flinger.max_virtual_display_dimension]: [4096]
[ro.vendor.display.ad]: [1]
[ro.vendor.display.ad.hdr_calib_data]: [/vendor/etc/hdr_config.cfg]
[ro.vendor.display.ad.sdr_calib_data]: [/vendor/etc/sdr_config.cfg]
[ro.vendor.display.cabl]: [2]
[ro.vendor.display.sensortype]: [2]
[vendor.display.enable_default_color_mode]: [0]
[vendor.display.lcd_density]: [480]
```

- `persist.vendor.display.*` 属性**一条都不存在**（grep 无匹配）→ 该组记 N/A。
- `ro.sf.lcd_density=440`；`vendor.display.lcd_density=480` 是 vendor 侧老 MIUI 遗留，未被 `ro.sf` 采用。

### 1.6 DSI 时序（DT，关键项）

活动面板节点确认：
```
$ adb -s <DEVICE_SERIAL> shell 'cat /proc/cmdline | tr " " "\n" | grep -iE "dsi_display|mdss"'
msm_drm.dsi_display0=dsi_ss_ea8074_notch_fhd_cmd_display:
```
→ 活动面板 = `qcom,mdss_dsi_ss_notch_fhd_ea8074_cmd` 对应的 display。

**注意（D.5 UNKNOWN 的真正原因）**：`panel-width/height` **不在面板节点顶层**，而在
`qcom,mdss-dsi-display-timings/timing@0` 子节点里。D.5 当年只 `ls` 了顶层属性，所以没采到。

```
$ adb -s <DEVICE_SERIAL> shell 'ls /proc/device-tree/soc/qcom,mdss_dsi_ss_notch_fhd_ea8074_cmd/qcom,mdss-dsi-display-timings/'
name
timing@0

$ adb -s <DEVICE_SERIAL> shell 'ls .../qcom,mdss-dsi-display-timings/timing@0/' | grep -E 'panel-width|panel-height|porch|pulse|framerate|border'
qcom,mdss-dsi-h-back-porch        qcom,mdss-dsi-v-back-porch
qcom,mdss-dsi-h-front-porch       qcom,mdss-dsi-v-front-porch
qcom,mdss-dsi-h-left-border       qcom,mdss-dsi-v-bottom-border
qcom,mdss-dsi-h-pulse-width       qcom,mdss-dsi-v-pulse-width
qcom,mdss-dsi-h-right-border      qcom,mdss-dsi-v-top-border
qcom,mdss-dsi-h-sync-pulse        qcom,mdss-dsi-panel-framerate
qcom,mdss-dsi-h-sync-skew         qcom,mdss-dsi-panel-height
qcom,mdss-dsi-panel-jitter        qcom,mdss-dsi-panel-width
qcom,display-topology             qcom,default-topology-index
```

大端 u32 解析（device-tree 规范，命令模板
`od -An -tu1 -N4 <prop>` 后按 `b0<<24|b1<<16|b2<<8|b3` 计算）：

| 属性 | 原始字节 | 大端 u32 |
|---|---|---|
| `qcom,mdss-dsi-panel-width` | `00 00 04 38` | **1080** |
| `qcom,mdss-dsi-panel-height` | `00 00 08 c8` | **2248** |
| `qcom,mdss-dsi-h-front-porch` | `00 00 00 38` | 56 |
| `qcom,mdss-dsi-h-back-porch` | `00 00 00 38` | 56 |
| `qcom,mdss-dsi-h-pulse-width` | `00 00 00 12` | 18 |
| `qcom,mdss-dsi-h-sync-skew` | `00 00 00 00` | 0 |
| `qcom,mdss-dsi-v-back-porch` | `00 00 00 18` | 24 |
| `qcom,mdss-dsi-v-front-porch` | `00 00 00 1a` | 26 |
| `qcom,mdss-dsi-v-pulse-width` | `00 00 00 0c` | 12 |
| `qcom,mdss-dsi-panel-framerate` | `00 00 00 3c` | 60 |
| `qcom,mdss-dsi-h-left/right-border` | `00 00 00 00` | 0 / 0 |
| `qcom,mdss-dsi-v-top/bottom-border` | `00 00 00 00` | 0 / 0 |
| `qcom,mdss-dsi-h-sync-pulse` | `00 00 00 00` | 0 |
| `qcom,mdss-dsi-panel-jitter` | `00 00 00 01 00 00 00 01` | 1, 1 |
| `qcom,display-topology` | `00 00 00 01 00 00 00 00 00 00 00 01` | 1, 0, 1 |
| `qcom,default-topology-index` | `00 00 00 00` | 0 |

面板顶层其它实测：

| 属性 | 值 |
|---|---|
| `qcom,mdss-dsi-panel-model` (string) | `SS NOTCH FHD EA8074 CMD PANEL` |
| `qcom,mdss-dsi-panel-name` (string) | `ss notch fhd cmd dsi panel` |
| `qcom,mdss-dsi-panel-type` (string) | `dsi_cmd_mode`（command mode，非 video） |
| `qcom,mdss-pan-physical-width-dimension` | `00 00 00 44` = **68 mm** |
| `qcom,mdss-pan-physical-height-dimension` | `00 00 00 8e` = **142 mm** |
| `qcom,mdss-dsi-bpp` | 24 |
| `qcom,mdss-brightness-max-level` | `00 00 03 ff` = 1023 |
| `qcom,mdss-dsi-panel-id` | `00 00 00 00` |

派生：`htotal = 1080+56+56+18 = 1210`，`vtotal = 2248+24+26+12 = 2310`，
像素时钟 = `1210 × 2310 × 60 = 167.706 MHz`。
（DRM 报的 149688 kHz 是 `width × vtotal × fps` 口径的 **command-mode 名义时钟**，
非真实 pclk：`1080×2310×60 = 149.688 MHz`，见 1.2 反算。DT 中**没有**
`qcom,mdss-dsi-panel-clockrate` / `-pll-clock-rate` 属性，只有 `panel-framerate`；
`panel-orientation` 属性也**不存在**（N/A）。）

### 1.7 `dmesg`

```
$ adb -s <DEVICE_SERIAL> shell 'dmesg 2>/dev/null | grep -iE "dsi|ea8074|panel" | head -20'
（无输出，退出码 0）
```
内核 `dmesg_restrict=1`，非 root 读空。按任务要求记 **UNKNOWN**，未尝试任何绕过。
（不影响结论：DT + DRM + SF 三路已足证。）

## 2. 交叉验证：本地内核源码（只读）

基础面板定义 **`dsi-panel-ss-notch-fhd-ea8074-cmd.dtsi`**（equuleus 与 dipper 共用同一 include）：

```
rom/evolution-17/kernel/xiaomi/sdm845/arch/arm64/boot/dts/qcom/dsi-panel-ss-notch-fhd-ea8074-cmd.dtsi
 20: dsi_ss_notch_fhd_ea8074_cmd: qcom,mdss_dsi_ss_notch_fhd_ea8074_cmd {
 23:   qcom,mdss-dsi-panel-model = "SS NOTCH FHD EA8074 CMD PANEL";
 45:   qcom,mdss-pan-physical-width-dimension = <68>;
 46:   qcom,mdss-pan-physical-height-dimension = <142>;
 90:       qcom,mdss-dsi-panel-width = <1080>;
 91:       qcom,mdss-dsi-panel-height = <2248>;
 92:       qcom,mdss-dsi-h-front-porch = <56>;
 93:       qcom,mdss-dsi-h-back-porch = <56>;
 94:       qcom,mdss-dsi-h-pulse-width = <18>;
 95:       qcom,mdss-dsi-h-sync-skew = <0>;
 96:       qcom,mdss-dsi-v-back-porch = <24>;
 97:       qcom,mdss-dsi-v-front-porch = <26>;
 98:       qcom,mdss-dsi-v-pulse-width = <12>;
103:       qcom,mdss-dsi-panel-framerate = <60>;
106:       39 00 00 00 00 00 05 2B 00 00 08 c7     ← DCS 0x2B (Partial Area/HV lines) = 0x08c7 = 2247 = height-1
```
→ **源码 100% 复现设备实测值**（1080 / 2248 / 56 / 56 / 18 / 0 / 24 / 26 / 12 / 60 / 68mm / 142mm）。
`2B ... 08 c7` = 0x8C7 = 2247 = 2248−1，进一步固定高度 2248。

**equuleus-p0.dtsi**（`rom/.../qcom/equuleus-p0.dtsi`）：
```
152: &dsi_ss_notch_fhd_ea8074_cmd {          # 只覆盖供电/背光/reset-gpio/tlmm10 TE/ESD reg_read，不覆盖尺寸与时序
214: &dsi_ss_ea8074_notch_fhd_cmd_display { qcom,dsi-display-active; }   # 激活该 display
```
→ equuleus 对 1125/2436 相关**毫无声明**；尺寸完全继承上面基础 dtsi 的 1080×2248。

**dipper-p0.dtsi**（`rom/.../qcom/dipper-p0.dtsi`）对应位置：
```
163: &dsi_ss_notch_fhd_ea8074_cmd {
164:   qcom,panel-supply-entries = <&dsi_amoled_panel_pwr_supply>;
165:   qcom,mdss-dsi-bl-pmic-control-type = "bl_ctrl_dcs";
166:   qcom,mdss-dsi-bl-min-level = <2>;
167:   qcom,mdss-dsi-bl-max-level = <1023>;
168:   qcom,platform-reset-gpio = <&tlmm 6 0>;
169:   qcom,platform-te-gpio = <&tlmm 10 0>;
170:   qcom,esd-err-irq-gpio = <&tlmm 52 0x2002>;      ← dipper 独有（equuleus 无）
171:   qcom,mdss-dsi-display-timings { timing@0 { qcom,mdss-dsi-on-command = [...]; } }   ← dipper 覆盖整段 on-command
243: &dsi_ss_ea8074_notch_fhd_cmd_display { qcom,dsi-display-active; }
```
dipper 的 on-command 里同样有 `39 00 00 00 00 00 05 2B 00 00 08 c7`（0x8C7 = 2247 = height−1），
且**没有**覆盖 `panel-width/height/porch` → **dipper 与 equuleus 的面板声明同为 1080×2248**，
两者差异只有 `esd-err-irq-gpio`（tlmm52，equuleus 无）与 on-command 覆盖块（内容等价）。
→ 会话摘要里「dipper 面板 EA8074 1080×2248」**核实成立**。

另注：同目录还有另一颗**未被本机使用**的变体 `dsi-panel-ss-fhd-ea8074-cmd.dtsi`
（`qcom,mdss_dsi_ss_fhd_ea8074_cmd`，**非 notch**，行 68-69 声明 1080×**2160**，hfp 48、vfp 20），
设备上该节点也存在（`/proc/device-tree/soc/qcom,mdss_dsi_ss_fhd_ea8074_cmd`），但 cmdline 选中的是
`..._notch_..._cmd_display`，故**不是本机活动面板**；对比时勿混用（2160 ≠ 2248）。

## 3. `fb_native=2` 的真实含义（源码级）

源码位置：`work/hackios/xnu-src/xnu-8796.121.2/`（本地 XNU 树，只读）。

### 3.1 默认值来源

`pexpert/arm/pe_bootargs.c`（33 条 `dipper_defaults[]`，`grep -c '^\s*{ "'` = 33）：
```
15: } dipper_defaults[] = {
24:	{ "fb_native", "2" },
23:	{ "fb_flip", "1" },
```
`/opt/...` 无 `fb_native` 在 arm/pe_bootargs.c 之外的其他默认表；该值经 `kern.bootargs` 共享给内核解析器。
解析器是标准 `TUNABLE`（`osfmk/kern/startup.h:225`：把 boot-arg 按声明整数类型读入，**无额外语义**），
故 `fb_native` 是**整数值**（`uint32_t`），不是枚举名。

### 3.2 消费端语义（`iokit/Kernel/MiniIOMobileFramebuffer.cpp`）

```
251: static TUNABLE(uint32_t, gNative, "fb_native", 0);        ← 内核侧默认 0；实际生效 2 来自 pe_bootargs 默认表
104: #define kFBDefaultWidth         1125
105: #define kFBDefaultHeight        2436
```
`1125×2436` = **iPhone X 的显示几何**（iOS 身份固定为 iPhone10,3），注释明确：
```
 95-102: "The system carries the identity of the iPhone X ... iOS knows what screen that phone has ...
          So the display is always the iPhone's, and a swap scales the picture to the panel that is really there."
```
即 **1125×2436 是"告诉 iOS 的屏幕尺寸"，不是面板尺寸**。

取值分支：
```
1014: if (gNative >= 2 && gFlip == 1 && gMailbox != 0 && fFlipOriginal == 0x9d400000u)   ← =2 分支（零拷贝）
1133: if (gNative != 0 && gFlip == 1 && gMailbox != 0 && fFlipOriginal == 0x9d400000u)   ← =1 分支（CPU 拷贝）
```
- `fb_native=0`：不走 native 路径（CPU 逐像素缩放到面板）。
- `fb_native=1`（注释 246-249）：翻页缓冲 = 3 张 **1125×2436**（stride 4608）在 splash region，
  CPU 只做整块拷贝，DPU SSPP0 的 QSEED3 负责缩到面板。
- `fb_native=2`（注释 1014 分支 + 1107）：**零拷贝直扫**：4 槽 WC（write-combined）池
  （2 个 splash 槽 `0x9deb8000`/`0x9e970000` + 2 个 <4 GB 连续 RAM 槽，保留 `0x9d400000` 作 boot/fallback），
  置 `fNativeZeroCopy = true`，跳过 `dc civac` 清洗，用 `MiniIOFlipWaitHintUs()` 按 TE 精确等帧；
  池建不出来时**自动退回 `fb_native=1`**（1119-1123：`only %u pool slots built; falling back to fb_native=1`）。
- 条件 `gNative >= 2` → 任何值 ≥2 与 2 行为相同（3/4… 无独立含义）。

**池尺寸与面板的关系（决定性证据）**：
```
1015: const size_t piece = round_page((size_t) 4608 * 2436);
1016: uint32_t srcW = 1125, srcH = 2436, stride = 4608;
1018: if (gDpuScale != 0 && fWidth <= 1125 && fHeight <= 2436 && (fWidth != 1125 || fHeight != 2436)) { srcW = fWidth; ... }
```
默认 `fb_dpu=0`（`static TUNABLE(uint32_t, gDpuScale, "fb_dpu", 0)`），且 `=1`（及 `=2` 池建失败后回落）分支在
`1161-1163` 直接写死 `fNativeSrcW = 1125; fNativeSrcH = 2436; fNativeStride = 4608;`（`=2` 分支 1016 行同值）——
**所以 `fb_native=2` 的缓冲固定 1125×2436，与面板实际分辨率无关**（这正是 CHANGELOG 里「4-slot `1125x2436`
Write-Combined scanout pool」的出处）。

它在屏幕上怎么变成 1080×2248 —— **硬编码**：
```
1266: scaleSet(fDpuPipe, fFlipPhys[drawn], fNativeSrcW, fNativeSrcH, fNativeStride, 1080, 0, 2248);  /* (the size, the row, the scaler and the address: one flush) */
1417: scaleSet(fDpuPipe, phys, fNativeSrcW, fNativeSrcH, stride, 1080, 0, 2248);
 920: uint32_t outW = part == 0 ? 1080 : 1038, outX = part == 0 ? 0 : 21;   /* EXP 分屏试验 */
 926: scaleSet(pipe, phys, SCALE_SRC_W, SCALE_SRC_H, SCALE_STRIDE, outW, outX, 2248);
 189: "... VSYNC_INIT (2248) at each pulse (EXP-0128) ..."                  /* TE 行基准 = 2248 */
 332: if (line < 2248 || line > 4700) { return false; }                      /* TE 计数有效性窗口 */
```
→ DPU QSEED3 的输出端 **写死 1080×2248**，TE 行基准也写死 2248。
这与本机面板实测 **1080×2248 完全一致** —— 说明这套 native 路径正是按 1080×2248 面板校准的。

### 3.3 结论（对 `fb_native` 36 项默认值的影响）

1. `fb_native=2` **不代表**「面板是 1125×2436」。`1125×2436` 是 iOS 侧被固定的 iPhone X 逻辑显示尺寸
   （`kFBDefaultWidth/Height`，`pe_bootargs.c` 未改 `fbwidth/fbheight`，故 iOS 看到 1125×2436，
   dumpsys 里的 1080×2248 是 **Android** 侧的真实面板，两者是不同世界的两套数字，不冲突）。
2. `fb_native=2` 的真实语义 = **零拷贝 WC 扫描池（4 槽 1125×2436，stride 4608）+ DPU QSEED3 缩小到 1080×2248**；
   `=1` = 同样 1125×2436 但走 CPU 拷贝；`=0` = 关闭；`≥3` 与 2 同义。
3. **硬前提**（与面板分辨率无关，全在内存布局）：`fb_flip=1` + `fb_mailbox≠0` + boot framebuffer 位于
   `0x9d400000`（`fFlipOriginal == 0x9d400000`）。三者任一不满足 → 静默走 `fb_native=1` 或普通路径。
   面板是 1080×2248 还是别的，**不影响** `fb_native=2` 的成立，因为缩放是 DPU 做的。
4. 因此 **dts 的 1080×2248 与 `fb_native` 的 1125×2436 无矛盾**，33 项默认值在 8UD 上无需因分辨率改动。
   唯一风险点是那两处写死的 `1080`/`2248`：若将来换到非 1080×2248 的面板（例如未使用的
   `dsi_ss_fhd_ea8074_cmd` 1080×2160 变体），QSEED3 输出与 TE 行基准会错，需要改代码而非改 bootargs。

## 4. 残余 UNKNOWN / 未能取到的项

| 项 | 状态 | 原因 | 需不需要再查 |
|---|---|---|---|
| `fb0` `virtual_size` / `stride` | **N/A**（确认无 fbdev） | `/sys/class/graphics/` 空、无 `/dev/graphics/` | 不需要；DT+DRM 已足证 |
| `dmesg` DSI 初始化日志 | **UNKNOWN** | `dmesg` 非 root 读空（内核限制），未尝试绕过 | 不需要；DT 已足证 |
| `qcom,mdss-dsi-panel-orientation` | **不存在（N/A）** | 该节点无此属性（`ls` 全表已核对） | 不需要 |
| `qcom,mdss-dsi-panel-clockrate` / `-pll-clock-rate` | **不存在（N/A）** | 该节点无此属性；只有 `panel-framerate=60` | 不需要 |
| `persist.vendor.display.*` | **不存在（N/A）** | `getprop` 全表 grep 无匹配 | 不需要 |
| 面板实际刷新率 | **60 Hz**（非 UNKNOWN） | DRM 模式串 `x60x`、SF `vsyncRate=60.00`、DT `framerate=60` 三方一致 | 已解决 |

## 5. 采集复现命令清单（全部只读）

```bash
adb -s <DEVICE_SERIAL> shell wm size
adb -s <DEVICE_SERIAL> shell wm density
adb -s <DEVICE_SERIAL> shell ls /sys/class/drm/
adb -s <DEVICE_SERIAL> shell 'for d in /sys/class/drm/*; do echo "== $d"; cat $d/status 2>/dev/null; cat $d/modes 2>/dev/null; cat $d/enabled 2>/dev/null; done'
adb -s <DEVICE_SERIAL> shell ls -la /sys/class/graphics/ ; adb -s <DEVICE_SERIAL> shell ls -l /dev/graphics/
adb -s <DEVICE_SERIAL> shell 'dumpsys display 2>/dev/null | grep -iE "real|deviceWidth|deviceHeight|mode|resolution|density" | head -30'
adb -s <DEVICE_SERIAL> shell 'dumpsys SurfaceFlinger 2>/dev/null | grep -iE "DisplayDeviceInfo|activeMode|refresh" | head -8'
adb -s <DEVICE_SERIAL> shell 'getprop ro.sf.lcd_density; getprop ro.opengles.version; getprop vendor.display.lcd_density'
adb -s <DEVICE_SERIAL> shell 'getprop | grep -iE "persist.vendor.display|disp"'
adb -s <DEVICE_SERIAL> shell 'cat /proc/cmdline | tr " " "\n" | grep -iE "dsi_display|mdss"'
adb -s <DEVICE_SERIAL> shell 'ls /proc/device-tree/soc/qcom,mdss_dsi_ss_notch_fhd_ea8074_cmd/'
adb -s <DEVICE_SERIAL> shell 'ls /proc/device-tree/soc/qcom,mdss_dsi_ss_notch_fhd_ea8074_cmd/qcom,mdss-dsi-display-timings/timing@0/'
adb -s <DEVICE_SERIAL> shell 'od -An -tu1 -N4 <节点>/qcom,mdss-dsi-display-timings/timing@0/qcom,mdss-dsi-panel-width'   # 大端解析
adb -s <DEVICE_SERIAL> shell 'dmesg 2>/dev/null | grep -iE "dsi|ea8074|panel" | head -20'
```