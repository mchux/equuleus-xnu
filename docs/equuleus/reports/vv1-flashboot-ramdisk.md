# VV-1：把 `flashboot.apfs` 装进 payload 的 `ramdisk` 槽（md0），重打包 oneshot 镜像

- 日期：2026-12-01
- 结论：**完成**。新镜像 `work/runs/vv1-flashboot-ramdisk/boot-equuleus-vv1.img`
  （12,744,704 B，sha256 `1950c58b34406b21…`）的 XNUP `ramdisk` 条目已是
  `flashboot.apfs`（4,194,304 B，含 `/sbin/launchd`），逐字节一致，无 `usb` 标记，
  41 项断言全 PASS。**未刷设备。**

---

## 1. 根因复述（代码 + 实测）

| 镜像 | 大小 | 内容 | `/sbin/launchd` |
|---|---|---|---|
| `root.apfs` | 10,702,848 B | 卷 `redwood`，485 files / 20 dirs / 2271 blocks | **不存在** |
| `flashboot.apfs` | 4,194,304 B | 卷 `Boot`，3 files / 8 dirs / 64 blocks | **存在**（100755，decmpfs 34,536 B） |

rr1 的 payload 把 `root.apfs` 放进 `ramdisk` 槽 → `ramdisk` 条目成为 `/dev/md0`
（`loader.c:2622-2624`），loader 追加 `rd=md0`（`loader.c:3079-3084`）→ 内核
`BSD root: md0`（`kernel-log-rr1.txt:1122`）→ `apfs: volume 0 "redwood" … 485 files`
（`:1126`，与 `apfs-tool info root.apfs` 逐字吻合）→ `load_init_program: attempting
to load /sbin/launchd`（`:1834`）→ ENOENT → `panic: Process 1 exec of /sbin/launchd
failed, errno 2 @kern_exec.c:7154`（`:1841`）。

`rd=md0` 与 `root_apfs=ufs_darwin` 不是竞争关系：`root_apfs` 只被 userland init 消费
（`userland/src/init.c:1460` `boot_arg("root_apfs")` → `flash_root()`），内核树里对
`root_apfs` 的引用只有两处注释（`redwood_apfs_check.c:1739`、`bind_vfsops.c:145`）。
所以内核找 launchd 只看 md0，而 md0 必须由 ramdisk 提供。

dipper 的等价做法是 `oem ramdisk` 把 flashboot 填进 resident 区，让 resident 成为
md0、payload 的 root.apfs 成为 md1（`loader.c:3212-3225`）。equuleus 没有 fastboot
通道，所以这里直接把 payload 的 `ramdisk` 槽换成 flashboot，让 md0 变成对的东西
（`uu1-ramdisk-vs-rootapfs.md` 的「方案 B3」）。

---

## 2. VV-1：`flashboot.apfs` 确实有 `/sbin/launchd`

```
$ work/hackios/apfs-work/apfs-tool stat work/hackios/userland/flashboot.apfs /sbin/launchd
path        /sbin/launchd
inode       26  parent 25  private 26
mode        100755  uid 0  gid 0
size        0  allocated 0
flags       internal 0x44000  bsd 0x20
decmpfs     type 4  uncompressed 34536  in the resource fork
  xattr com.apple.ResourceFork       flags 0x1  48 bytes (in a data stream)
  xattr com.apple.decmpfs            flags 0x2  16 bytes
exit=0
```

```
$ apfs-tool info work/hackios/userland/flashboot.apfs
flashboot.apfs: APFS container, block size 4096, 1024 blocks
  newest checkpoint xid 1
  container omap block 61
  [0] Boot  role 0x0000  incompatible 0x8  fs flags 0x1
       files 3  dirs 8  symlinks 0  blocks used 64
       tree: 33 records in 1 nodes, flags 0x40
```

flashboot 目录树（`apfs-tool ls`）：

```
/            d Cryptexes  fw  sbin  flash  redwood  dev
/sbin        - launchd                 ← 内核要 exec 的那个
/Cryptexes   d OS  App
/fw          - crnv21.bin (4591)  crbtfw21.tlv (222988)
/flash /redwood /dev   （空）
/sbin/init   → No such file or directory（flashboot 里没有 init，正常）
```

`/sbin/launchd` 解出来是 **Mach-O 64-bit arm64**，字符串含 `/redwood/sbin/init`、
`/dev/md1`、`stage0: cannot mount /dev/md1 on /redwood`、`stage0: cannot run %s`
—— 即 **stage0**，符合 `userland/src/stage0.c` 的设计（md0 的 launchd = stage0）。

