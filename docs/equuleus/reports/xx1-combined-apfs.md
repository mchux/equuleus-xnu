# XX-1：把 flashboot.apfs + root.apfs 合并成一个 APFS 容器

结论先说：**`cat` 合并无效**（已实测证伪），但合并本身**完全可行** —— 用 `mkapfs.py`
重建一个双卷容器即可。新镜像已产出并通过 55 项断言。顺带查出并修掉了 `mkapfs.py` 里
一个**真实的内核可见性 bug**（`nx_max_file_systems`），这个 bug 是"两个卷只看到一个"
的根因，不修的话即使重建容器，内核也只看得到卷 0。

**未刷设备**，未改 `loader.c` / `stage0.c`，未覆盖 vv1 镜像。

---

## 1. build.sh 里 `cat` 的先例 —— 有，但不是合并卷

`work/hackios/userland/build.sh`：

```
749: python3 ../tools/apfs/mkapfs.py -z --plain fw -o flashboot.boot.apfs Boot=flashboot | tail -1
750: [ -z "$CHECK" ] || ../tools/apfs/check-image.sh flashboot.boot.apfs Boot=flashboot
751: # the third container: Apple's App cryptex as it is (10 MB; fetch.sh), for the boot volume's Cryptexes/App
752: APP=""
753: [ -f $IOS/cryptex-app.dmg ] && APP=$IOS/cryptex-app.dmg
754: if [ "$CRYPTEXES" = flash ]; then
755:     mv flashboot.boot.apfs flashboot.apfs
756: elif [ -n "$CRYPTEX_IMAGE" ]; then
757:     cat flashboot.boot.apfs "$CRYPTEX_IMAGE" $APP > flashboot.apfs
758: else
759:     python3 ../tools/apfs/mkapfs.py -z -o flashboot.os.apfs OS=flashboot.os | tail -1
760:     [ -z "$CHECK" ] || ../tools/apfs/check-image.sh flashboot.os.apfs OS=flashboot.os
761:     cat flashboot.boot.apfs flashboot.os.apfs $APP > flashboot.apfs
762:     rm -f flashboot.os.apfs
763: fi
764: rm -rf flashboot flashboot.os flashboot.boot.apfs
765: echo "flashboot.apfs: $(( $(stat -c %s flashboot.apfs) / 1048576 )) MB"
```

**这个先例的语义要看清**：它把**若干个独立容器首尾相接**（`Boot` 容器 + `OS` 容器 +
cryptex DMG），不是把多个卷放进**同一个**容器。`check-image.sh` 的注释把这点说破了：

```
# One container: the first one in IMAGE. Containers back to back (flashboot.apfs) are checked one
# by one before they are put together (userland/build.sh, CHECK=1).
```

所以 `flashboot.apfs` 本身就是"容器串"——它看起来可以 `cat`，恰恰是因为它**已经**是拼出来的。
但 `apfs-tool` / 内核的 `apfs_lib` 只读**第一个**容器（`Container` 只看 block 0 的 checkpoint
区），因此 `cat` 之后卷 1 不可见。任务里"这是关键先例"的推断方向对，但结论要修正。

---

## 2. XX-2 实测：`cat` 合并无效

```
$ cat flashboot.apfs root.apfs > /tmp/combined.apfs
$ ls -l flashboot.apfs root.apfs /tmp/combined.apfs
-rw-r--r-- 4194304   flashboot.apfs
-rw-r--r-- 10702848  root.apfs
-rw-r--r-- 14897152  /tmp/combined.apfs          # 大小对：4194304 + 10702848

$ apfs-tool info /tmp/combined.apfs
/tmp/combined.apfs: APFS container, block size 4096, 1024 blocks     # ← 只有 4 MB！
  newest checkpoint xid 1
  container omap block 61
  [0] Boot  role 0x0000  incompatible 0x8  fs flags 0x1
       files 3  dirs 8  symlinks 0  blocks used 64
       tree: 33 records in 1 nodes, flags 0x40
```

