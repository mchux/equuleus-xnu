# QQ-1：dipper-xnu 对 USB 问题的实际处理方式（主机只读核查）

- 日期：2026-12-01
- 范围：**只读**。全程未调用 `adb` / `fastboot`，未修改任何源码或既有报告。
- 设备状态：equuleus（`<DEVICE_SERIAL>`）停在 jj1 状态（卡 WoA logo），本任务不触碰。

## 0. 仓库定位（重要更正）

| 任务给的路径 | 实际内容 |
|---|---|
| `<WORKSPACE>/tmp/pi-github-repos/runtime-tUh3Gc/` | **不存在** |
| `tmp/pi-github-repos/runtime-TjK2NT/cabd071a…/` | **不是** dipper-xnu：`git remote -v` = `https://github.com/oosexgang/hackios-xnu-kernel.git`（上游 HackiOS） |
| `<WORKSPACE>`（工作区根） | **就是** dipper-xnu：`git remote -v` = `https://github.com/youzjuzi/dipper-xnu.git`，`git log -1` = `5fcd752 docs(readme): simplify recent updates summary and point to changelog` |

⇒ 主证据取自 **工作区根 = dipper-xnu（HEAD 5fcd752）** 的 `docs/` `tools/` `patches/`，以及其 `work/hackios/` 展开树（`loader.c` 4447 行、`mkpayload.py`、`xl`）。
上游 HackiOS 那份仅用作对照（`no_log_write` 在它里面**不存在**，见 Q4）。

---

## Q1. dipper 的 boot 镜像是怎么做出来的

### 1.1 结论速览

| 问题 | 答案 |
|---|---|
| `boot-dipper.img` 内嵌 payload 带不带 `usb` 标记 | **带**（且是 72 B 的「只有 usb、没有 kernel」容器） |
| `build-payload.py` 生成的 `payload.bin` 带不带 `usb` | **不带** |
| dipper 日常启动是「一次 boot 直接跑内核」还是「boot 后 stage payload」 | **boot 后 stage payload**（两段式，日常就这么跑） |
| 日常启动是否需要 USB | **需要** |

### 1.2 证据

**(a) `tools/build/build-loader-uefi.sh:17-20`** —— boot 镜像里那份 payload 用 `--usb` 生成，**只有 usb、没有 kernel**：

```
17  # The loader starts its USB service only when the BootShim-provided XNUP
18  # container includes a usb entry. A bare UEFI image cannot accept stage/run.
19  python3 "$W/hackios/xnuloader/mkpayload.py" --usb -o "$W/packages/xnuloader-usb.bin"
20  export XNU_PAYLOAD="$W/packages/xnuloader-usb.bin"
```

实测该文件：`work/packages/xnuloader-usb.bin` = **72 B**，条目 `[('usb', 2)]`。
`docs/build/BUILD.md:131`：

> This compiles `xnuloader`, packages a `usb`-capable XNUP container into `XNU_PAYLOAD`, embeds it into BootShim/UEFI, and runs the upstream `dipper` UEFI build

`docs/build/BUILD.md:140`：

> Note that `boot-dipper.img` does not yet contain the XNU kernel or userspace volumes.

**(b) `tools/build/build-payload.py:165-167`** —— 真正带内核的 payload **不带 `--usb`**（`git show HEAD:` 同）：

```
165  subprocess.run(['python3', str(k / 'xnuloader/mkpayload.py'), '-o', str(out / 'payload.bin'),
166                  'kernel=' + str(out / 'kernel.macho'), 'ramdisk=' + str(out / 'root.apfs'),
167                  '--cmdline', cmdline], check=True)
```

**(c) 两段式启动流程，`docs/install/STARTUP.md:153-176`**（章节标题即 `## 3. Temporary RAM Boot`）：

```
153  ## 3. Temporary RAM Boot
155  Daily iOS boots do not reflash or enter TWRP. From vendor bootloader fastboot (BOOT_SERIAL, **not** TWRP ADB)...
163  fastboot -s "$BOOT_SERIAL" boot "$CANDIDATE/boot-dipper.img"
166  Wait for `xnuloader` to re-enumerate over USB (ensure no other phones are connected):
169  fastboot devices
170  fastboot -s xnuloader getvar product
172  fastboot -s xnuloader oem ramdisk
173  fastboot -s xnuloader stage "$CANDIDATE/flashboot.apfs"
174  fastboot -s xnuloader stage "$CANDIDATE/payload.bin"
175  fastboot -s xnuloader oem run
```

