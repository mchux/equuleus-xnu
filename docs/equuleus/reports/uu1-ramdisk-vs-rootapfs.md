# UU-1：payload 的 `ramdisk` 与 `root_apfs` 的优先级

> 只读主机调查。禁止 adb/fastboot（设备在 recovery）。未修改任何文件。
> 结论先行：**`rd=md0` 与 `root_apfs` 不是"两个候选 root"的竞争关系，而是同一条流水线上前后两棒。**
> 真正的 bug 是：payload 里的 `ramdisk` 装了 `root.apfs`，而它**不是 boot volume**（里面没有 `/sbin/launchd`）。

---

## 0. 一句话答案

| 问题 | 答案 |
|---|---|
| `rd=md0` 谁加的 | loader 自己，`xnuloader/loader.c:3082-3086` |
| 加的条件 | `rd_size != 0 && !own_root` —— **payload 有 `ramdisk` 条目且 cmdline 没自带 `rd=`** |
| `root_apfs` 谁消费 | **不是内核**，是 userland 的 `/sbin/launchd`(stage0)→`init`，`userland/src/init.c:1460` |
| 优先级 | `rd=md0` 先（内核选 rootfs），`root_apfs` 后（进程 1 里换 root）—— **`depends`，是接力不是竞争** |
| 本次为何失败 | `root.apfs` 里**没有 `/sbin/launchd`**（只有 `/sbin/init`），所以第一棒就 panic，第二棒根本没跑到 |
| 推荐修复 | **改 payload 构造**：把 `ramdisk=` 换成 `flashboot.apfs`（或 `cat root.apfs` 在前面做双容器），`loader.c` 一行都不用改 |

---

## Q1. `rd=md0` 从哪来

**位置：`work/hackios/xnuloader/loader.c:3077-3086`**

```c
3077	/* the root is the first RAM disk unless the payload says otherwise */
3078	int own_root = 0;
3079	for (const char *c = pi.cmdline; *c; c++) {
3080		own_root |= starts_with(c, "rd=") && (c == pi.cmdline || c[-1] == ' ');
3081	}
3082	if (rd_size != 0 && !own_root) {
3083		for (const char *c = "rd=md0 "; *c && n < BOOT_LINE_LENGTH - 1; c++) {
3084			ba->commandLine[n++] = *c;
3085		}
3086	}
```

**条件：不是"无条件加"，也不是单纯"有 ramdisk 就加"，而是两个条件同时成立：**

1. `rd_size != 0` —— 计算自 `loader.c:2888`：
   ```c
   2888	uint64_t rd_size = (pi.ramdisk_size + PAGE_SIZE_MAX - 1) & ~(PAGE_SIZE_MAX - 1);
   ```
   而 `pi.ramdisk_size` 只由 payload 里 **名为 `ramdisk` 的条目**填充（`loader.c:2622-2624`）：
   ```c
   2622	if (str_eq(e->name, "ramdisk")) {
   2623		pi->ramdisk = p + sizeof(*e);             /* becomes /dev/md0, the root device */
   2624		pi->ramdisk_size = e->size;
   ```
2. `!own_root` —— payload 的 `cmdline` 里**没有** `rd=` 开头的词。

**本次运行的实证**：`work/runs/rr1-logdump/payload.bin` 解析结果
```
entry 'loader.efi' size=73216
entry 'kernel'     size=15713184
entry 'ramdisk'    size=10702848      ← rd_size != 0 成立
entry 'cmdline'    size=71  text='bootcpu=7 cpus=7 ufs=2 root_apfs=ufs_darwin wifi_mac=00:11:22:33:44:55\0'
                                       ↑ 无 rd=，own_root == 0 成立
```
→ 两个条件都成立 → loader 追加 `rd=md0`。日志 `kernel-log-rr1.txt:194` 的
`debug=0x8 rd=md0 vtimer_intid=19 ...` 正是 loader 拼出的**最终** cmdline（前缀 `debug=0x8` 来自 `loader.c:3067`）。