**只有 1 个卷**，而且容器只有 **1024 块**。原因正是任务里预判的：`nx_block_count` 在 NXSB
里，`cat` 只追加字节、不更新它。

```
$ python3 -c '...' 
flashboot.apfs      block_count 1024  size 4194304   vols [(0,'Boot')]
root.apfs           block_count 2613  size 10702848  vols [(0,'redwood')]
/tmp/combined.apfs  block_count 1024  size 4194304   vols [(0,'Boot')]      # cat 无效
```

同时 `/sbin/launchd` 可读（在卷 0），`/sbin/init` 不可读（`apfs-tool: no readable volume
with a root directory`，因为 `root.apfs` 那份数据落在 1024 块之后，容器根本不认）。

→ 按任务约定，`cat` 路线**停止**，转"正确合并方式"。

---

## 3. 正确的合并方式：`mkapfs.py` 重建双卷容器

`mkapfs.py` 原生支持多卷：`volumes` 是 `nargs='+'`，每个 `NAME=DIR` 建一个卷。

```
$ python3 tools/apfs/mkapfs.py -z --plain fw -o out.apfs Boot=DIR1 redwood=DIR2
mkapfs.py: volume 0 "Boot":    3 files, 8 directories, 0 symlinks,  59 blocks of data
mkapfs.py: volume 1 "redwood": 485 files, 20 directories, 1 symlinks, 2184 blocks of data
mkapfs.py: out.apfs: 2678 blocks of 4096 bytes, 256 free
```

因此需要先把两个镜像里的卷**导成目录树**。新增 `work/runs/xx1-combined-apfs/extract_apfs.py`
（用 `tools/apfs/apfs.py` 读，`mkapfs.Node` 布局；`contents()` 自动解 decmpfs，
符号链接读 `com.apple.fs.symlink`）：

```
$ python3 extract_apfs.py flashboot.apfs 0 xf
extract: flashboot.apfs volume 0 'Boot' -> xf: 3 files, 8 dirs, 0 symlinks
$ python3 extract_apfs.py root.apfs 0 xr
extract: root.apfs volume 0 'redwood' -> xr: 485 files, 20 dirs, 1 symlinks
```

计数与原始 `apfs-tool census` 逐条一致（3/8/0 和 485/20/1）。

### 3.1 中途查出的真 bug：`nx_max_file_systems`

第一次重建出来 `apfs.py info` 报 2 个卷，但 `apfs-tool info`（内核自己的 `apfs_lib`）
**只报 1 个**。查 NXSB 原始字段：

```
/tmp/combined2.apfs  block_count 2678  max_file_systems 1  fs_oid [1028, 1030, 0, 0]
                     ^^^^^^^^^^^^      ^^^^^^^^^^^^^^^^^      ^^^^^^^^^^^^^^^^^^^^
                     大小对了            ← 只有 1！              ← 但确实写了 2 个卷
```

内核 `apfs_lib.c:1115-1128` 用这个字段当循环上界：

```c
uint32_t maxfs = le32(blk + 180);
if (maxfs > APFS_NX_MAX_FILE_SYSTEMS) maxfs = APFS_NX_MAX_FILE_SYSTEMS;
nx->fs_count = 0;
for (i = 0; i < maxfs; i++) {
        uint64_t oid = le64(blk + 184 + 8 * i);
        nx->fs_oid[i] = oid;
        ...
}
```

`maxfs=1` → 只认 `fs_oid[0]`，卷 1 永远不可见。**这就是 `apfs.py`（不看该字段）和
`apfs-tool`（看）结论不同的原因**，也说明这不是工具 bug 而是镜像 bug。

根因在 `mkapfs.py:859`（修改前）：

```python
struct.pack_into('<QQQII', nx, 152, self.sm_oid, self.nx_omap_bno, self.reaper_oid, 0,
                 min(100, div_up(bc * BS, 512 * 1024 * 1024)))
```