`docs/install/INSTALL.md:17`：

> | Every boot | Load UEFI temporarily via `fastboot boot`, stage ramdisk + kernel payload | Writes to RAM; reads system volume from `darwin` |

`docs/install/DEVICE_PREPARATION.md:109`：

> | Daily iOS RAM boot | Vendor `fastboot boot boot-dipper.img` -> `xnuloader` | No ([Startup Guide](STARTUP.md)) |

**结论**：dipper 的「一次 boot 直接跑内核」路径**没有被使用**。`boot-dipper.img` 只负责把 loader 送进 RAM 并让它进入 USB 常驻模式；内核/ramdisk 全靠 `stage` 上传，`oem run` 触发。因此 **dipper 日常启动 100% 依赖 USB 通道**。

> 注：`boot-dipper.img` 里那个 72 B `usb` 容器在 `oem run` 前会被 `stage` 覆盖到 `PAYLOAD_BASE`（`loader.c:3835-3860` 的 `download:` 分支写 `PAYLOAD_BASE`），所以「镜像内 payload 有 usb」与「stage 的 payload 无 usb」两件事同时成立、互不冲突：`usb_mode` 只在 `usb_start()` 之前解析一次（`loader.c:4401/4414`），之后 `oem run` 直接调 `run_kernel()`（`loader.c:3912-3928`），不再看 `usb_mode`。

---

## Q2. `loader.c` 里 `usb_mode` 的默认值

### 2.1 结论

| 问题 | 答案 |
|---|---|
| `usb_mode` 从哪读 | **只**从 XNUP payload 的 `usb` 条目。**不**来自 cmdline，**不**来自编译期宏 |
| 不设 `usb` 条目时默认行为 | `0`（`memset` 清零），loader 走 one-shot：`run_kernel()` 后按 `no_log_write` 决定 reboot 还是 hold |
| `usb_start()` 失败时 | `usb_start()` 返回 `0` → `if` 不成立 → **继续往下走 one-shot 的 `run_kernel()`**，内核照跑 |

### 2.2 证据（`work/hackios/xnuloader/loader.c`）

字段声明，`loader.c:2582`：

```c
2574  struct payload_info {
...
2582  	int usb_mode;
```

默认值来自 `parse_payload()` 入口的 `memset`，`loader.c:2601-2607`：

```c
2601  static int
2602  parse_payload(struct payload_info *pi, int verbose)
2603  {
2604  	struct payload_header *ph = (struct payload_header *)PAYLOAD_BASE;
2606  	memset(pi, 0, sizeof(*pi));          /* ← usb_mode 的默认值 0 就在这里 */
2607  	pi->cmdline = "";
```

唯一的赋值点，`loader.c:2635-2636`：

```c
2635  		} else if (str_eq(e->name, "usb")) {
2636  			pi->usb_mode = 1;                         /* stay in the loader and take commands over USB */
```

`parse_payload()` 认的条目全集（`loader.c:2622-2641`）：`ramdisk` `kernel` `cmdline` `physbase` `rdres` `checkpoint` `usb` `timerprobe` `idprobe`。
全文件 `usb_mode` 仅 3 处：`2582`（声明）、`2636`（置 1）、`4414`（消费）——**没有**第二来源。

`work/hackios/xnuloader/mkpayload.py:17` 与 `:41-42`：

```
17  ap.add_argument('--usb', action='store_true', help='make the loader stay resident and take commands over USB')
41  if args.usb:
42      add('usb', b'1\0')
```

`loader.c:4414-4417`（任务指定的 4414 附近，完整上下文 4395-4446）：