**关键点：`rd=md0` 不是配置错误，是 loader 的设计行为。** 只要 payload 带 `ramdisk`，它就会加。

---

## Q2. `root_apfs=ufs_darwin` 怎么被消费

### 2.1 内核侧：**完全不处理**

`redwood_ufs.c` 里**没有任何 `root_apfs` 字样**。整个内核树里只有两处提及，且都是注释：

```
bsd/dev/redwood_apfs_check.c:1739: * and then asks for this (userland/src/init.c, boot-arg root_apfs=).  Process 1 only, once.
bsd/miscfs/bindfs/bind_vfsops.c:145: * hands over to launchd (userland/src/init.c, root_apfs=)
```

内核的 rootfs 选择在 `bsd/kern/bsd_init.c:868-871` → `setconf()`（`:1118-1126`）→ `IOFindBSDRoot()`
（`iokit/bsddev/IOKitBSDInit.cpp:655`）。`IOFindBSDRoot` 只认 **`rd`** / **`rootdev`** / `boot-uuid` / BSD 名
（`IOKitBSDInit.cpp:712-714`）：

```c
712	if (!PE_parse_boot_argn("rd", rdBootVar, kMaxBootVar )
713	    && !PE_parse_boot_argn("rootdev", rdBootVar, kMaxBootVar )) {
714		rdBootVar[0] = 0;
```

**`root_apfs` 在这里一次都没被读到。**

### 2.2 真正的消费者：userland 的进程 1

`work/hackios/userland/src/init.c:1458-1465`：

```c
1458	printf("\n=== init: process %d, started as %s ===\n", getpid(), argc > 0 ? argv[0] : "?");
1459	{
1460		const char *dev = boot_arg("root_apfs");
1461
1462		if (dev != NULL) {
1463			flash_root(dev);          /* :175 */
1464		}
1465	}
```

`flash_root()`（`init.c:175`）挂 `/dev/ufs_darwin` 到 `/flash`，做 bindfs 覆盖，然后
`init.c:273` 换 root：

```c
273	ok = sysctlbyname("kern.redwood_switch_root", NULL, NULL, "/flash private/preboot", 22) == 0;
```

sysctl 实现在 `bsd/dev/redwood_apfs_check.c:1741-1780`，最终调 `vfs_switch_root()`，
**并且 `:1753` 明确要求 `proc_getpid(current_proc()) != 1` 就返回 `EPERM`** —— 只有进程 1 能用：
```c
1753	if (proc_getpid(current_proc()) != 1 || suser(kauth_cred_get(), NULL) != 0) {
1754		return EPERM;
```

`/dev/ufs_darwin` 这个节点由 `redwood_ufs.c:1483-1484` 建立：
```c
1483	snprintf(name, sizeof(name), "ufs_%s", ufs_page->part[i].name);
1484	if (devfs_make_node(makedev(ufs_bmajor, i), DEVFS_BLOCK, UID_ROOT, GID_OPERATOR, 0640, "%s", name) == NULL) {
```

### 2.3 优先级关系：**接力，不是竞争**

```
[1] loader:  rd_size!=0 && !own_root  →  追加 "rd=md0"
[2] 内核:    IOFindBSDRoot 读 rd=md0  →  rootdev = md0  →  BSD root: md0   (日志 :1122)
[3] 内核:    exec /sbin/launchd  ←  **从 md0 上找**
[4] md0 的 /sbin/launchd 是 stage0   →  mount /dev/md1 on /redwood  (stage0.c:27)
[5] /redwood/sbin/init 读到 root_apfs=ufs_darwin  →  flash_root()  →  switch_root
```

**"如果同时有 `rd=md0` 和 `root_apfs=ufs_darwin`，内核会选哪个？"**
→ 内核选 **md0**，因为内核**根本不认识** `root_apfs`。依据：`IOKitBSDInit.cpp:712-714`
只解析 `rd`/`rootdev`；`grep -rn 'root_apfs' bsd/ iokit/` 在内核树里 0 个非注释命中。

