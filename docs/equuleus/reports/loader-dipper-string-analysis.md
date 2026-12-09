# loader 内 `dipper` 字符串的用途与 8UD（equuleus）处理结论

- 生成时间：2026-12-01（主机只读；**全程未调用 adb / fastboot**，未触碰设备）
- 分析对象：`<WORKSPACE>/work/hackios/xnuloader/loader.c`（4370 行）、`loader.efi`（72,704 B，sha256 `cc4e117c07def788d9de97a5214e0fbbc02a4a7461d5fbb7d272fd0d9debe362`）、
  `work/hackios/xnu-src/xnu-8796.121.2`（xnu 8796.121.2 / Darwin 22.5.0）、`work/hackios/userland/src`
- 未修改任何代码；未改 `work/hackios/xnuloader/loader.c`；未改 `work/8ud-baseline/` 下任何既有文件

---

## 0. 结论速览

| 问题 | 结论 |
|---|---|
| Q1 `dipper` 是什么 | **写入设备树的物理平台名**：`loader.c:3341` `dt_prop_str(&w,"device_type",plat->name)`，`plat=&platform_dipper`（`.name="dipper"`，`loader.c:612`）。loader 侧**不比较**该字符串，无匹配失败分支；它也不是"我方构造的 Apple DT token 表"的 token，只是编译器把 `platform_dipper.name` 与其它 `dt_prop_str()` 名字字面量合池到 `.rdata`（`loader.efi` 0xC50C 处） |
| Q2 保留还是改名 | **保留 `dipper`**（推荐）；理由见 §2.4 |
| Q3 loader 是否改 DT | **是，但 DT 100% 由 loader 自己构造**；不读设备的 Android DTB，不从 boot.img 取 |
| Q4 可执行结论 | 一句话版见 §4 |

---

## Q1. `loader.c` 里那句 `"dipper"` 到底是什么

### 1.1 源码内所有 `dipper` 出现（`grep -rn dipper work/hackios/xnuloader/`，共 11 行）

> 实测命令：`grep -rn "dipper" work/hackios/xnuloader/ --include=*.c --include=*.h --include=*.py --include=*.sh` → 退出码 0，11 行命中；
> `.h/.py/.sh` 中 0 命中。编译产物里 `grep -aob 'dipper' loader.efi` → **只有 1 处：文件偏移 50444 = 0xC50C**（注释不进二进制）。

| # | 位置 | 原文 | 性质与判断 |
|---|---|---|---|
| 1 | `loader.c:610` | `static const struct platform platform_dipper = {` | 标识符（结构体变量名），不进二进制 |
| 2 | **`loader.c:612`** | `.name = "dipper", .io_base = 0x00400000, .io_size = 0x3FC00000,` | **唯一被写进二进制的字面量**；`struct platform.name`，见 §1.2 |
| 3 | `loader.c:636` | `&platform_dipper,`（`platforms[]` 数组，`loader.c:634-637` 只有 `platform_redwood`/`platform_dipper` 两项） | 平台表成员；选机用 |
| 4 | `loader.c:1566` | `/* Mi 8 (dipper): darwin is #22 of LUN 0, 24 GiB, made in EXP-0037 (upstream's phone: 25374720..30617594, uniq FD6854AD-...) */` | 注释 |
| 5 | `loader.c:1569-1572` | `#define BLOCK_DARWIN_FIRST 23746560ULL /* ... equuleus unchanged (dipper: 23746560) */` 等 4 行 | 注释（分区常量，G4b 已核） |
| 6 | `loader.c:2817` | `/* Mirror only loader-owned setup for dipper's kernel peripheral defaults.` | 注释 |
| 7 | `loader.c:2950` | `int battery_requested=loader_peripheral_requested(pi.cmdline,"battery",PLAT==&platform_dipper,1);` | **指针比较**（`PLAT==&platform_dipper`），与名字无关；8UD 上成立 |
| 8 | `loader.c:2952` | `int torch_requested=loader_peripheral_requested(pi.cmdline,"torch",PLAT==&platform_dipper,0);` | 同上（torch 的 fallback=**0**） |

`"dipper"` 作为**字符串**在 loader 源码中只有 `loader.c:612` 一处；`grep -n 'PLAT->name\|->name' loader.c` 显示该字段仅两处使用：

```
loader.c:3341:	dt_prop_str(&w, "device_type", plat->name);      /* → /arm-io/device_type */
loader.c:4319:	print("platform %s\n", PLAT->name);              /* → 日志 "platform dipper" */
```

### 1.2 上下文（前后各 15 行）

**(a) 定义处 `loader.c:609-638`**

```c
static const struct platform platform_dipper = {
	/* Xiaomi Mi 8 (SDM845). GIC, MPIDR and SMC-PSCI from the stock device tree (F-007, EXP-0001). */
	.name = "dipper", .io_base = 0x00400000, .io_size = 0x3FC00000,
	.gic_dist = 0x17A00000, .gic_redist = 0x17A60000, .uart = 0, .log_other_cpu = 0,
	.cores = 8, .core_shift = 8,
	.small_cores = 0x0f,
	.fb_base = 0x9D400000,
	.midr_part = { 0x802, 0x803 },
	.vtimer_intid = 19,      /* measured on core 0, EXP-0028 / F-017; the kernel's default is 27 */
	.no_log_write = 1,       /* Mi 8 has a stock partition named logdump ... */
};
static const struct platform *const platforms[] = {
	&platform_redwood,
	&platform_dipper,
};
```