```c
4395  	log_write_disabled = PLAT->no_log_write;
4396  	print("platform %s\n", PLAT->name);
4398  	install_exception_hook();
4399  	wdt_arm();
4401  	int have_payload = parse_payload(&pi, 0);
4402  	if (have_payload && pi.timer_probe) { ... }
4411  	if (have_payload && pi.id_probe) { ... }
4414  	if (have_payload && pi.usb_mode && usb_start()) {
4415  		flush_log();
4416  		usb_command_loop();                  /* 常驻：永不返回 */
4417  	}
4419  	if (!have_payload && PLAT->no_log_write) {
4424  		for (uint64_t n = 0;; n++) {         /* 无 payload 且 no_log_write：alive 死循环 */
4426  			print("alive %d s\n", n * 5);
4429  		}
4430  	}
4432  	/* One-shot mode: run the kernel that came with the image, then reset. */
4433  	if (have_payload) {
4434  		run_kernel(0, 0);
4435  		if (PLAT->no_log_write) {
4440  			print("\n-- held: long-press the power key to reset the phone --\n");
4441  			for (;;) { }
4443  		}
4444  	}
4445  	reboot();
```

`usb_start()` 的失败返回，`loader.c:3605-3617`：

```c
3605  	efi_status s = USB->start_ex(&set);
3606  	if (EFI_ERROR(s)) {
3607  		print("usb: start failed %x\n", s);
3608  		return 0;
3609  	}
3610  	if (EFI_ERROR(USB->allocate_transfer_buffer(...))) {
3612  		print("usb: no transfer buffers\n");
3613  		return 0;
3614  	}
3615  	print("usb: started\n");
3616  	return 1;
```

⇒ **去掉 `usb` 条目 = 完全跳过 `usb_start()`**，这是唯一的「跳过 USB」开关，没有第二个（无宏、无 cmdline、无 NVRAM）。

---

## Q3. dipper 文档里对 USB 的说明

### 3.1 `STARTUP.md` 的 `xl enter` / `oem ramdisk` / `stage` 是日常必需还是调试用？

**日常必需**。`docs/install/STARTUP.md:153-155` 原话就是 "Daily iOS boots do not reflash or enter TWRP"，随后整段 157-176 就是日常流程；`docs/install/EXISTING_INSTALL.md:37` 也把「Section 4 Temporary Boot and Log Capture」指回同一流程：

```
37  Check `sha256sum -c SHA256SUMS` inside the candidate directory, then boot via RAM per
    [Temporary RAM Boot](STARTUP.md#3-temporary-ram-boot) and pull logs from `xnuloader`:
```

`docs/install/STARTUP.md:182`（日志段开头）：

> `boot` screen, `xnuloader`, and `fastboot OKAY` only prove their respective stages—verify the actual screen, touch, kernel mounts, and logs. When `xnuloader` responds after return (or via `oem stop`), pull logs into a new run directory

### 3.2 文档是否明确说「日常启动不需要 USB」？

**dipper-xnu 里没有任何一句这样说。** 搜过：

```
rg -n -i 'usb|fastboot|oem ramdisk|stage' docs/install/*.md docs/build/*.md   → 全部命中都是"需要 USB"
rg -n -i 'one-shot|one shot|no host|carries no .usb.' docs/                     → 0 命中
rg -n -i 'usb' CHANGELOG.md docs/STATUS.md                                      → CHANGELOG.md:139 仅"UEFI build embeds USB XNUP payload automatically"
```

「不需要 USB」的说法只存在于**上游 HackiOS**（`runtime-TjK2NT/…/docs/`），而且明确标注**未在真机验证**：

- `docs/install.md:21-22`：`the shim puts the payload in memory and the loader runs it, in one-shot mode when the payload carries no usb entry.`
  但同文件 `docs/install.md:3`：`**Nothing in this document has been run on a phone.**`
- `docs/uefi-boot.md:4`：`nothing else is needed: no fastboot, no host computer.`
  同文件 `docs/uefi-boot.md:6`：`Status in one line: **works in QEMU (checked); not tried on a phone.**`
  同文件 `docs/uefi-boot.md:18`：文件式 payload `**in QEMU only** (AAVMF)`

⇒ 「无 usb 条目 → one-shot 起内核」这条机制在代码里**成立**（Q2 已证），但**上游从未在手机上跑过**。我们 kk1-oneshot 在 equuleus 上跑通，是这条路径的**首次真机验证**。