**但这个"选 md0"不是 bug，是设计。** `userland/build.sh:666-680` 的注释把这条流水线写得很清楚：

```
670:# kernel starts from (rd=md0): stage0 as /sbin/launchd mounts the small image on /redwood and runs its
671:# init, which with boot-arg root_apfs=DEV mounts the volume on /flash, makes it the root and moves the
672:# boot volume to the volume's /private/preboot, then mounts the second container -- the OS cryptex --
```

**并且 `init.c:135-137` 明确说换完 root 后 `rd=md0` 要保留：**
```
 * image goes along with it, to /private/preboot/redwood, and is bound back on /redwood, a
 * synthetic directory of the volume.  The boot-args stay those of a RAM disk (rd=md0),
 * which is what launchd reads to leave out the boot tasks of a real device.
```
（`bsd/kern/bsd_init.c:451-467` `bsd_rooted_ramdisk()` 决定是否强制 rootauth，也是靠 `rd=md0` 判定的。）

---

## Q3. dipper 的正确做法

**dipper 同时带 `ramdisk` 和 `rd=md0`，而且必须这样。**

### 3.1 payload 构造（`tools/build/build-payload.py`）

```python
174	subprocess.run(['python3', str(k / 'xnuloader/mkpayload.py'), '-o', str(out / 'payload.bin'),
175	                    'kernel=' + str(out / 'kernel.macho'), 'ramdisk=' + str(out / 'root.apfs'),
176	                    '--cmdline', cmdline], check=True)
```

→ **带 `ramdisk`**，值是 `userland/root.apfs`。

```python
155	prefix = 'debug=0x8 rd=md0 vtimer_intid=19 hv_wdt_pet=1 ufs_shared_pa=0x' + '0' * 16 + ' '
```

→ **有 `rd=md0`**，但它在这里**只是长度预算用的"最大前缀"常量**（`:153-158` 注释：
`Maximum generated prefix for this fixed dipper profile`），实际 cmdline（`:30-31`）里并没有 `rd=md0`：

```python
30	cmdline = (f'loader_return_after={seconds} epoch={epoch} '
31	           'bootcpu=7 cpus=7 ufs=2 root_apfs=ufs_darwin')
```

`tools/tests/test-boot-defaults.py:125` 同样把 `rd=md0` 当预算前缀，`:25` 的 `retained` 里没有它。
**所以：cmdline 不带 `rd=md0`，是 loader 在运行时加的** —— 和 UU 完全一样。

### 3.2 dipper 怎么避免 `rd=md0` 抢占 root

**它不避免，它让 md0 变成对的东西。** 靠 `oem ramdisk` 把 `flashboot.apfs` 下载到 resident 区，
于是 loader 有两个镜像，**resident 那个当 md0**（`loader.c:3212-3225`）：

```c
3212	/*
3213	 * "RAMDisk" becomes /dev/md0, the root (the kernel and launchd treat
3214	 * only md0 as a RAM disk boot); "RAMDisk1" becomes /dev/md1. With both
3215	 * images present the big resident one is the root and the payload's
3216	 * small one is the second disk.
3217	 */
3218	if (rd_size != 0 || rd1_size != 0) {
3219		uint64_t first[2] = { rd1_size != 0 ? rd1_pa : rd_pa, rd1_size != 0 ? rd1_size : rd_size };
3220		dt_prop(&w, "RAMDisk", first, sizeof(first));
3221	}
3222	if (rd_size != 0 && rd1_size != 0) {
3223		uint64_t second[2] = { rd_pa, rd_size };
3224		dt_prop(&w, "RAMDisk1", second, sizeof(second));
3225	}
```

`rd1_*` 来自 resident 区（`loader.c:2893-2909`），由 `fastboot oem ramdisk` 设定
（`loader.c:3818-3833`，实际落在 `:3841-3844`）。dipper 的操作序列
（`docs/install/STARTUP.md:172-175`）：

```sh
fastboot -s xnuloader oem ramdisk
fastboot -s xnuloader stage "$CANDIDATE/flashboot.apfs"
fastboot -s xnuloader stage "$CANDIDATE/payload.bin"
fastboot -s xnuloader oem run
```