**(b) 使用处 `loader.c:3338-3346`**

```c
	dt_begin(&w, "arm-io");
	dt_prop_str(&w, "device_type", plat->name);   /* :3341  ← 唯一"写设备树"处 */
	dt_prop(&w, "ranges", ranges, sizeof(ranges));
	dt_prop_u32(&w, "#address-cells", 2);
	dt_prop_u32(&w, "#size-cells", 2);
```

**(c) 选机处 `loader.c:4294-4319`**

```c
	PLAT = &platform_qemu_virt;                                  /* :4294 兜底 */
	...
		for (unsigned i = 0; i < sizeof(platforms)/sizeof(platforms[0]); i++)
			if (platforms[i]->fb_base == SCREEN.base)          /* :4304 GOP framebuffer base */
				PLAT = platforms[i];
		if (PLAT == &platform_qemu_virt) {                          /* :4307 MIDR 兜底 */
			uint64_t midr = READ_SYSREG(MIDR_EL1);
			... (midr>>24&0xFF)==0x51 && (midr>>4&0xFFF)==platforms[i]->midr_part[j]
		}
	...
	print("platform %s\n", PLAT->name);                          /* :4319 */
```

**逐条判断**：
- 是"写入/覆盖设备树 `/arm-io/device_type` 的属性值" → **是**（`loader.c:3341`）。
- 是"匹配/比较已有设备树" → **否**，loader 侧没有任何 `strcmp(name,"dipper")`；无"匹配失败"分支。
  （真正做比较的是**内核**：`pexpert/arm/pe_bootargs.c:72` 与 `bsd/dev/mi8_audio_sink.c:193,278`，见 §2。）
- 只是"日志/路径字符串" → 部分（`:4319` 打日志），但**不止于此**。
- 是"DT token 表的 node/属性名" → **否**。0xC50C 处看到的是 PE `.rdata` 内的**字符串常量池**（见 §1.3），
  不是 Apple 的 `DTPropertyName`/token 结构；语义上它就是 `platform_dipper.name`。

### 1.3 0xC50C 到底落在哪（实测）

```
$ python3（手写 PE 段表解析，loader.efi）
.text    vaddr=0x1000  raw=0x400+0xb200
.rdata   vaddr=0xd000  raw=0xb600+0x4200   <== 0xC50C
.data    vaddr=0x12000 raw=0xf800+0x2200
.reloc   vaddr=0x76a000 raw=0x11a00+0x200
$ xxd -s 0xC480 -l 0x140 loader.efi
0000c4f0: 0000 0000 7264 7265 7300 0000 7261 6e67  ....rdres...rang
0000c500: 6573 0000 7375 7065 7200 0000 6469 7070  es..super...dipp
0000c510: 6572 0000 6879 7000 6973 7000 6473 7000  er..hyp.isp.dsp.
0000c520: 616f 7000 7569 2d70 6970 0000 6172 6d2d  aop.ui-pip..arm-
0000c530: 696f 0000 636f 6d6d 6f6e 0000 6368 6f73  io..common..chos
0000c540: 656e 0000 7363 7265 656e 0000 6d6f 6465  en..screen..mode
```

即 `"dipper"` 与 `"ranges"/"super"/"hyp"/"arm-io"/"chosen"/"screen"/"model"/"cpu-id"` 等
**同处一个 merge 后的字面量池**（`.rdata` 内 0xB600–0xF800）。这些字符串分别来自
`dt_prop_str()`/`dt_begin()` 的名字实参和 `platform_dipper.name`，被 clang 合并到同一池 ——
**看起来像"DT token 字符串表"，实际只是编译器字符串合并**，没有额外语义。

旁证（任务背景给的事实核验一致）：
`grep -aoc equuleus loader.efi` → **0**；`grep -aob 'MI 8' loader.efi` → **0 命中（退出码 1）**。
⇒ loader **完全不知道**自己跑在 8UD 上，它把 8UD 当作 `platform_dipper`（同为 SDM845 / Kryo 385 / 同一 UEFI `sdm845.dsc`
的 `PcdMipiFrameBufferAddress=0x9D400000`，故 `fb_base` 匹配先命中，MIDR `0x802/0x803` 为兜底）。

---

## Q2. 8UD 上保留 `dipper` 还是改 `equuleus`

### 2.1 内核侧唯一的判断条件（原文）

`work/hackios/xnu-src/xnu-8796.121.2/pexpert/arm/pe_bootargs.c:66-83`