按容器大小缩放（Apple 的算法），但**任何 < 512 MB 的容器恒得 1**。本项目所有小镜像都
< 512 MB，所以只要多卷就必然踩到。

**修复**（`work/hackios/tools/apfs/mkapfs.py`，取"Apple 缩放值"与"实际卷数"的较大者）：

```python
        # nx_max_file_systems: the number of slots in fs_oid[] the readers walk, so it has to
        # cover every volume or the ones past it are invisible (the kernel's apfs_lib and
        # apfs-tool both stop at this count).  Apple's own scaling by container size would leave
        # a container under 512 MB with one slot whatever it holds; take the larger of that and
        # the volumes actually written.
        struct.pack_into('<QQQII', nx, 152, self.sm_oid, self.nx_omap_bno, self.reaper_oid, 0,
                         max(min(100, div_up(bc * BS, 512 * 1024 * 1024)), len(self.vols)))
```

单卷不受影响（`max(1,1)=1`，回归实测 `maxfs 1`，与原来逐字节同构）。

### 3.2 修好后两个卷都在

```
$ apfs-tool info combined.apfs
combined.apfs: APFS container, block size 4096, 2678 blocks
  newest checkpoint xid 1
  container omap block 61
  [0] Boot  role 0x0000  incompatible 0x8  fs flags 0x1
       files 3  dirs 8  symlinks 0  blocks used 64
       tree: 33 records in 1 nodes, flags 0x40
  [1] redwood  role 0x0000  incompatible 0x8  fs flags 0x1
       files 485  dirs 20  symlinks 1  blocks used 2271
       tree: 1609 records in 83 nodes, flags 0x40
```

两个卷内容都可读、且**逐字节等于原镜像**（`apfs-tool census` 全文 diff 无差异）：

```
$ APFS_TOOL_VOLUME=0 apfs-tool census combined.apfs | diff <(APFS_TOOL_VOLUME=0 apfs-tool census flashboot.apfs) -
VOL0_CENSUS_IDENTICAL
$ APFS_TOOL_VOLUME=1 apfs-tool census combined.apfs | diff <(APFS_TOOL_VOLUME=0 apfs-tool census root.apfs) -
VOL1_CENSUS_IDENTICAL          # 506 行
```

`/sbin/launchd`（卷 0，34536 B）与 `/sbin/init`（卷 1，52256 B）都能 `stat` 到，均为
`decmpfs type 4 uncompressed`。NXSB 两份副本（block 0 与 checkpoint 里的 block 2）校验和
都重新算过并通过，`maxfs` 都是 2。

---

## 4. XX-3 重打包

`work/runs/xx1-combined-apfs/build.sh`，形状与 vv1 完全一致，只把 `ramdisk` 换成
`combined.apfs`，并把"提取 + 重建"两步写进脚本（可复现）：

- payload：`mkpayload.py loader.efi=… kernel=… ramdisk=combined.apfs --cmdline "bootcpu=7 cpus=7 ufs=2 root_apfs=ufs_darwin"`，**不传 `--usb`**
- kernel section：`gzip(BootShim.bin + SDM845_UEFI.fd + XNUP)` + 1 份 DTB（`54dac879…`）
- header：page 2048 / base 0x10000000 / offsets 0 / cmdline 空 / ramdisk 1 B / header_version 1

产物：

| 文件 | 大小 | sha256 |
|---|---|---|
| `boot-equuleus-xx1.img` | 21,663,744 | `89b32692976aa685b31e70123e2f8f4783e47cbf3a797cd711256ed4af353ebf` |
| `combined.apfs` | 10,969,088 | `576538c2ddf3563b1fb2071128eb6d4e5103544e16802cbff6852f1df83426c8` |
| `payload.bin` | 26,755,664 | `87487d5f69c55f4381826499f40ba6d6e661748be040a26895042093a5b5b6e0` |

---

## 5. XX-4 校验 —— 55/55 PASS

`work/runs/xx1-combined-apfs/verify_xx1.py`，`ALL CHECKS PASS`，退出码 0。要点：