**结果：md0 = flashboot.apfs，md1 = root.apfs。** 内核 exec 的 `/sbin/launchd` 来自
`flashboot.apfs` —— 而它里面**确实有** `/sbin/launchd`（实测见 3.3）。

### 3.3 实测两个镜像的内容差异（`apfs-tool`）

```
$ work/hackios/apfs-work/apfs-tool stat userland/flashboot.apfs /sbin/launchd
path        /sbin/launchd
mode        100755  uid 0  gid 0
decmpfs     type 4  uncompressed 34536

$ work/hackios/apfs-work/apfs-tool stat userland/root.apfs /sbin/launchd
apfs-tool: /sbin/launchd: No such file or directory        ← 这就是 panic 的直接原因

$ work/hackios/apfs-work/apfs-tool stat userland/root.apfs /sbin/init
path        /sbin/init
mode        100755  uid 0  gid 0
decmpfs     type 4  uncompressed 52256
```

`flashboot.apfs`（1 容器 1 卷，`Boot`，3 文件 8 目录）是 boot volume；`root.apfs`（1 容器 1 卷，
`redwood`，485 文件 20 目录）是 **userland**。内核日志 `:1126` 的
`485 files, 20 directories, 2271 blocks` 与 `apfs-tool info root.apfs` 的
`files 485  dirs 20  blocks used 2271` **逐字吻合** —— 铁证 md0 挂的就是 root.apfs。

### 3.4 dipper 文档对两者的说明

`docs/build/USERLAND.md:30`：
```
| `userland/root.apfs` | Adapted binaries, dylibs, launchd plists; kernel payload `ramdisk` |
```
`docs/install/STARTUP.md:178`：
```
All staged files must come from the same verified candidate (`ufs=2 root_apfs=ufs_darwin`, ...).
```
`STARTUP.md:47` 的 `daily` profile 只有 `bootcpu=7 cpus=7 ufs=2 root_apfs=ufs_darwin epoch=... wifi_mac=...`
—— **没有 `rd=md0`**，印证 3.1 的结论。

`tools/build/build-payload.py:96-97` 还对两个镜像分别校验，可见二者职责不同：
```python
96	for image, paths in ((inputs['root.apfs'], ('/', '/LaunchDaemons', '/LaunchDaemons/com.apple.SpringBoard.plist')),
97	                     (inputs['flashboot.apfs'], ('/', '/sbin', '/sbin/launchd'))):
```

---

## Q4. 两种 payload 构造的差异

| | 构造 A（当前 UU） | 构造 B（dipper 正式） | 构造 C（无 ramdisk） |
|---|---|---|---|
| payload `ramdisk` | `root.apfs` | `root.apfs` | **无** |
| resident (`oem ramdisk`) | **无** | `flashboot.apfs` | 无 |
| md0 = | `root.apfs` ✗ | `flashboot.apfs` ✓ | 不存在 |
| md1 = | — | `root.apfs` ✓ | — |
| `rd=md0` | loader 加 | loader 加 | loader **不加** |
| 内核 rootfs | md0（无 launchd → panic） | md0（有 launchd → stage0） | `root_apfs` 走不通 |

### 验证 B 是否可行（读代码）

**可行，且这正是 dipper 已在真机跑通的路径。** 关键证据：

- `loader.c:2893-2909`：`pi.resident_rd != 0`（或 `resident_rd_size != 0`）时，
  若 `rd_size == 0` 则 resident 占 `rd_pa`；否则 `rd_pa` 给 payload、`rd1_pa` 给 resident。
- `loader.c:3218-3225`：两者都有时，**resident → `RAMDisk`(=md0)**，payload → `RAMDisk1`(=md1)。
- `loader.c:2943` 的 loader 自己打的日志就写着：
  `"resident image at pa %x size %x: it is the root (md0), the payload ramdisk is md1"`
- `stage0.c:27` 挂的就是 `/dev/md1` —— 与"payload → md1"完全对应。