```c
void
PE_init_boot_defaults(void)
{
	DTEntry entry;
	const void *type;
	unsigned int size;

	/* The existing loader describes the physical platform here, while root
	 * compatible/model describe the iPhone identity expected by user space. */
	if (dipper_args_ready ||
	    SecureDTLookupEntry(NULL, "/arm-io", &entry) != kSuccess ||
	    SecureDTGetProperty(entry, "device_type", &type, &size) != kSuccess ||
	    size != sizeof("dipper") || memcmp(type, "dipper", sizeof("dipper")) != 0) {
		return;
	}
	strlcpy(effective_args, PE_boot_args(), sizeof(effective_args));
	for (unsigned int i = 0; i < DIPPER_DEFAULT_COUNT; i++) {
		default_used[i] = !PE_parse_boot_argn(dipper_defaults[i].name, NULL, 0);
		if (!default_used[i]) { continue; }
		...  /* 追加 " name=value" 到 effective_args（PE_boot_args() 之后返回它） */
	}
	dipper_args_ready = TRUE;
}
```

注意两点语义：
1. 条件是 **`/arm-io/device_type` 字节等于 `"dipper\0"`（`sizeof("dipper")`=7 字节，含 NUL）**，与型号名无关；
2. 默认值只**追加**缺省项（`PE_parse_boot_argn(name,NULL,0)` 为假才追加），显式 token（含 `=0`）优先；
   `PE_boot_args()`（`:53-57`）在 `dipper_args_ready` 后返回 **`effective_args`** —— 这同时是全量 33 项的
   `kern.bootargs` 来源，因此 **userspace 的 `strstr(kern.bootargs,"sb_fps_clamp=1")` 之类判断也依赖这张表**
   （`work/hackios/userland/src/inject_sb.c:154,259`）。

33 项原文（`pe_bootargs.c:13-45`，`{name,value}` 顺序照抄）：
`fts=1 fts_steps=6 fts_raw=0 buttons=1 buttons_steps=5 gpu=1 mi8gpu_gmuclk=1 mi8gpu_zap_keep=1
fb_partial=0 fb_flip=1 fb_native=2 sb_fps_clamp=1 mi8rp_mss=6 mi8rp_hold=90 mi8rp_svc=1 mi8rp_servreg=1
mi8rp_wlfw=1 mi8rp_bdf=1 mi8rp_wsmmu=3 mi8rp_lx=1 mi8rp_lxirq=1 wifi_lx=2 wifi_station=1 wifi_quiet=1
thermgov=66 ffix=1 bt=7 audio=5 audio_level_db=0 audio_seconds=0 battery=1 torch=3 haptic=3`

**xnu 树里依赖该名字的比较只有 3 处**（`grep -rn '"dipper"' uxn-src --include=*.c --include=*.h` 去表行后）：
- `pexpert/arm/pe_bootargs.c:72`（33 项默认值）
- `bsd/dev/mi8_audio_sink.c:193`（`mi8_audio_ring_requested()`）
- `bsd/dev/mi8_audio_sink.c:278`（`mi8_audio_sink_init()`）

各自原文：

```c
/* bsd/dev/mi8_audio_sink.c:190-193 —— 环形 DSP 通道的总闸 */
bool mi8_audio_ring_requested(void)
{
	DTEntry entry; const void *type; unsigned size;
	uint32_t audio=0,step=0,mss=0,owner=0;
	if (SecureDTLookupEntry(NULL,"/arm-io",&entry)!=kSuccess ||
	    SecureDTGetProperty(entry,"device_type",&type,&size)!=kSuccess ||
	    size!=sizeof("dipper") || memcmp(type,"dipper",sizeof("dipper"))) return false;

/* bsd/dev/mi8_audio_sink.c:274-279 —— 扬声器 sink 的安装闸 */
void mi8_audio_sink_init(void)
{
	...
	if (SecureDTLookupEntry(NULL, "/arm-io", &entry) != kSuccess ||
	    SecureDTGetProperty(entry, "device_type", &type, &size) != kSuccess ||
	    size != sizeof("dipper") || memcmp(type, "dipper", sizeof("dipper"))) return;
	if (!PE_parse_boot_argn("audio", &enabled, sizeof(enabled)) || !enabled) return;
```

⇒ 改名 `equuleus` 会**同时**关掉 33 项默认值 **和** 全部 `audio=3/4/5` 通道（即使显式传 `audio=5` 也被
`mi8_rproc.c:4709-4711` 的 `mi8_audio_ring_requested()` 拒掉，日志 `mi8rp: audio=5 refused: platform/step/owner conflict`）。

### 2.2 硬件同异（判断"默认值是否有害"的依据）

来源：`work/8ud-baseline/facts.md`（8UD 实机只读实测）＋ `rom/evolution-17/kernel/xiaomi/sdm845/arch/arm64/boot/dts/qcom/`（equuleus 与 dipper 两套 dts 并存）

