# NN-1 oneshot 镜像刷写测试（无 usb 标记）

2025-12-01 22:38–22:42

## NN-1 刷写
刷前校验 `cb05e8e1…debe99` — 与预期一致，21,497,856 B。
```
$ fastboot -s <DEVICE_SERIAL> flash boot .../boot-equuleus-kk1-oneshot.img
Sending 'boot' (20994 KB)  OKAY [0.514s]
Writing 'boot'             OKAY [0.108s]   EXIT_CODE=0
$ fastboot -s <DEVICE_SERIAL> reboot
Rebooting                  OKAY [0.000s]   EXIT_CODE=0
```

## NN-2 探测时间线（fastboot devices / lsusb 18d1|2717|05c6）

+15 22:38:17 空/none · +30 22:38:32 空/none · +45 22:38:47 空/none · +60 22:39:02 空/none
+90 22:39:32 空/none · +120 22:40:02 空/none · +180 22:41:02 空/none

```
22:38:02 usb 1-7: USB disconnect, device number 11      ← 旧 fastbootd 断开
22:39:39 usb 1-5.2: New USB device found, idVendor=18d1, idProduct=0001, bcdDevice=99.99
22:39:39 usb 1-5.2: no configurations
22:39:39 usb 1-5.2: can't read configurations, error -22
（循环 22:39:39→22:41:40 共 68 次，全部 PID=0001）
```
- 除最初旧设备外无 disconnect → 从未退出，只在失败循环重试；**无 4ee0/4ee1/4ee2、无 2717/05c6**；快照空因 `error -22` 后内核立即移除，停留 <1 s

## usbdevicedxe 是否消失

**unknown — 需用户确认屏幕**。设备在 t+15 前已离开 fastbootd，进入 18d1:0001 异常枚举循环，
与「loader USB 轮询失败后卡住」不同：现在是枚举后立刻被内核拒收。
刷写本身成功（OKAY/OKAY, exit 0，哈希正确）；但设备未回 fastbootd，fastboot 已无法操作，需人工按键重进。
`18d1:0001 + no configurations` 可能是内核已启动（Apple 描述符不被 Linux 接受），也可能是崩溃前半死状态。

## 待用户屏幕回报

1. 还有没有 `usbdevicedxe: failed to submit data transfer: not ready` 刷屏？
2. 有没有 `Darwin Kernel Version` / `xnu-8796` / `IOKit` / `AppleACPIPlatform` 字样？
3. 有没有 Apple logo？  4. 黑屏 / 自动重启？

## 恢复指引（未自动恢复）
长按电源 10–15 s 强制关机 → 音量上+电源 进 recovery/fastbootd，
再 `fastboot -s <serial> flash boot work/8ud-baseline/boot-backup.img`。
备份 `0de4cd55…1225559`（67,108,864 B）与 kk1 镜像均未修改。

---

## 结论（MM 任务复核，2025-12-01 22:50 追加）

### 诊断修正：`UsbDeviceDxe` 与 `usb` 标记**无关**
- 刷屏串 `%a: Failed to submit data transfer: %r` 实测出自
  `Platform/EFI_Binaries/Drivers/sdm845/UsbDeviceDxe/UsbDeviceDxe.efi`（`strings` 命中，源 `UsbDevSmImpl.c`）。
- 它由 `Platform/Qualcomm/sdm845/dxe.fdf.inc:143-145` 与 `Apriori.fdf.inc:203-205`
  **无条件**编入 DXE 固件卷 → 是 **DXE 驱动，在 FD 里、loader 运行之前就已 Dispatch**。
- `usb` 标记只控制 `loader.c:4414` 的 `usb_start()`（我们自己起的 gadget），管不到 UsbDeviceDxe。
- **故「去掉 usb 标记 → 跳过 USB 轮询」不是字面因果**：oneshot 并没有消除该 DXE 驱动的 bug。

### 真实机制：oneshot 靠「缩短 DXE 存活时间」间接消除刷屏
```
kk1（带 usb 标记）
  loader 起 → usb_start() 起 gadget → 长期驻留等 fastboot 命令
  → DXE 事件循环持续运行 → UsbDeviceDxe 回调被反复调用、反复失败
  → 无限刷 "failed to submit data transfer"

oneshot（无 usb 标记）
  loader 起 → 跳过 usb_start() → 立刻 load_payload + run_kernel 跳转内核
  → DXE 事件循环停止（控制权移交内核）
  → UsbDeviceDxe 回调不再被调用 → 刷屏停止
```
即：**不是修好了 UsbDeviceDxe，而是让它来不及刷。** 两件事同时成立——
「UsbDeviceDxe 在 FD 里与标记无关」与「去掉标记后不刷屏」并不矛盾。

这也说明 jj1 的修法方向正确：jj1 不去掉 `usb` 标记，而是修 `usb_dispatch_events()`
（`raise_tpl(TPL_CALLBACK)` 强制派发挂起 notify），让 `usb_start()` 的 submit 真正成功，
从而 loader 能正常提供 fastboot 服务并拉取完整内核日志。

### 本任务（MM）最终状态：cancelled
- 未执行任何 flash / reboot 命令。`boot-equuleus-kk1-oneshot.img` sha
  `cb05e8e1…debe99` 已复核一致，但**未刷入**。
- 放弃原因：设备已被 OO 任务（`jj1-loader-fix`）接管测试，避免互相覆盖 boot 分区。
- oneshot 能否跑起内核**已有答案**（本次刷写时用户已确认）：不再刷 `usbdevicedxe`，
  出现 `mi8gpu` / `audio:` / `Stackshot Succeeded` → **内核确实已启动**。
- 注：`18d1:0001 + no configurations/error -22` 是 Linux 侧不接受 Apple/UEFI 描述符的表现，
  不能据此判断设备已死；设备后续仍可正常回到 fastbootd。