### 3.3 文档有没有提到 USB 在某些设备上不可用？

有一处，但**不是 dipper 的 UEFI 路径**——是 U-Boot 路径。`runtime-TjK2NT/…/docs/u-boot.md:163-166`：

> The way through U-Boot's own fastboot (`stage`, `oem run:hakios load fastboot`, `continue`): U-Boot takes the container and starts the loader, but **the loader's USB then does not come up on the bus**: the controller, released by U-Boot's fastboot and taken again by the loader, does not connect. Until that is fixed, put the loader and the payload in the boot image (`xl enter` does).

同文件 `docs/u-boot.md:170-178` 列了 7 条 USB 故障与修法（描述符 LPM/BOS、端点号被 OR、DWC3 bulk 启动时机、clear stall、`oem console` 队列 bug、log 缓冲区对齐、download 半途放弃 20 s 超时）。
⇒ 「USB 起不来」在上游是被当作**具体驱动 bug** 逐个修的，而不是「设计上放弃 USB」。

dipper-xnu 自己的 CHANGELOG 也只提「UEFI build embeds USB XNUP payload automatically」（`CHANGELOG.md:139`），没有「USB 不可用/已放弃」的记录。

---

## Q4. `no_log_write` 与日志落盘

### 4.1 结论速览

| 问题 | 答案 |
|---|---|
| `platform_dipper.no_log_write` 的值 | **1** |
| 作用 | 禁止 loader 把日志写进 `logdump` 分区；日志只留在 RAM + 屏幕 |
| 改成 0 会写到哪 | 名为 **`logdump`** 的分区（`LOG_PARTITION u"logdump"`），**块 0 起** |
| equuleus 上 logdump 是什么 | sda16，49152..65535（64 MiB），**Android 把它挂成 `/metadata` (ext4)** → 写块 0 = 摧毁 ext4 超级块 |
| dipper 怎么拿内核日志 | **靠 USB**：`fastboot oem log` + `get_staged`。**不是** logdump |

### 4.2 证据

**(a) 定义**，`work/hackios/xnuloader/loader.c:579`：

```c
579  	int no_log_write;                /* never write the log to a partition (the stock one called logdump holds Android's) */
```

`loader.c:610-627`：

```c
610  static const struct platform platform_dipper = {
612  	.name = "dipper", .io_base = 0x00400000, .io_size = 0x3FC00000,
614  	.gic_dist = 0x17A00000, .gic_redist = 0x17A60000, .uart = 0, .log_other_cpu = 0,
615  	.cores = 8, .core_shift = 8,
617  	.small_cores = 0x0f,
623  	.fb_base = 0x9D400000,
624  	.midr_part = { 0x802, 0x803 },
625  	.vtimer_intid = 19,
626  	.no_log_write = 1,       /* Mi 8 has a stock partition named logdump: the log would overwrite its first blocks */
627  };
```

**⇒ dipper 是 1。** 同一份定义在 `patches/hackios-kernel.patch:2019` 可查到来源（`+	.no_log_write = 1,`），字段声明在 `:1993`。
**上游 HackiOS 的 `loader.c` 里没有 `no_log_write`**（`grep -n 'no_log_write' runtime-TjK2NT/…/xnuloader/loader.c` → 0 命中）：这是 dipper-xnu 移植时新加的。

**(b) 生效链**，`loader.c:4395` → `269-271` → `337-343`：

```c
4395  	log_write_disabled = PLAT->no_log_write;
```

```c
258  static int log_write_disabled;
...
269  	if (log_write_disabled) {
270  		return NULL;                      /* find_log_partition() 直接放弃 */
271  	}
```

```c
337  write_logs(const char *klog, uint64_t klog_len)
338  {
339  	efi_block_io *bio = find_log_partition();
341  	compose_logs(klog, klog_len);
342  	if (bio == NULL) {
343  		/* No log partition (QEMU): echo the returned kernel log on the console instead. */
344  		if (klog != NULL) {
350  			if (log_write_disabled && ST->con_out != NULL && ST->con_out->clear_screen != NULL) {
351  				ST->con_out->clear_screen(ST->con_out);
352  				print("kernel returned; its log follows, the end of it (the panic) is at the bottom\n");
353  			}
354  			print("\n== KERNEL LOG ==\n");
...
394  			print("\n== END OF LOG ==\n");
```