| 项 | dipper（Mi 8） | equuleus（8UD） | 判定 |
|---|---|---|---|
| SoC / CPU | SDM845 / Kryo385 | SDM845 / Kryo385 | **相同**（`loader.c:612` 的 gic/io/midr 全适用） |
| GPU | Adreno 630（`a630_gmu.bin`/`a630_sqe.fw` 来自 payload `fw/`） | Adreno 630 | **相同**（`bsd/dev/mi8_adreno.c:619,1227` 的 fw 名不变） |
| 面板 | `dsi_ss_notch_fhd_ea8074_cmd`（`dipper-p0.dtsi:163,243`） | `qcom,mdss_dsi_ss_notch_fhd_ea8074_cmd`（facts D.5） | **同一 EA8074**，DPU/分辨率类同 |
| UEFI framebuffer base | `0x9D400000`（edk2 `sdm845.dsc` PCD） | 同（同一 UEFI 构建） | **相同**；`fb_native` 的闸就是它（`MiniIOMobileFramebuffer.cpp:1014,1133`） |
| 触摸 IC | ST FTS @0x49，irq 31 / reset 32，fw `st_fts_e1.ftb`（`dipper-p0.dtsi:511-537`） | ST FTS @0x49，**irq 31 / reset 32 同值**，fw **`st_fts_e8.ftb`**（facts D.2） | 同 IC、同引脚，**固件不同** |
| 指纹 | 后置 | 屏下 goodix（tlmm 121/37/94，facts D.1） | **不同**（但 `fts` 只管触摸，不管指纹） |
| 功放 | TAS2557 @i2c-2 0x4c，**有 `spk_id` 引脚（tlmm27）** | TAS2557 @i2c-2 0x4c，**无 spk-id 引脚**（facts D.4） | 同芯片；`mi8_tas2557.c` 全文**不读 `spk_id`**（`grep -n spk_id` 0 命中）⇒ 无影响 |
| 手电 | PMI8998 flash LED（`redwood_torch.c:2-3`） | LM3644@0x63 + rtmv20；facts 记 "是否后置灯 UNKNOWN（U-073）" | **存疑**（驱动自保护，见 §2.3） |
| 振动 | PMI8998 `qpnp-haptics`（`redwood_haptic.c:2-3`） | facts 未采；同为 SDM845+PMI8998 平台 | 未验证 |
| Wi-Fi/BT | WCN3990，fw 由 modem 侧服务（`mi8_rproc.c:3-6`） | 同平台 | 相同（`wifi_lx*` 只属 redwood/WCN6750，见 §2.3） |
| slpi 固件名 | `slpi_dp` | `slpi_us`（facts D.6） | 不同，但 `slpi` 不在 33 项默认值范围内 |

### 2.3 逐项"在 equuleus 上是否有害"

| 默认值 | 消费者（文件:行） | 在 8UD 上的风险 | 依据 |
|---|---|---|---|
| `gpu=1` | `mi8_adreno.c:5280-5283` → `mi8_gpu_start_by_itself()`（21 步） | **低** | 同 Adreno 630 + 同 `a630_*` fw；`redwood_adreno` 那条 `gpu=1` 分支自带 SoC 闸（`redwood_adreno.c:4073` `pe_arm_get_soc_base_phys() != REDWOOD_SOC_BASE` → 打印"this is not it"并返回） |
| `mi8gpu_gmuclk=1` | `mi8_adreno.c:1721`（GMU 200 MHz 校验） | **低**（只是让 GPU 启动更严格） | 同 GPUCC/GMU 寄存器 |
| `mi8gpu_zap_keep=1` | `mi8_adreno.c:5040`（保留已认证 zap） | **低** | 同上 |
| `thermgov=66` | `mi8_adreno.c:3427`（GPU 热控目标 66 °C） | 低（不设=无热控，只会更热） | 同 GPU |
| `mi8rp_mss=6` | `mi8_rproc.c:4696,4778` → 起 `mss_w2e_thread`，真启动 modem Q6 | **低** | SMEM 0x86000000/条目号/QMP/PAS 均为 SDM845 级；fw 从**本机 `modem` 分区**读（`:3-6` 注释），bdf 名按 modem 自己报的 board_id 拼（`:3378-3392`，注释明写 "a wrong one … an id with no file is an error, not a guess"） |
| `mi8rp_lx=1`/`lxirq`/`wsmmu=3`/`svc`/`servreg`/`wlfw`/`bdf`/`hold=90` | `mi8_rproc.c:3483,3495-3497,3598-3600,3770,3886` | **低** | 同上；`bdf` 只把"发 BDF_DOWNLOAD"打开（`:3479-3486`） |
| `wifi_lx=2`/`wifi_station=1`/`wifi_quiet=1` | `redwood_wifi.c:351,355,3363` | **无影响** | `redwood_wifi_init()`（`:4263-4276`）第一行就 `wifi_step`/`wifi` 读不到即 `return`；`wifi_lx` 只在 `wifi_step!=0` 时被读，且在非 redwood SoC 上只做 `redwood_lx_start()` 的"找不到固件"验证（`:4278-4285`） |
| `fb_partial=0`/`fb_flip=1`/`fb_native=2`/`ffix=1` | `MiniIOMobileFramebuffer.cpp:175,183,251`；`MiniIOSurface.cpp:191` | **低—中** | `fb_native>=2` 生效条件含 `fFlipOriginal == 0x9d400000u`（`:1014,:1133`）= 本机 UEFI fb base，成立；缓冲固定 1125×2436（`:251` 注释）。同 EA8074 面板下应同 dipper，但 8UD 面板 **分辨率未经实测**（facts D.5 记 UNKNOWN），若实际不同则画面缩放会错。`ffix` 缺省时 `MiniIOSurface.cpp:191` 自身 fallback 就是 1，等于无操作 |
| `sb_fps_clamp=1` | `userland/src/inject_sb.c:154,259`（**读 kern.bootargs 字符串**，非 TUNABLE） | 无影响/功能 | 只在 `effective_args` 里才存在，`link_clamp` 打开（把 ≤30 的刷新率请求抬到 60） |
| `fts=1`/`fts_steps=6` | `mi8_fts.c:1873-1878`，step 6 见 `:1699`（复位芯片→等 controller ready→开扫描→投 touch） | **中**（33 项中唯一有确定硬件差异的一项） | 8UD 的 FTS 固件是 `st_fts_e8.ftb`（dipper `e1`），同一 IC 家族/同引脚，但 FTM5 时序与面板参数按 dipper 写；`fts_raw=0` 保证不做 raw 写入，最坏情况是触摸误报/失效（不会烧硬件） |
| `fts_raw=0` | `mi8_fts.c:1704` | 无 | 0 = 不 dump raw，安全侧 |
| `buttons=1`/`buttons_steps=5` | `redwood_buttons.c:684-696` | 无 | sdm845 pinctrl 按键，两机同构 |
| `battery=1` | `redwood_battery.c:191-201`（需 loader 给 `battery_shared_pa`） | 无 | loader 侧 fallback 也是 1（`loader.c:2950`），8UD 上成立 ⇒ 共享页确实存在 |
| `audio=5`/`audio_level_db=0`/`audio_seconds=0` | `mi8_audio_sink.c:274-279`、`mi8_rproc.c:4708-4770`、`mi8_tas2557.c` | **低** | 同 TAS2557、无 `spk_id` 依赖；经 modem 分区取 ADSP fw（本机自己的） |
| `bt=7` | `mi8_bt.c:1977-1982` | 低 | `PE_boot_arg_is_default("bt")` + 无 `wifi_mac`/`mi8rp_mss=0` 时自动跳过（`pe_bootargs.c:123-129`） |
| `torch=3` | `redwood_torch.c:21-33,772` | **中低（存疑）** | 目标是 PMI8998 flash LED；8UD 另有 LM3644@0x63，facts 明确"是否后置灯 UNKNOWN（U-073）"。驱动自保护：每次写都经"只允许本模块寄存器"的通道、写后回读、任何异常（含 PMIC 温度/电池温度 >45 °C）立即停写并灭灯 |
| `haptic=3` | `redwood_haptic.c:963` | **UNKNOWN**（未验证） | 同为 PMI8998 `qpnp-haptics`/SPMI slave 3；驱动同样写后回读、异常即停 |

