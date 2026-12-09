# MILESTONE：XNU 内核在 Xiaomi Mi 8 UD (equuleus) 上成功启动

- 日期：2026-12-01 22:26（本地时间）
- 设备：Xiaomi Mi 8 Pro / `equuleus` / serial `<DEVICE_SERIAL>`（SDM845，A-only）
- 结论：**XNU 内核（iOS 16.5 / xnu-8796.121.2）在真机上启动，屏幕输出白字黑底内核日志**
- 用户确认：屏幕出现白字黑底滚动日志（用户现场目视确认）
- 本文所有时间戳出自 `journalctl -k`（主机内核 USB 日志）与当轮 `fastboot devices` 实测，非推测

---

## A. 达成的目标

xnu-8796.121.2（ARM64，BCM2837 目标）经「abl → BootShim → SDM845_UEFI.fd → XnuLoaderDxe →
loader.efi → XNUP payload → 内核」这条链在 equuleus 上跑起来，并把内核日志输出到屏幕。
这是本项目第一次越过 UEFI 层、真正进入内核执行。

---

## B. 两个决定性修复（按发现顺序）

### 修复 1：工具链 —— clang/lld → gcc 9 + GNU ld 2.34

```
症状：flash 成功但卡小米 logo，USB 零枚举（6 次尝试全灭，lsusb 无任何 18d1 设备）
根因：为让 clang 22 编过 2022 年的 edk2，打了 2 处 BaseTools 补丁，其中 GenFw
      跳过 r_info==0 的占位重定位；lld 产出大量伪重定位（GNU ld 为 0）
      → FD 内数据段引用未修正 → DXE 跳野指针 → USB 控制器初始化不了
修复：Docker + Ubuntu 20.04 + gcc 9 + GNU ld 2.34，补丁全部回滚
验证：r_info==0 由 40,872 → 0（见 dd1-gcc5-build.md:132），UEFI 随即启动成功
```

### 修复 2：XNUP payload —— 空容器 → 25.26 MiB 完整 payload

```
症状：xnuloader 枚举成功，但 getvar / get_staged 全部 120 秒满额超时
根因：XNUP 容器只有 72 B 头 + "usb" 标记，无任何 payload
      → parse_payload() magic 通过，have_payload=1
      → 但 pi.kernel == NULL → run_kernel() 打印 "no kernel in payload" 后返回
      → platform_dipper 的 no_log_write=1 → 落入 "-- held --" 死循环
      → 永不启动 fastboot server（所以是满额超时，而非拒绝）
修复：mkpayload.py 生成完整 payload（loader.efi + kernel + ramdisk + cmdline + usb）
验证：loader 起来后 ~54 秒关闭 USB gadget，跳转内核，屏幕出现内核日志
```

---

## C. 最终生效的镜像

```
work/runs/kk1-payload-embedded/boot-equuleus-kk1.img
21,497,856 B
sha256 b2e0a798b751831c39e37dfd91f1fb3a7746c6f523c2d994446fe6fda0a76f5e

结构：gzip(192 B BootShim + 7,340,032 B GCC5 FD + XNUP 26,488,984 B) + 494,189 B DTB
  解压后 kernel section = 33,829,208 B；尾部 494,189 B = 官方 equuleus DTB
  (sha 54dac879…，与官方 boot-equuleus.img 一致，verify_kk1.py 校验 PASS)

boot header（与官方 2301.1 逐字段一致）：
  page_size 2048 / kernel_addr 0x10000000 / ramdisk_addr 0x10000000
  tags_addr 0x10000000 / offsets 全 0 / cmdline 空 / ramdisk_size 1 B / header_version 1

XNUP 条目（实测解析）：
  loader.efi   72,704 B      (== work/hackios/xnuloader/loader.efi)
  kernel       15,713,184 B  (== mach.development.bcm2837, MH_MAGIC_64)
  ramdisk      10,702,848 B  (== work/hackios/userland/root.apfs)
  cmdline      71 B          (NUL 结尾)
  usb          2 B           ("1\0"，驻留标记 → loader 起 fastboot server)

payload.bin sha256 a67b3fe69d2aa9830f0fabb2b676aa8d3c05d54c8a83363910de5d09ecbb8d23
XNUP      sha256 32eb2dd14a5f30d85ab0402be52fe0286340530c647477f2a7c26e6613b833dc
FD        sha256 331555d2d3f7e4361dd8d4a4ef07cce021251eaa1bc3f5f985019a2188e38d19
cmdline: bootcpu=7 cpus=7 ufs=2 root_apfs=ufs_darwin wifi_mac=00:11:22:33:44:55
```