### 构造 C（完全不带 ramdisk）**不可行**

去掉 `ramdisk` 条目后：`rd_size == 0` → `loader.c:3082` 不加 `rd=md0` → `rdBootVar[0] == 0`
（`IOKitBSDInit.cpp:712-714`）→ 落入"匹配任意 `IOMedia` + `Content = Apple_HFS`"
（`IOKitBSDInit.cpp:867-873`）。而 `redwood_ufs.c` **只 `devfs_make_node`，不注册 `IOMedia`**
（全文件 `grep -n 'IOMedia\|IOService::publish\|attach'` 零命中）→ 永远等不到 → 60 s 后
`panic("Failed to mount root device")`（`IOKitBSDInit.cpp:926`，超时常量 `:60`）。

> 附带说明：`rd=ufs_darwin`（把 `rd` 直接指向 UFS 分区）也**不行**，同样是 IOMedia 缺失问题；
> 且 `rd=mdN` 以外根本进不了 `IOKitBSDInit.cpp:791-828` 的 memory-device 分支
> （`:791` 是 `if ((rdBootVar[0]=='m') && (rdBootVar[1]=='d') && (rdBootVar[3]==0))`）。

---

## Q5. `root.apfs` 到底是干什么用的

**它是 userland（`/redwood`），不是 root filesystem。**

- 官方/项目文档定性（`docs/build/USERLAND.md:30`）：`Adapted binaries, dylibs, launchd plists;
  kernel payload ramdisk` —— "adapted binaries / dylibs / plists"，不是 OS。
- 卷名就叫 **`redwood`**（`apfs-tool info`：`[0] redwood`），不是 `System`/`Boot`。
- 构建脚本 `userland/build.sh:663`：
  ```sh
  663	python3 ../tools/apfs/mkapfs.py -z --plain fw -o root.apfs redwood=root | tail -1
  ```
  源目录 `userland/root/` 只有 `bin dev empty etc fw hal LaunchDaemons lib private sbin share var xpc`
  —— 是一个**精简 overlay**，485 个文件，**没有 `/System`**。
- `stage0.c:6-9` 的注释直接说：
  ```
   * All of that - the real init, its tests, the list of launchd jobs - is
   * in the small image that travels with the kernel (the second RAM disk,
   * /dev/md1), an APFS container (tools/apfs/mkapfs.py).
  ```
- 反过来，`flashboot.apfs` 才是 boot volume（`build.sh:685` `cp obj/stage0 flashboot/sbin/launchd`）。

**"如果它是必需的（内核要读它）"** —— 内核**不直接读它**，是 stage0 挂它到 `/redwood`
（`stage0.c:27`），init 从那里跑。所以它必需，但**必须作为 md1，不能作为 md0**。

**一个需要注意的陷阱**：`build.sh:663` 的 `root.apfs` **只有 1 个容器 1 个卷**；
而 dipper 的 `flashboot.apfs` 是 **`cat` 出来的多容器**（`build.sh:757/761`）：
```sh
757	cat flashboot.boot.apfs "$CRYPTEX_IMAGE" $APP > flashboot.apfs
761	cat flashboot.boot.apfs flashboot.os.apfs $APP > flashboot.apfs
```
`init.c` 的 `mount_cryptex`（`:157-172`）先试 `/dev/md0,c=1`（OS cryptex），失败再退回 flash。
所以**把 `root.apfs` 和 `flashboot.apfs` 拼在一起时，顺序必须是 `flashboot` 在前**
（c=0 是 boot volume），否则 `rd=md0` 会挂到 `redwood` 卷上，回到同一个 panic。

---

## 6. `rd=md0` 与 `root_apfs` 的优先级机制（汇总）

```
                      ┌─ 内核认识 ─────────────────────────────┐
payload.ramdisk ──► rd_size≠0 ──► loader 追加 rd=md0 ──► IOFindBSDRoot ──► rootdev=md0
                                                                              │
                                                                    exec /sbin/launchd (从 md0)
                                                                              │
                      └─ 内核不认识 ──────────────────────┐                     ▼
root_apfs=ufs_darwin ─────────────────────────────► init.c:1460 ──► flash_root() ──► vfs_switch_root()
                                                                       (进程 1 才允许)
```