> 总结（33 项分组，合计 33）：触摸 3（`fts*`）／按键 2（`buttons*`）／GPU+热控 4（`gpu`、`mi8gpu_*`、`thermgov`）／
> 显示 5（`fb_partial`、`fb_flip`、`fb_native`、`sb_fps_clamp`、`ffix`）／remoteproc+modem 9（`mi8rp_*`）／
> **redwood 专属 3**（`wifi_lx`、`wifi_station`、`wifi_quiet` —— 在 sdm845 上根本不触发）／音频 3（`audio*`）／
> 蓝牙 1（`bt`）／电源·灯·振动 3（`battery`、`torch`、`haptic`）。
> 其中 4+5+9+3+3+2 = 26 项落在 **SoC/DPU/平台级共享硬件**（同一颗 SDM845 + 同一 EA8074 面板 + 同一 Adreno 630 + 同一 PMI8998/WCN3990）；
> **只有 `fts*`（触摸固件 e1 vs e8）、`torch`（灯模块存疑）、`haptic`（未验证）三项存在真实的机型差异风险**，
> 且三者都是"写后回读、异常即停"的自限式驱动 —— 没有一项会烧硬件或必然挂死内核。

### 2.4 二选一：**保留 `dipper`**

理由（按权重）：

1. **改名不会带来任何设备侧收益**。`/arm-io/device_type` 在内核里只被两处代码读（§2.1 的 3 个 gate），
   没有一处用它来"识别 8UD 该用什么驱动"；驱动靠寄存器/DT 探测与 `redwood_*` 的 SoC base 闸自辨。
   改成 `equuleus` 的唯一效果是**把已验证的 dipper 配置整栈置为 off**。
2. **改名会静默废掉音频**：`audio=5` 被 `mi8_audio_sink.c:193/278` 硬拒，**无法用 bootargs 补回**
   （必须改代码）。这是"省 33 项工作量"换来的最贵代价。
3. **默认值自身是 SoC 级而非机身级**（§2.2/2.3 表）：dipper 与 equuleus 共用 SDM845、Adreno 630、EA8074 面板、
   PMI8998、WCN3990、UFS 控制器布局；`fb_native` 的生效闸（`0x9D400000`）在本机也成立，
   因为两边用的是**同一个 UEFI 构建**（`sdm845.dsc` 的 `PcdMipiFrameBufferAddress`）。
4. **残留的真实差异集中在 3 项**（`fts_steps=6` 的触摸接管、`torch=3` 的灯模块、`haptic=3`），
   都可以用**显式 bootarg = 0 精确关掉**，而不必把 33 项一刀切全废：
   纯主机把这三项写进 payload 的 cmdline 即可（例如首次 8UD 自检用 `fts=0 torch=0 haptic=0`），
   成本 3 个 token，远低于改名后要补的 8 个 token + 永久的音频损失。