⇒ `no_log_write=1` 时，内核日志**打回屏幕**（这正是我们 kk1-oneshot 看到白字黑底日志的原因）。

**(c) 改成 0 会写到哪**，`loader.c:37` + `260-294` + `398-427`：

```c
37  #define LOG_PARTITION       u"logdump"
...
265  	static const char16 want[] = LOG_PARTITION;
...
283  		for (unsigned k = 0; k < sizeof(want) / sizeof(want[0]); k++) {
284  			if (info->name[k] != want[k]) { match = 0; break; }
```

```c
398  	uint64_t bs = bio->media->block_size;
399  	uint64_t len = (staged_len + 1 + bs - 1) / bs * bs;
404  	if (!hc_list_is_uefis()) { ... print("log: NOT WRITTEN to logdump: ...\n"); ... }
412  	ws = bio->write_blocks(bio, bio->media->media_id, 0, len, out_buf);   /* ← LBA 0 起 */
426  	print("log: %d bytes written to logdump (%x), read back %s (%x)\n", len, ws, ...);
```

⇒ 从**该分区块 0** 开始覆盖写（`len` = staged 日志向上取整到块）。

**(d) equuleus 的 logdump 是 Android 的 `/metadata`**（我方既有证据，非本任务新采集）：

- `work/8ud-baseline/gpt-authoritative/gpt-table.tsv:17`
  `16  5af80809-…  a0e6ef82-…  49152  65535  0x0000000000000000  logdump`
- `work/8ud-baseline/recovery-authoritative.md:219`
  `/metadata | vendor fstab: by-name/logdump /metadata ext4 … wait,check,formattable,first_stage_mount（= sda16）`
- `work/8ud-baseline/raw/20261201T135547_fstab_qcom_full.txt:20`
  `/dev/block/bootdevice/by-name/logdump   /metadata   ext4   noatime,nosuid,nodev,discard   wait,check,formattable,first_stage_mount`

**⇒ 在 equuleus 上把 `no_log_write` 改成 0，等于用几 KB 日志覆盖 `/metadata` 的 ext4 超级块，会破坏 Android 侧的 metadata 分区（fstab 带 `formattable`，Android 可能直接重建并丢数据）。强烈不建议。**

**(e) dipper 怎么拿内核日志** —— 靠 USB，不靠 logdump。`docs/install/STARTUP.md:184-188`：

```
185  fastboot -s xnuloader getvar result
186  fastboot -s xnuloader oem log
187  fastboot -s xnuloader get_staged "$LOG_DIR/kernel-log.txt"
```

对应 loader 侧 `loader.c:3937-3943`：

```c
3937  		} else if (starts_with(cmd, "oem log")) {
3938  			if (busy) {
3939  				compose_live_log(running_live, running_slide);
3940  			} else {
3941  				compose_logs(NULL, 0);
3942  			}
3943  			fb_reply("OKAY", "");
```

`loader.c:296-299`（staged 缓冲区说明）：

> The "staged" buffer holds the loader log followed by the kernel log of the last run. It is what gets written to the log partition and what the host fetches over USB (fastboot get_staged).

⇒ **dipper 的完整链路是：`no_log_write=1`（不碰 logdump）→ 日志进 `out_buf`（2 MiB，`loader.c:301`）→ 主机 `oem log` + `get_staged` 拉走。** 因为 `no_log_write=1`，dipper 一旦 USB 不通就**没有任何带外日志通道**，只剩屏幕。

---

## Q5. 对 equuleus 的可执行结论

### 5.1 是否应该彻底放弃 USB 通道？

**分两层回答，不要一刀切：**

| 用途 | 结论 |
|---|---|
| **启动**（把内核跑起来） | **走 dipper 的 oneshot 路线，不再依赖 USB。** 已真机验证（kk1-oneshot → 内核跑到 audio 子系统）。dipper 的「两段式」在 equuleus 上因为 fastboot 协议不响应而不可用，oneshot 是唯一已验证通路 |
| **拿日志** | **暂时无法照搬 dipper**。dipper 的做法就是 USB `oem log`；我们 USB 不响应 → 此路暂时不通。**但不是"彻底放弃"**：jj1 已定位根因（`usb_wait()` 纯自旋不派发固件事件），修法明确，值得继续 |