- **不存在"谁覆盖谁"**：两者作用在不同阶段、不同层。
- 内核层面 `rd=md0` **独占**（`root_apfs` 是纯 userland 约定，内核零解析）。
- userland 层面 `root_apfs` **只在 md0 上已经跑起 stage0 之后**才生效。
- 因此 **md0 必须是能 exec 出 `/sbin/launchd` 的 boot volume**，这是硬前提。

---

## 7. 推荐的修复方案

### 结论：**改 payload 构造（构造 B）**，不改 `loader.c`，不改内核。

理由：
1. `loader.c` 的行为是 dipper 验证过的正确设计，改它等于分叉上游；
2. 构造 A 的错在**输入**（把 userland 当 boot volume），不在代码；
3. equuleus 的 fastboot 协议零响应（`work/8ud-baseline/qq1-dipper-usb-strategy.md:381`），
   **不能用 `oem ramdisk` 两段式**，所以只能走 **payload 内嵌双容器** 这条路。

### 7.1 改动清单（按优先级）

**方案 B1（推荐，最小改动）—— payload 里 `cat` 双容器**

`work/runs/rr1-logdump/build.sh` 第 24-31 行的 `ROOT=` 与 `--ramdisk` 段，改为：

```sh
# 现状（错）：ROOT="$WS/work/hackios/userland/root.apfs"
# 改为：先按 dipper 的顺序拼成"boot 卷在前、redwood 卷在后"的单容器
BOOT="$WS/work/hackios/userland/flashboot.apfs"
ROOT="$WS/work/hackios/userland/root.apfs"
COMBINED="$TMP/flashboot+root.apfs"
cat "$BOOT" "$ROOT" > "$COMBINED"        # c=0 Boot (有 /sbin/launchd)，c=1 redwood
```
然后把 `mkpayload.py` 的 `ramdisk="$ROOT"` 改成 `ramdisk="$COMBINED"`。

- `rd=md0` 仍由 loader 加（不变）。
- md0 = 合并镜像，容器 0 是 `Boot`，`apfs_mountroot` 默认取
  "第一个容器的第一个有根目录的卷"（`apfs_vfsops.c:1199-1201`）→ 拿到 `Boot` ✓
- stage0 找不到 `/dev/md1`，改为直接在当前 root 上找 `/redwood` 或用
  `/dev/md0,c=1`。**注意：这一步需要 `stage0.c` 配合。**

> ⚠️ **B1 的隐藏成本**：`stage0.c:27` 硬编码 `/dev/md1`。合并成单容器后没有 md1，
> stage0 会走 `printf("stage0: cannot mount /dev/md1 ...")` → `reboot(RB_HALT)`。
> 因此 B1 **必须同时改 stage0**，否则从 panic 变成静默 halt。不推荐作为第一步。

**方案 B2（推荐，零代码改动）—— 直接不带 `ramdisk`，让 md0 由 flashboot 提供？**
→ 不可行：equuleus 没有 `oem ramdisk` 通道（fastboot 不通），resident 区填不上。

**方案 B3（推荐，最简单且零代码改动）—— `ramdisk=` 直接指向 `flashboot.apfs`**

```sh
# build.sh
ROOT="$WS/work/hackios/userland/flashboot.apfs"   # 原为 root.apfs
```

- `rd=md0` 由 loader 加 → md0 = `flashboot.apfs` → `/sbin/launchd` 存在 → stage0 跑起来 ✓
- stage0 去挂 `/dev/md1` → **不存在** → 打印 `stage0: cannot mount /dev/md1` → `reboot(RB_HALT)`
- **仍未真正开机**，但**不再 panic**，且拿到了清晰的诊断输出。

**方案 B4（真正能开机，推荐终态）—— 双容器 + stage0 兼容**