5. 若将来确实需要区分机型（例如 8UD 专属触摸固件序列、专属面板参数），**正确做法是新增属性**
   （如 `/arm-io/platform-name = "equuleus"`，或 loader 侧再加一个 `dt_prop_str`），
   让 `pe_bootargs.c`/`mi8_audio_sink.c` 的 gate 变成"接受 `dipper` 或 `equuleus`"，
   而不是把既有 gate 的键值直接换掉。

### 2.5 若仍执意改名：必须显式传的最小集合

先明确一点（诚实结论）：**33 项里没有任何一项是"不给就内核起不来"**。loader 交棒用的基础 cmdline 是
`loader.c:3066` `"debug=0x8 "`，内核能否进入与这些默值无关；缺默值的后果分三档：

| 档 | 缺什么 | 后果 |
|---|---|---|
| (a) **能用但降级**（必须传，否则设备不可操作） | `gpu=1` | `mi8_adreno.c:5271` 打印 `THE GPU IS NOT STARTED; the system draws with its software renderer`（SpringBoard/backboardd 在此路径下能否起来**上游未验证**，标 UNKNOWN） |
| | `fb_flip=1 fb_native=2 fb_partial=0` | 退回"直接画 boot framebuffer"的旧默认（`gFrameFix`/`gFlip` 内置 0）：有画面、会撕、性能差 |
| | `fts=1 fts_steps=6` | 无触摸（`mi8_fts.c:1873` 直接 return） |
| | `buttons=1` | 无电源/音量键（`redwood_buttons.c:684-696` 且 `touchscreen` 也未给 → 全关） |
| | `battery=1` | 无电池对象（`redwood_battery.c:198`）；loader 仍会照旧提供 `battery_shared_pa`（`loader.c:3118`，与名字无关），但没人消费 |
| (b) **功能缺失** | `mi8rp_mss=6 mi8rp_lx=1 mi8rp_lxirq=1 mi8rp_wsmmu=3 mi8rp_bdf=1 mi8rp_wlfw=1 mi8rp_svc=1 mi8rp_servreg=1 mi8rp_hold=90` | 无 modem / 无 Wi-Fi（`mi8_rproc.c:4778` 若无 `mi8rp_mss` 则整段跳过） |
| | `bt=7` / `haptic=3` / `torch=3` / `thermgov=66` / `sb_fps_clamp=1` / `ffix=1` | 蓝牙 / 振动 / 手电 / GPU 热控 / 30 Hz 钳制 / 帧修正各自失效（`ffix` 内置默认即 1，可不传） |
| (c) **无法用 bootargs 挽回** | `audio=5 audio_level_db=0 audio_seconds=0` | **改名后音频整栈失效**（`mi8_audio_sink.c:193,278` 硬编码比较 `"dipper"`），只能改代码 |

⇒ 改名方案的**最小显式集合 = 8 个 token**：
`gpu=1 fb_flip=1 fb_native=2 fb_partial=0 fts=1 fts_steps=6 buttons=1 battery=1`
（+ 若与现有 dipper 行为完全对齐，再加 `mi8gpu_gmuclk=1 mi8gpu_zap_keep=1 sb_fps_clamp=1` 共 11 个；
+ Wi-Fi 场景再加 §2.5(b) 的 9 个共 20 个）—— 换来的是**永久失去音频**，此交换不成立。

---

## Q3. loader 往设备树里注入了什么

**结论：loader 不"修改"任何既有 FDT，它从零构造一棵 Apple 风格的设备树**（`struct dt_writer`，`loader.c:443-561`），
写到 RAM 里 `dt_pa = rd1_pa + rd1_size`（或 `rd_pa + rd_size`）之后的 0x10000 窗口，`boot_args.deviceTreeP/Length`
交给内核（`loader.c:2914-2916`、`:3376-3377`）。

### 3.1 DT 来源

| 可能来源 | 实测结论 |
|---|---|
| 从 `boot.img` 的 DTB section 取 | **否**。`grep -n 'dtb\|DeviceTree' loader.c` 仅 1 处命中且是注释（`:3346`）；loader 的 payload（XNUP）解析（`:2616-2639`）只认 `kernel/ramdisk/cmdline/physbase/rdres/checkpoint/usb/timerprobe/idprobe`，没有 dtb 项 |
| 从 `/vendor` 或分区读 | **否**，loader 无读分区取 DTB 的代码路径 |
| 内嵌 | **是（编译期内嵌常量）**：`identity.h`（`mkidentity.py` 从 iOS 固件的 `DeviceTree.d22ap.im4p` 生成，iPhone10,3）+ `platform_dipper` 的 SoC 常量 |

### 3.2 写入清单（`loader.c:3147-3382`）