即：**启动 abandon_usb；日志 keep_trying（但短期用屏幕方案兜底）。**

理由（带证据）：
1. oneshot 不需要 USB 是**代码保证**的（`loader.c:4414` 的 `pi.usb_mode` 门 + `:2606` 的 memset 0），不是巧合。
2. 我们实测 `usb_start()` 在 equuleus 上能枚举（`18d1:d00d`），但 fastboot 协议零响应 —— 这是 jj1 已定位的 `usb_wait()` 事件派发缺陷，**不是** dipper 那种「设计上不需要 USB」。
3. `no_log_write=0` 在 equuleus 上是**破坏性**的（logdump = /metadata ext4），不能作为日志方案。

### 5.2 若要拿内核日志，dipper 的做法是什么，我们能否照搬？

| dipper 做法 | 能否照搬 | 说明 |
|---|---|---|
| `fastboot oem log` + `get_staged` | ❌ 暂不能 | 依赖 fastboot 协议应答；jj1 未修完前不通 |
| `no_log_write=1` + 日志打屏幕 | ✅ **已经在用** | kk1-oneshot 的屏幕白字黑底日志即此路径（`loader.c:342-394`） |
| `no_log_write=0` 写 logdump | ❌ **不能** | equuleus 的 logdump = `/metadata` ext4，写块 0 会毁分区 |
| panic log 区（`pram`） | ✅ 可作补充 | `loader.c:3274-3279` 已把 `PANIC_LOG_BASE`(=`0xF0000000+0x04000000-0x100000`) / `PANIC_LOG_SIZE`(0x80000) 写进设备树 `pram` 节点；内核侧 `pexpert/arm/pe_init.c:122-142` 读 `pram/reg` + `chosen/embedded-panic-log-size` 建 `gPanicBase`。**但 panic log 在 RAM 里，没有 USB 就读不出来** —— 只有在 loader 重新接管后才能读，属于「下次 boot 才能拿」的通道 |

**短期可用的最佳组合（不需要任何代码改动）**：
- cmdline 保留 `bootcpu=7`（`loader.c:2947` + `:3417`）：内核跑在 core 7，loader 留在 core 0 观察。
- 内核挂住 50 s（`SILENCE_SECONDS`，`loader.c:1021`）后，loader 主动打印
  `THE KERNEL HUNG on core %x: ...; its log follows`（`loader.c:3426`）并 `write_logs(klog,...)`（`:3429`）→ 因为 `bio==NULL`，日志被**清屏后重打到屏幕**（`:350-394`）。这就是"把内核日志拍下来"的现成手段。
- 想主动限时返回：cmdline 加 `loader_return_after=N`（`loader.c:3004`；内核侧 `patches/xnu-mi8.patch:19766` `PE_parse_boot_argn("loader_return_after",…)`）。返回后同样走 `write_logs` → 屏幕。

### 5.3 具体改动清单

**启动路径（不改代码，只改打包参数）**

| # | 文件 / 位置 | 改动 |
|---|---|---|
| 1 | `work/runs/kk1-payload-embedded/build.sh`（`build_payload()`，已存在 `build_image <xnup> <img>` 双变体） | 继续用**无 `--usb`** 的那一支 → `boot-equuleus-kk1-oneshot.img`。**不要**给 `build_payload` 传 `--usb` |
| 2 | 同上，`CMDLINE=` 行（当前 `bootcpu=7 cpus=7 ufs=2 root_apfs=ufs_darwin wifi_mac=…`） | 建议追加 `loader_return_after=300`，让内核 300 s 后主动回 loader，触发日志重打屏幕（而非等 50 s 静默判定） |
| 3 | `work/hackios/xnuloader/loader.c:626` | **保持 `no_log_write = 1` 不动**。改成 0 会写 equuleus 的 `/metadata` |

**若继续修 USB（jj1 线）**