- header 与官方 `boot-equuleus.img` 一致，size/addr/id 之外**零字节差异**
- XNUP 恰好 4 条：`loader.efi`(73216) + `kernel`(15713184) + `ramdisk`(**10969088**) + `cmdline`，**无 `usb`**
- `ramdisk` 条目内容与 `combined.apfs` **逐字节相同**，且既不是 `flashboot.apfs` 也不是 `root.apfs`
- `combined.apfs`：`nx_block_count × 4096 == 文件长度`、`nx_block_count > 1024`、`maxfs ≥ 2`、`fs_oid` 恰 2 个非零
- `apfs-tool` 列出恰 2 卷，`[0] Boot` / `[1] redwood`
- 卷 0 有 `/sbin/launchd` 34536 B；卷 1 有 `/sbin/init` 52256 B
- 两卷 census 与原镜像**完全相同**
- DTB 1 份 `54dac879…`（494189 B），FD sha `5c58f5ee…`（GCC5）

注意 `ramdisk` 条目是 **10,969,088 B**，不是 `cat` 的 14,897,152 —— 因为重建只保留两个卷的
实际数据 + 256 块 slack，没有把 `cat` 那份无效尾巴搬进来。

---

## 6. 残余风险（下一步必须先解决，本轮按约定未动）

**`stage0.c:27` 挂的是 `/dev/md1`，合并容器在 `/dev/md0`。**

```
$ grep -n 'md1' work/hackios/userland/src/stage0.c
8: * /dev/md1), an APFS container (tools/apfs/mkapfs.py). This program
27:    if (mount("apfs", "/redwood", MNT_RDONLY, (void *)"/dev/md1") != 0) {
28:        printf("stage0: cannot mount /dev/md1 on /redwood: %s\n", strerror(errno));
```

一次性 payload（无 `rdres`）只产生 `RAMDisk` → **只有 md0**；`loader.c:3222` 的 `RAMDisk1`
只在 `rd_size != 0 && rd1_size != 0`（即 resident 镜像 + payload ramdisk 并存）时才写。
所以合并进 md0 之后，stage0 去挂 md1 会 `ENOENT` → 走到 `reboot(RB_HALT)`。

**好消息是内核已经支持按卷号选卷**，`apfs_vfsops.c:1252-1267` 的 mount data 语法是
`"DEVICE[,c=N][,v=M]"`：

```c
/* "DEVICE[,c=N][,v=M]": the container (from 0) and the volume (by index) */
...
} else if (strncmp(opt + 1, "v=", 2) == 0) {
        volume = (int)strtoul(opt + 3, NULL, 10);
```

所以最小改动是 `stage0.c:27` 把 `"/dev/md1"` 换成 **`"/dev/md0,v=1"`**（redwood 是卷 1）。
这是一行改动，但任务明确"本轮不改 stage0.c"，故留作 XX-2 任务。

另需确认：`root_apfs=ufs_darwin` 让 init 去挂**闪存上的** iOS 卷（`init.c:1460`），
与 md0 里的 redwood 卷不冲突；但 launchd 从 md0 的 Boot 卷起来后，redwood 的挂载点
`/redwood` 与 Boot 卷里那个**空的 `/redwood` 目录**是同名的，需在实机确认 mount 不撞。

---

## 7. 产物清单

```
work/runs/xx1-combined-apfs/
  build.sh                 可复现打包（提取 → 重建 → payload → 镜像 → 校验）
  extract_apfs.py          把某个卷导成目录树（新增，供 mkapfs.py 重建）
  verify_xx1.py            55 项断言
  combined.apfs            双卷容器
  boot-equuleus-xx1.img    新镜像
  payload.bin  SHA256SUMS  cmdline.txt  SDM845_UEFI.fd  loader.efi
  xf/ xr/                  两个卷的目录树（中间产物）

work/hackios/tools/apfs/mkapfs.py   修 nx_max_file_systems（该目录被 .gitignore 忽略，未纳入 git）
```