| 节点 | 属性 | 值 / 来源 | 行 |
|---|---|---|---|
| `/device-tree`（根） | `target-type` `manufacturer` `target-sub-type` `compatible` `model` `device_type` | `D22` / `Apple Inc.` / `D22AP` / `iPhone10,3` / `iPhone10,3` / `bootrom`（`identity.h:6-11`，`loader.c:3153`） | 3153 |
| | `platform-name` | `"t8015"` | 3154 |
| | `serial-number` `mlb-serial-number` `model-number` `region-info` `regulatory-model-number` | `RDW00POCOX5P` / `…MLB00` / `MQAC2` / `LL/A` / `A1865`（32 B 定长） | 3156-3160 |
| | `#address-cells`/`#size-cells` | 2 / 2 | 3161-3162 |
| `/chosen` | `random-seed` `dram-base` `dram-size` `debug-enabled` `display-scale`(=3) `display-rotation`(=0) `psci-method`(`smc`) `boot-epoch` `unique-chip-id`(=0x524457300001) `chip-id`(=0x8015) `board-id`(=0x06) `mac-address-wifi0/-bluetooth0` `boot-manifest-hash` `software-behavior` `firmware-version`(`iBoot-8422.100.650`) `certificate-*-status/mode` `secure-boot` `production-cert` `development-cert` `embedded-panic-log-size` `nvram-bank-*` `nvram-proxy-data` | 3164-3210 |
| `/chosen/memory-map` | `RAMDisk`（+`RAMDisk1`） | 两镜像都在时 md0=resident、md1=payload | 3211-3226 |
| `/chosen/machine-timeouts` | `global-scale`（仅 `plat->timeout_scale!=0`，dipper=0 → **不写**） | 3228-3233 |
| `/defaults` | `kern.vm_compressor`=2 | 3240-3242 |
| `/product` | iPhone10,3 的 61 项（`identity_product`）+ 子节点 `/product/haptics`（closed-loop 等）+ `/product/camera/flash`（仅 `torch=N>0`） | 3245-3267 |
| `/options` | （空节点，IOKit NVRAM 对象用） | 3271-3273 |
| `/pram` | `reg` = {PANIC_LOG_BASE, PANIC_LOG_SIZE} | 3277-3284 |
| `/cpus/cpu0..N` | `device_type`=cpu、`state`、`reg`(MPIDR)、`cpu-id`、`timebase-frequency`、`fixed-frequency`、`clock-frequency`、`bus-frequency`、`memory-frequency`、`peripheral-frequency`、`small-core`(=1 于 0-3) | 3318-3338 |
| **`/arm-io`** | **`device_type` = `plat->name`（= `"dipper"`）** | **3341** |
| | `ranges`={0, io_base=0x00400000, 0x3FC00000}、`#address-cells`=2、`#size-cells`=2 | 3342-3344 |
| `/arm-io/isp` | `camera-rear`=1（仅 `cam=5`） | 3351-3354 |
| `/arm-io/gic` | `device_type`=interrupt-controller、`compatible`=`arm,gic-v3`、`reg`={0x17A00000,0x10000,0x17A60000,0x100000}（相对 io_base） | 3355-3361 |
| `/arm-io/uart0` | 仅 `plat->uart!=0`；dipper 的 `.uart=0` ⇒ **不写** | 3362-3370 |

**未写**：`qcom,board-id`、`qcom,msm-id`、`compatible`（根节点的 `compatible` 来自 iOS 身份表，不来自本机）、
`/chosen/model` 等 Qualcomm/Android 风格节点一个都没有。

### 3.3 与设备实测 DT 的关系（重要区分）

任务给出的"设备实测 DT 身份"——`model = "Xiaomi Technologies, Inc. Equuleus MP v2.1"`、
`qcom,board-id = 00 00 00 4f …`(=79)、`qcom,msm-id = 00 00 01 41 …`(=321，v2.1)——是
**Android 侧那棵 dts（`equuleus-mp-v2.1.dts`）的身份**，来自设备的 `dtbo`/`boot` 分区，
由 Android 内核使用（`work/8ud-baseline/facts.md` §C 表末行，证据 `135635_dt_ids.txt`）。

XNU 跑的是 **另一棵 DT**：根 `model = iPhone10,3`（伪装 iOS 身份，给 MobileGestalt 用），
物理平台只体现在 `/arm-io/device_type = "dipper"` 与 `/arm-io` 的 gic/ranges 上。
两棵树**互不相干**；loader 既读不到也不使用 Android DTB。
`qcom,board-id`/`msm-id` 在 XNU 侧无人读取
（`grep -rn 'board-id\|msm-id' work/hackios/xnu-src/xnu-8796.121.2 --include=*.c --include=*.cpp --include=*.h`
→ 除 `EXTERNAL_HEADERS/` 外 **0 命中**）。

---

## Q4. 可执行结论（一句话）

> **保留 loader 侧的 `"dipper"`**（`loader.c:612` 不动，`/arm-io/device_type` 照旧输出 `dipper`），
> 8UD 上 33 项默认值会生效，但只因同 SDM845/Adreno630/EA8074/PMI8998/WCN3990 而生效 ——
> 唯一需要显式覆盖的是三项有确定机型差异的默值：
> **`fts=0`（8UD 的 FTS 固件是 `st_fts_e8.ftb`，不是 dipper 的 `st_fts_e1.ftb`）、`torch=0`（8UD 后置灯是否为 PMI8998 通道未证实，另有 LM3644）、`haptic=0`（未验证）**；
> 若首次自检要求更保守，再加 `audio=0 mi8rp_mss=0 wifi_lx=0 wifi_station=0 bt=0`（即 `build-payload.py` 不给 `--wifi`/`--no-audio` 时的默认行为）。