`verify_kk1.py` 全项 PASS（27 项），含「XNUP has payload（非旧 72 B 头）」「kernel is MH_MAGIC_64」
「appended DTB == 官方」「payload fits PAYLOAD_MAX_SIZE」。

---

## D. 完整启动链（本次实测通过）

```
abl（fastbootd 下 flash boot）
  → BootShim (192 B)
  → SDM845_UEFI.fd (GCC5 + GNU ld，7 MB)
  → UEFI DXE 初始化（USB 可用，18d1:d00d 枚举）        t+0:12
  → XnuLoaderDxe → loader.efi（gadget 改名 xnuloader）  t+1:07
  → 读 XNUP payload（已在内存）
  → 关闭 USB gadget（主动 disconnect）                  t+2:01
  → 跳转 XNU 内核（USB 控制器被内核接管）
  → 内核日志输出到屏幕 ✅（用户目视确认）
```

---

## E. 时间线证据（journalctl -k，实测原文）

```
22:25:53  usb 1-7: USB disconnect, device number 120        ← fastbootd 退出（reboot）
22:26:04  usb 1-7: new high-speed USB device number 121
22:26:05  idVendor=18d1, idProduct=d00d, bcdDevice= 1.00
22:26:05  Product: xnuloader / Manufacturer: XNU / SerialNumber: xnuloader
22:26:59  usb 1-7: USB disconnect, device number 121        ← loader 关闭 gadget，跳转内核
22:26:59  usb 1-7: new high-speed USB device number 125
22:26:59  usb 1-7: device descriptor read/64, error -71
22:27:00  usb 1-7: new high-speed USB device number 126
22:27:07  usb 1-7: new high-speed USB device number 127
22:27:07  usb 1-7: device descriptor read/64, error -71
22:27:08  usb 1-7: new high-speed USB device number 9
22:27:14  usb 1-7: device descriptor read/64, error -110     ← 之后彻底静默
```

`fastboot devices` 侧同步观测：22:26:25 / 22:26:40 / 22:26:55 三次均为 `xnuloader fastboot`；
22:27:25 起 `fastboot devices` 与 `lsusb` 全空。

**判读**：`18d1:d00d` 主动 disconnect → 后续 -71/-110 是主机侧对已消失设备的重试。
USB 主动断开是 loader 正常移交控制权给内核的标志，与修复 1 之前「USB 一直在但永不响应」
形成鲜明对比，也与修复 2 之前「枚举后 120 s 满额超时」截然不同。

---

## F. 已排除的错误假设（供后人避免重走）

1. ❌ DTB 内容（官方 equuleus 镜像用的也是 dipper 副本，照样能跑）
2. ❌ DTB 份数（1 份 / 18 份都试过）
3. ❌ page_size / kernel_addr / cmdline（b1 与官方逐字节一致仍失败）
4. ❌ USB 驱动缺失（83 个 FFS GUID 与官方全同）
5. ❌ abl / 分区 / flash 流程（官方镜像同路径能跑）
6. ❌ `gBS->Stall` 阻塞轮询（现象对，归因错 —— 真因是 payload 空）
7. ❌ fastboot 客户端版本 / 超时设置（120 秒满额超时是 loader 根本没起 server）
8. ❌ `no_log_write=1` 本身（是症状放大器的表现，不是独立根因）

---

## G. 下一步待办

- 等内核日志走完，看是否到达 launchd / SpringBoard（需用户回报屏幕最终停在哪一步）
- 若 panic：抓屏幕滚动内容（USB 已被内核接管，`oem log` 不可用）→ 考虑串口或
  在 loader 侧加内核日志转存
- `darwin.img` 已在 `sda22`（24.00 GiB 分区，8.36 GB 镜像，sha 已验证）
- 硬件适配：音频 / 触摸 / GPU（见 `loader-dipper-string-analysis.md`、`diff-vs-dipper.md`）
- `a630_zap.mdt` 与 dipper 声明 SHA 不同（已验证无害，见 `zap-mdt-analysis.md`）

---

## H. 回退方式（本次未执行，设备保留在内核状态供继续测试）

```
长按电源键 → 音量上 + 电源 进 recovery
fastboot flash boot work/8ud-baseline/boot-backup.img   # 67,108,864 B，0de4cd55…1225559
```