在 B1 基础上，把 `userland/src/stage0.c:27` 的挂载点从 `/dev/md1` 改成"先 md1，再 md0,c=1"：

```c
27	if (mount("apfs", "/redwood", MNT_RDONLY, (void *)"/dev/md1") != 0 &&
28	    mount("apfs", "/redwood", MNT_RDONLY, (void *)"/dev/md0,c=1") != 0) {
29		printf("stage0: no /redwood volume (md1 nor md0,c=1)\n");
```
（`apfs_mount` 已支持 `DEVICE[,c=N][,v=M]`，见 `apfs_vfsops.c:1252-1268`。）

配合 7.1 B1 的 `cat "$BOOT" "$ROOT"`，即得到：
- md0 容器 0 `Boot` → `/sbin/launchd`(stage0) ✓
- md0 容器 1 `redwood` → `/redwood/sbin/init` ✓
- init 读 `root_apfs=ufs_darwin` → 挂 `/dev/ufs_darwin` → switch_root ✓

**这是改动最小、且与 dipper 语义完全对齐的方案。**

### 7.2 不推荐的方案

| 方案 | 为何不推荐 |
|---|---|
| 改 `loader.c:3082` 让 `rd=md0` 有 ramdisk 也不加 | 会让内核失去 rootfs（构造 C 已证明会 panic）；且 `bsd_rooted_ramdisk()` 依赖 `rd=md0` 关掉 rootauth |
| cmdline 里加 `rd=ufs_darwin` | UFS 无 IOMedia，`IOFindBSDRoot` 匹配不到，60 s 后 panic（`IOKitBSDInit.cpp:867-873, 926`） |
| cmdline 里加 `apfs_volume=ufs_darwin` | 这是**额外挂载**（`redwood_apfs_check.c:1783-1818`），不改 rootfs，解决不了 panic |
| 直接 `apfs_root_c=0 apfs_root_v=1` | `root.apfs` 只有 1 个卷（index 0），v=1 不存在；且内核需先挂上设备 |
| 用 darwin 当 rootfs 完全绕开 RAM | `root.apfs` 里的 `/bin`、`/lib`、`/LaunchDaemons` 是 iOS 没有的适配件，绕开后 launchd jobs / 音频驱动全丢 |

### 7.3 建议的验证顺序（主机侧，不碰设备）

1. `cat flashboot.apfs root.apfs > combined.apfs` 后，
   `apfs-tool info combined.apfs` 应看到 **2 个容器**（`Boot` + `redwood`）；
2. `apfs-tool stat combined.apfs /sbin/launchd` 应命中（走 c=0）；
3. `apfs-tool stat combined.apfs /sbin/init` 应命中（走 c=1）；
4. 重打 payload，解析确认 `ramdisk` 条目大小 = 两者之和，`cmdline` 仍无 `rd=`；
5. 再上机。

---

## 8. 附：本次调查用到的只读命令

```
apfs-tool info  work/hackios/userland/root.apfs      → redwood, 485 files/20 dirs/2271 blocks
apfs-tool info  work/hackios/userland/flashboot.apfs → Boot, 3 files/8 dirs/64 blocks
apfs-tool stat  .../flashboot.apfs /sbin/launchd     → 命中, mode 100755, 34536 B
apfs-tool stat  .../root.apfs      /sbin/launchd     → No such file or directory   ← panic 根因
apfs-tool stat  .../root.apfs      /sbin/init        → 命中, mode 100755, 52256 B
apfs-tool stat  work/images/darwin.img /sbin/launchd → 命中, 525088 B (真 iOS launchd)
python3 -c '...XNUP 解析...' work/runs/rr1-logdump/payload.bin → ramdisk=10702848, cmdline 无 rd=
```

日志交叉验证：`kernel-log-rr1.txt:1126` 的 `485 files, 20 directories, 2271 blocks`
与 `apfs-tool info root.apfs` 的 `files 485 dirs 20 blocks used 2271` 完全一致
→ **确认 md0 挂的就是 `root.apfs`**，排除其他可能。