| # | 文件 / 位置 | 改动 |
|---|---|---|
| 4 | `work/hackios/xnuloader/loader.c:3630-3642`（`usb_dispatch_events()`，jj1 已加） | 保持；这是 `usb_wait()` 能拿到 `TransferNotification` 的前提 |
| 5 | `work/hackios/xnuloader/loader.c:3652-`（`usb_wait()`） | 保持每轮调 `usb_dispatch_events()`；jj1 已改 |
| 6 | `work/hackios/xnuloader/loader.c:4009-4024`（`usb_command_loop()` 的 `!usb_connected` 分支） | 已改成「等 200 ms 后主动试一次 submit」；保持 |
| 7 | 打包时给 payload 加 `--usb`（`mkpayload.py:41`） | **只有在 4/5/6 验证通过后**才做；否则加回 `usb` 会让 loader 卡在 `usb_command_loop()` 永不返回（`loader.c:4416`），内核不跑 |

**日志路径（不动代码）**

| # | 动作 |
|---|---|
| 8 | 每次 oneshot 启动后用**相机/录屏**拍下屏幕日志（当前唯一可用通道） |
| 9 | 若要长期方案：等 jj1 的 `usb_wait()` 修好 → `oem log` + `get_staged`（`loader.c:3937`、`STARTUP.md:186-187`） |

### 5.4 一句话总结

> dipper **没有**"跳过 USB 启动"这条日常路径 —— 它日常就是 `fastboot boot`（72 B `usb` 容器）→ `stage payload.bin`（**无** `usb`）→ `oem run`，日志靠 USB `oem log` 拉。
> dipper 唯一的"不写盘"选择是 `no_log_write=1`，代价是**没有 USB 就没有日志**。
> 我们的 oneshot 路线（payload 不带 `usb`）在代码上等价于 dipper 的「`oem run` 之后那一跳」，只是省掉了前面的 stage —— 在 fastboot 不响应的 equuleus 上，这是**唯一可行**的启动方式，且已被真机验证。
> 日志必须靠屏幕，直到 jj1 的 USB 修复落地；`no_log_write=0` 在 equuleus 上是**禁区**。

---

## 附录 A：核查过的命令（全部只读）

```
git -C <WORKSPACE> remote -v                  → youzjuzi/dipper-xnu
git -C <WORKSPACE> log --oneline -1           → 5fcd752
git -C .../runtime-TjK2NT/cabd071a…/ remote -v                  → oosexgang/hackios-xnu-kernel
rg -n 'usb_mode' work/hackios/xnuloader/loader.c                → 2582, 2636, 4414
rg -n 'no_log_write|logdump|log_write_disabled' work/hackios/xnuloader/loader.c
rg -n 'mkpayload' tools/ docs/                                  → build-loader-uefi.sh:19, build-payload.py:165
python3 -c '…XNUP 条目解析…' work/packages/xnuloader-usb.bin    → 72 B, [('usb',2)]
rg -n 'no_log_write' .../runtime-TjK2NT/…/xnuloader/loader.c    → 0 命中（上游无此字段）
```

## 附录 B：UNKNOWN / 未验证项

| 项 | 状态 | 搜了什么 |
|---|---|---|
| `STARTUP.md` 里有没有"日常不需要 USB"的原话 | **UNKNOWN（确认不存在）** | `rg -n -i 'usb|fastboot|oem ramdisk|stage' docs/install/*.md docs/build/*.md`；`rg -n -i 'one-shot|no host|carries no .usb.' docs/` → 0 命中 |
| dipper 真机上「无 `usb` 条目 oneshot」是否跑过 | **UNKNOWN（上游明确写未跑）** | `docs/uefi-boot.md:6` "not tried on a phone"；`docs/install.md:3` "Nothing in this document has been run on a phone" |
| equuleus `no_log_write=0` 的实际后果 | **推断，未实测** | 依据 `recovery-authoritative.md:219`（logdump→/metadata ext4）+ `loader.c:412`（写 LBA 0）。**未在设备上验证**，按只读约束不测 |
| dipper 的 `logdump` 分区原始用途 | **UNKNOWN** | 只查到 `loader.c:626` 注释 "Mi 8 has a stock partition named logdump: the log would overwrite its first blocks"；未查到 dipper 上 logdump 挂载点 |