**判定：flashboot.apfs 有 launchd ✓**（文件数 3 / 目录数 8 / blocks used 64）

对照 `root.apfs`：`apfs-tool stat root.apfs /sbin/launchd` → `No such file or directory`；
`apfs-tool stat root.apfs /sbin/init` → 命中（100755，decmpfs 52,256 B）。

---

## 3. VV-2：payload 条目（`ramdisk` = flashboot.apfs，无 `--usb`）

命令（`work/runs/vv1-flashboot-ramdisk/build.sh`）：

```
python3 work/hackios/xnuloader/mkpayload.py -o /tmp/vv1-build/payload.bin \
  loader.efi=work/hackios/xnuloader/loader.efi \
  kernel=work/hackios/xnu-src/xnu-8796.121.2/BUILD/obj/DEVELOPMENT_ARM64_BCM2837/mach.development.bcm2837 \
  ramdisk=work/hackios/userland/flashboot.apfs \
  --cmdline "bootcpu=7 cpus=7 ufs=2 root_apfs=ufs_darwin"
→ /tmp/vv1-build/payload.bin: 19980880 bytes   exit=0
```

解析结果（XNUP，声明 19,980,880 = 实际 19,980,880，无尾随 padding）：

| # | 条目 | 大小 | sha256（前 16） |
|---|---|---|---|
| 1 | `loader.efi` | 73,216 | `58f1652c9094247d` |
| 2 | `kernel` | 15,713,184 | `cbef0d080de692c8` |
| 3 | **`ramdisk`** | **4,194,304** | `13fb98d6204744c1` |
| 4 | `cmdline` | 44 | `3a619124c559ebb0` |

- 条目数 4，顺序 `loader.efi, kernel, ramdisk, cmdline`
- **无 `usb` 条目**（oneshot）
- `ramdisk` 内容 == `work/hackios/userland/flashboot.apfs`（逐字节 True），sha256
  `13fb98d6204744c1605900165b8a968857b41537e29164e270e373c36c62c486`

### ramdisk 大小变化

| | rr1（错） | vv1（本次） |
|---|---|---|
| `ramdisk` 条目 | `root.apfs` | `flashboot.apfs` |
| 大小 | 10,702,848 B | **4,194,304 B**（−6,508,544 B，−60.8%） |
| 内容 | 卷 `redwood`，无 launchd | 卷 `Boot`，**有 launchd** |
| payload.bin | 26,489,456 B | 19,980,880 B（−6,508,576 B） |
| boot 镜像 | 21,497,856 B | 12,744,704 B（−8,753,152 B） |

`cmdline` 按任务给的字面值构造，**比 rr1 少了 ` wifi_mac=00:11:22:33:44:55`**（rr1 有）。
如果后续需要 MAC 固定，重打包时把该参数加回 `build.sh` 的 `CMDLINE` 即可。

---

## 4. VV-3：重打包（`work/runs/vv1-flashboot-ramdisk/build.sh`）

结构与 rr1 完全一致，唯一差别是 `ramdisk=` 指向 flashboot.apfs：

- kernel 段 = `gzip -n -6 ( BootShim.bin 192 B + SDM845_UEFI.fd 7,340,032 B + XNUP 19,980,880 B )`
  + 追加 1 份 DTB
- BootShim：`work/edk2/tools/BootShim/BootShim.bin`（192 B，sha `2f568306…`）
  — 任务给的 `work/hackios/tools/BootShim/BootShim.bin` **不存在**；rr1 用的就是
  `work/edk2/tools/BootShim/BootShim.bin`，故沿用（`work/hackios/prebuilt/uefi/BootShim.bin`
  是 176 B 的另一版本，未使用）
- FD：GCC5 `5c58f5ee…`（**非** CLANG38）
- header：page 2048 / base `0x10000000` / kernel·ramdisk·tags offset 0 / cmdline 空 /
  ramdisk 1 B / header_version 1 / os_version 9.0.0+2020-09 / name 空 / header_size 1648
- DTB：`work/8ud-baseline/equuleus.dtb.bak-dipper-copy`（494,189 B，sha `54dac879…`）1 份

产物：

```
work/runs/vv1-flashboot-ramdisk/
  boot-equuleus-vv1.img   12,744,704 B  sha256 1950c58b34406b215acb302a8d31fc2083a4b9e1a4a68863ed1b95aeef59fa66
  payload.bin             19,980,880 B  sha256 15a03846588c792c63f2209caa3afa5b244b1fddcbeb312bf36453a347c37035
  SDM845_UEFI.fd           7,340,032 B  sha256 5c58f5eee10fde00ad7f2a7385b5c3c5bd9c860d56ec18452b33fafa567e4311
  loader.efi                  73,216 B  sha256 58f1652c9094247d8baf246e99bfe9191447ecc9ce8cd4f7e3788dcfccb3b5a8
  cmdline.txt                 43 B      "bootcpu=7 cpus=7 ufs=2 root_apfs=ufs_darwin"
  build.sh / verify_vv1.py / verify_vv1.log / SHA256SUMS
```