反向选择（**不推荐**）：把 `loader.c:612` 改成 `"equuleus"` ⇒ 33 项默认值 + `audio*` 全部失效，
必须显式补 `gpu=1 fb_flip=1 fb_native=2 fb_partial=0 fts=1 fts_steps=6 buttons=1 battery=1`
（Wi-Fi 另加 9 项），并且**音频无法用 bootargs 挽回**（`mi8_audio_sink.c:193,278` 硬编码比较 `"dipper"`，须改代码）。

---

## 附：本次实测命令与证据

| # | 命令（工作目录 `<WORKSPACE>`） | 退出码 | 关键输出 |
|---|---|---|---|
| 1 | `grep -rn "dipper" work/hackios/xnuloader/ --include=*.c --include=*.h --include=*.py --include=*.sh` | 0 | 11 行（`loader.c:610,612,636,1566,1569-1572,2817,2950,2952`）；`.h/.py/.sh` 0 命中 |
| 2 | `grep -n 'PLAT->name\|->name' work/hackios/xnuloader/loader.c` | 0 | 名字只用两处：`:3341` 写 DT、`:4319` 打日志 |
| 3 | `sha256sum work/hackios/xnuloader/loader.efi` | 0 | `cc4e117c…debe362`（72,704 B，与任务给的一致） |
| 4 | `grep -aob 'dipper' loader.efi` / `grep -aoc 'equuleus' loader.efi` / `grep -aob 'MI 8' loader.efi` | 0 / 0 / **1** | `50444`(=0xC50C) 唯一 1 处；`equuleus` **0**；`MI 8` **0 命中** |
| 5 | python3 PE 段表解析 + `xxd -s 0xC480 -l 0x140 loader.efi` | 0 | 0xC50C ∈ `.rdata`（raw 0xB600–0xF800），与 `"ranges"/"super"/"hyp"/"arm-io"/"chosen"` 同池 |
| 6 | `grep -rn '"dipper"' work/hackios/xnu-src/xnu-8796.121.2 --include=*.c --include=*.h`（去表行） | 0 | 3 处：`pe_bootargs.c:72`、`mi8_audio_sink.c:193`、`:278` |
| 7 | `grep -rn 'thermgov\|sb_fps_clamp\|ffix' ...` | 0 | `thermgov`→`mi8_adreno.c:3427`；`sb_fps_clamp`→仅 `userland/src/inject_sb.c:154,259`（读 kern.bootargs 字符串）；`ffix`→`MiniIOSurface.cpp:191`（缺省=1） |
| 8 | `sed -n '66,83p' pe_bootargs.c` / `'13,45p'` | 0 | gate 原文 + 33 项原文（§2.1） |
| 9 | `sed -n '1,45p' bsd/dev/redwood_torch.c` / `'1,28p' redwood_haptic.c` | 0 | 两驱动均为 PMI8998 通道 + 写后回读自限 |
| 10 | `grep -n 'spk.id\|spk_id' bsd/dev/mi8_tas2557.c` | 1（无命中） | TAS2557 驱动**不使用** `spk_id`（8UD 缺该引脚 ⇒ 无影响） |
| 11 | `sed -n '4067-4090p' redwood_adreno.c` | 0 | `start_by_itself()` 首行按 SoC base 拒绝非 redwood ⇒ `gpu=1` 不会误触 POCO 的 Adreno 642L |
| 12 | `sed -n '163p;243p;511,537p' rom/.../dipper-p0.dtsi` | 0 | dipper 面板 `dsi_ss_notch_fhd_ea8074`、FTS fw `st_fts_e1.ftb`、irq 31/reset 32 |

**未执行**（约束遵守）：未调用 `adb`/`fastboot`（`grep` 全流程；无任何设备命令）；未改 `loader.c`；
未改 `work/8ud-baseline/` 既有文件；未构建（工具链仍缺，见 `g4b-report.md` §5）。

## UNKNOWN

1. **8UD 面板实际分辨率/行宽**——`facts.md` D.5 记 UNKNOWN。`fb_native=2` 的缓冲固定 1125×2436，
   若 8UD 面板几何与之不同，缩放会错（但不会挂）。→ 需要 `qcom,mdss-dsi-panel-width/height` 或 `/sys/class/drm`。
2. **8UD 后置闪光灯到底走 PMI8998 还是 LM3644**——facts D.6 记 "U-073"，`redwood_torch.c:12` 亦未定。
3. **`haptic` 硬件在 8UD 上是否为 PMI8998 `qpnp-haptics`**——本次未采到 8UD 的 haptic DT 节点/SPMI 从地址。
4. **无 GPU（`gpu=0`）时 iOS 能否进入可用桌面**——上游只说"用软件渲染器画"，
   未见 SpringBoard/backboardd 在此路径下的实测记录（`docs/` 无该结论）。
5. **8UD 上 FTS `st_fts_e8.ftb` 与 dipper 的 FTM5 step-6 时序是否兼容**——需实机 `fts=1 fts_steps=6` 的日志
   （本任务禁 adb，未取得）。