（`payload.bin` 的 SHA256SUMS 记的是 `boot-equuleus-vv1.img` 与 `payload.bin`；
上面 payload 的 `15a03846…` 是镜像内 XNUP 容器，与 `payload.bin` 文件同源同长。）

kernel 段：`kernel_size` 12,739,316 B（gz 12,245,127 + DTB 494,189），
inflate 后 27,321,104 B = 192 + 7,340,032 + 19,980,880。

---

## 5. VV-4：校验（`work/runs/vv1-flashboot-ramdisk/verify_vv1.py`）

```
$ python3 work/runs/vv1-flashboot-ramdisk/verify_vv1.py ; echo exit=$?
...
RESULT: PASS (41 assertions)
exit=0
```

41 项断言全 PASS，关键几条：

- `payload[0:192] == BootShim.bin` ✓
- `payload[192:192+FD] == rebuilt GCC5 FD`，FD sha == `5c58f5ee…`，`_FVH` count == 1 ✓
- `XNUP magic right after FD`（偏移 7,340,224 = 192 + 7,340,032）✓
- 条目：`loader.efi`(73,216) + `kernel`(15,713,184) + **`ramdisk`(4,194,304)** + `cmdline`，
  exactly 4 entries，顺序固定 ✓
- **`NO 'usb' marker (one-shot image)`** ✓
- `entry ramdisk == userland/flashboot.apfs (byte-identical)` ✓
- `entry ramdisk is NOT root.apfs (10702848 B)` ✓
- `appended DTB count==1`，sha `54dac879…`，size 494,189 ✓
- header 与官方逐字段一致（`page_size 2048`、`kernel_addr/ramdisk_addr/tags_addr 0x10000000`、
  `cmdline/extra_cmdline/name` 空、`ramdisk_size 1`、`header_version 1`、`os_version` 相同、
  `header_size 1648`），且**除 size/addr/id 外 header 字节差异 = `[]`** ✓
- 镜像长度 == `2048 + align(kernel_size) + 2048` ✓
- payload 27.3 MB < `PAYLOAD_MAX_SIZE` 0x04000000（64 MB）✓

只有两处 `DIFF(content-derived)`：`kernel_size`、`id`（官方为 6,655,798 / 官方签名 id，
必然不同，不参与断言）。

---

## 6. 预期效果

```
md0 = flashboot.apfs（卷 Boot，含 /sbin/launchd = stage0）
  → kernel: BSD root: md0
  → apfs: volume 0 "Boot" … 3 files, 8 directories, 64 blocks   （不再是 485 files）
  → load_init_program: attempting to load /sbin/launchd  → 命中 → exec stage0
  → 不再出现 panic: Process 1 exec of /sbin/launchd failed, errno 2 @kern_exec.c:7154
```

---

## 7. 残余风险 / 下一步（必读）

1. **stage0 会因缺 md1 而 halt。** `userland/src/stage0.c:27` 硬编码
   `mount("apfs", "/redwood", MNT_RDONLY, "/dev/md1")`；本镜像只有 md0，
   所以 stage0 会打印 `stage0: cannot mount /dev/md1 on /redwood: …` 然后
   `reboot(RB_HALT)`。**panic 变成静默 halt**，但拿到明确诊断输出。
   这正是「方案 B3」的已知结果。
   终态需要 B4：`stage0.c` 改成先试 `/dev/md1`、再试 `/dev/md0,c=1`，并让 md0 是
   双容器（`cat flashboot.apfs root.apfs`，容器 0 `Boot`、容器 1 `redwood`）。
   本轮按任务边界**未改 stage0.c**。
2. **未刷设备**，所有结论均为静态校验；真机行为待用户在场时验证。
3. `cmdline` 无 `wifi_mac=`（任务字面值），与 rr1 的差别已在上文标注。
4. 本轮未改 `loader.c`（`no_log_write=0` 保持），未动 `platform_dipper.name` /
   `BLOCK_DARWIN_*` / `UFS_DARWIN_*`，未用 CLANG38 FD。

---

## 8. 复现

```sh
sh work/runs/vv1-flashboot-ramdisk/build.sh   # 打包 + 自动 verify，exit 0
```
