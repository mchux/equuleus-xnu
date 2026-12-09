# YY-1 — stage0 mounts the redwood volume of /dev/md0 (was /dev/md1)

**Status: done.** `stage0.c` changed, `flashboot.apfs` rebuilt, merged container and one-shot
image repacked and verified. **Nothing was flashed; no device was touched.** xx1 / vv1 images
untouched.

## 1. Where stage0.c is

```
$ find work -name 'stage0*' -type f
<WORKSPACE>/work/hackios/userland/src/stage0.c        <- the one built
<WORKSPACE>/work/hackios/userland/obj/stage0          <- build product
<WORKSPACE>/work/userland/prebuilt/userland/stage0    <- prebuilt copy (not used)
<WORKSPACE>/work/userland/userland/src/stage0.c       <- other checkout (hard link? no: own inode)
```

`work/hackios` is the tree that owns the build (`userland/build.sh`), so only its
`userland/src/stage0.c` was edited. `userland/userland/src/stage0.c` is a separate inode in a
different git checkout and was **not** touched.

`stage0.c` is a raw-syscall program (`libmini`), not a libc one: it calls
`mount("apfs", "/redwood", MNT_RDONLY, (void *)"/dev/md1")` (SYS_mount = 167,
`libmini/mini.c:165`), i.e. the mount *data* is a plain string the kernel parses. It does not
`open()` the device itself, so no open/close bookkeeping is involved — only the string matters.

Original, lines 27–28:

```c
	if (mount("apfs", "/redwood", MNT_RDONLY, (void *)"/dev/md1") != 0) {
		printf("stage0: cannot mount /dev/md1 on /redwood: %s\n", strerror(errno));
```

Only one reference to `md1` in the source (`grep -c md1` = 2, both on those two lines: the mount
and the error message). Original binary (`obj/stage0`, sha256 `b73c01ae…`) carried exactly one
`/dev/md1` string at file offset 15764.

## 2. Kernel side: what `,v=N` means

`work/hackios/xnu-src/xnu-8796.121.2/bsd/miscfs/apfs/apfs_vfsops.c`, `apfs_mount()`, 1252–1267:

```c
	/* "DEVICE[,c=N][,v=M]": the container (from 0) and the volume (by index) */
	if (error == 0) {
		char *opt = strchr(path, ',');

		while (opt != NULL) {
			char *next = strchr(opt + 1, ',');

			*opt = '\0';
			if (strncmp(opt + 1, "c=", 2) == 0) {
				container = (uint32_t)strtoul(opt + 3, NULL, 10);
			} else if (strncmp(opt + 1, "v=", 2) == 0) {
				volume = (int)strtoul(opt + 3, NULL, 10);
			} else {
				error = EINVAL;
			}
			opt = next;
		}
	}
```

Semantics, from `apfs_mount_common()` (same file, ~1136–1163):

```c
		for (i = 0; i < APFS_NX_MAX_FILE_SYSTEMS && !got; i++) {
			if (am->am_nx.fs_oid[i] == 0 || (volume >= 0 && i != (uint32_t)volume)) {
				continue;
			}
```

`v=M` is compared against `i`, the **index into the container's `nx_fs_oid[]`**, i.e. exactly the
`[N]` that `apfs-tool info` prints. Zero-based. `volume < 0` (the default, and what `/dev/md0`
alone means) = the first volume that has a root directory.

So for our container — `[0] Boot`, `[1] redwood` — **`v=1`** is right; `v=2` would match no
`fs_oid` and fall through to `apfs: no readable volume with a root directory` → EINVAL.

`c=N` is a different thing (the N-th APFS *container* on the device, walked by
`nx_block_count`); our merged container is the first and only one, so `c=0` (the default) is
correct and is left implicit.

The kernel in the image is the one that has this code: the built
`mach.development.bcm2837` (15713184 B, 16:03) contains the literals `,c=` at 0xdcab1, `,v=` at
0xdcab7, `apfs_root_c` / `apfs_root_v`, and `apfs: volume %u "%s" of container %u (at %llu MB)`
— the source tree `xnu/files/...` and `xnu-src/...` are byte-identical (`diff -q` = 0).

## 3. The change (minimal)

```diff
-	if (mount("apfs", "/redwood", MNT_RDONLY, (void *)"/dev/md1") != 0) {
-		printf("stage0: cannot mount /dev/md1 on /redwood: %s\n", strerror(errno));
+	const char *root_dev = "/dev/md0,v=1";  /* equuleus: redwood is volume 1 of md0 (was "/dev/md1") */
+
+	if (mount("apfs", "/redwood", MNT_RDONLY, (void *)root_dev) != 0) {
+		printf("stage0: cannot mount %s on /redwood: %s\n", root_dev, strerror(errno));
```

plus a comment block in the file header explaining why (one RAM disk slot in the equuleus payload,
`[0] Boot` / `[1] redwood`, `v` = `nx_fs_oid[]` index). Nothing else changed: same mount point,
same `MNT_RDONLY`, same `execve("/redwood/sbin/init")`, same `reboot(RB_HALT)` on failure.

- backup: `work/hackios/userland/src/stage0.c.bak-yy` (md5 `5b770c8a…`, the original)
- diff on disk: `work/runs/yy1-stage0-md0/stage0.c.diff` (`git diff` is empty: the file is
  whitelisted out of the repo by `.gitignore` `/*`, so `diff -u` against the backup is the
  record — it is the same 30-line unified diff)

## 4. Rebuild

`build.sh` has no per-program target (the programs are four lines in one `for` loop,
`userland/build.sh:168`), so stage0 was rebuilt with exactly the recipe's own command line:

```
source work/hackios/xnu-env.sh
export XNU_CLANG_DIR=<WORKSPACE>/work/host-bin/clang-ios/bin   # the wrapper needs it
CC="xnu-clang -arch arm64 -Os -static -nostdlib -ffreestanding -fno-stack-protector -fno-builtin -Wall -Wextra"
LD="-Wl,-e,_start -Wl,-pagezero_size,0x100000000"
$CC -Ilibmini $LD -o obj/stage0 src/stage0.c obj/mini.o obj/start.o
```

rc=0, no warnings. (A full `bash build.sh` would also rebuild `system.apfs` and the iOS-derived
trees — minutes of work and gigabytes of output for one string; the recipe line above is the
build.sh line verbatim.)

| | size | sha256 |
|---|---|---|
| stage0 before | 34536 | `b73c01ae4ac8190d1e579c15bcbad623f43c4a8c1b7e5c9ce84eaee1ef989690` |
| stage0 after | 34536 | `d5071cefb8dadf59d456594787bd160d592660bda46f6447de132c3190fe8f52` |

Same size (the new string is 12 B like `/dev/md1`; the error message got one `%s` longer, paid for
by padding). Strings in the new binary: `/dev/md0,v=1` at 15764, `stage0: cannot mount %s on
/redwood: %s` at 15791, **no** `/dev/md1` anywhere. Disassembly of `_main` confirms the pointer:
`adr x20, 0x100003d94` → the bytes at that vaddr are `/dev/md0,v=1\0`, and that is the `x3`
(mount data) argument of `bl _mount`.

`flashboot.apfs` was then rebuilt the way `build.sh:749` does it, from the extracted Boot volume
with the new `obj/stage0` as `/sbin/launchd`:

```
python3 ../tools/apfs/mkapfs.py -z --plain fw -o flashboot.boot.apfs Boot=/tmp/yy1/xf
```

| | size | sha256 |
|---|---|---|
| flashboot.apfs before | 4194304 | `13fb98d6204744c1605900165b8a968857b41537e29164e270e373c36c62c486` |
| flashboot.apfs after | 4194304 | `763ef78f09fa83a0a096d370caf9573849b8b5e20e2fbda2a638c1f38d30e0f5` |

backup: `work/hackios/userland/flashboot.apfs.bak-yy`. Still one container, 1024 blocks, one
volume `[0] Boot` (3 files, 8 dirs) — the same shape `build.sh` produces for `CRYPTEXES=flash`
with no cryptex image. Census of the Boot volume differs from the old one in exactly the two lines
that must differ: `/sbin/launchd` content hash and the inflate byte count (3822 → 3828 B in).

## 5. Merged container and image

`work/runs/yy1-stage0-md0/build.sh` is the xx1 recipe with the new flashboot.apfs as input and its
own output names; `Boot=` from the rebuilt flashboot, `redwood=` from the unchanged
`root.apfs` (`dbd85334…`).

```
python3 ../tools/apfs/mkapfs.py -z --plain fw -o combined.apfs Boot=/tmp/yy1-build/xf redwood=/tmp/yy1-build/xr
```

- `combined.apfs` 10969088 B, sha256 `3ace4c2c63fa47708c785a2b404c4671353310e5c6401f268ee4cc769a26769e`
  - NXSB: block_size 4096, `nx_block_count` 2678 (= file size), `nx_max_file_systems` 2,
    `nx_fs_oid` = [1028, 1030, 0, 0] → **2 volumes**
  - `apfs-tool info`: `[0] Boot` (3 files, 8 dirs) and `[1] redwood` (485 files, 20 dirs, 1 symlink)
- payload: `mkpayload.py` with loader.efi + kernel + `ramdisk=combined.apfs` + cmdline
  `bootcpu=7 cpus=7 ufs=2 root_apfs=ufs_darwin`, **no `usb` marker** (one-shot)
- kernel section: `gzip(BootShim 192 + FD 7340032 + XNUP 26755664)` + one appended DTB; the
  gzip'd section is 21164558 B, then DTB 494189 B
- `boot-equuleus-yy1.img` 21663744 B,
  sha256 `1d438db89e17682ff399d411b70dabcdb46ed74b98588358e6888e4f9115c636`
- `payload.bin` sha256 `e9fb5819c2e9e93ffc27fd78f4a93c5ef1bcd772623829ca0b83f523a2d8e05a`
  (`SHA256SUMS` in the run directory)

## 6. Verification — `work/runs/yy1-stage0-md0/verify_yy1.py`, **59/59 PASS, rc=0**

Same assertion set as `verify_xx1.py`, with the flashboot hash updated to the rebuilt one and four
new assertions on the stage0 inside the image. Highlights:

```
header: page_size 2048, kernel/ramdisk/tags addr 0x10000000, ramdisk_size 1, header_version 1,
        os_version 9.0.0/2020-09, name/cmdline/extra_cmdline empty, header_size 1648
        header bytes differing outside size/addr/id: []          <- identical shape to official
kernel section: BootShim, FD (5c58f5ee… GCC5, one _FVH), XNUP right after FD,
        exactly one DTB, sha 54dac879…, 494189 B
XNUP: 4 entries in order loader.efi, kernel, ramdisk, cmdline; NO "usb"
        loader.efi 73216 B == rebuilt xnuloader/loader.efi (58f1652c…)
        kernel 15713184 B, MH_MAGIC_64
        ramdisk 10969088 B == combined.apfs, byte-identical
combined.apfs: NXSB ok, nx_block_count covers every byte, nx_max_file_systems 2, fs_oid 2 entries,
        apfs-tool lists [0] Boot and [1] redwood
        vol0 /sbin/launchd 34536 B, sha256 == d5071cef… (the new stage0)   <-- new
        vol0 /sbin/launchd carries "/dev/md0,v=1"                          <-- new
        vol0 /sbin/launchd does NOT carry "/dev/md1"                       <-- new
        vol1 /sbin/init 52256 B present and readable                       <-- new check on root
        vol0 census == rebuilt flashboot.apfs census
        vol1 census == root.apfs census (root.apfs untouched, dbd85334…)
```

Independent re-read of the image's own copy of stage0 (`apfs-tool cat combined.apfs
/sbin/launchd`, vol 0): 34536 B, sha256 `d5071cef…`, `strings` shows `/dev/md0,v=1` and no
`/dev/md1`; `llvm-objdump -d` shows `_main` loading `adr x20, 0x100003d94` into the mount-data
argument, and those bytes are `/dev/md0,v=1\0`.

`/sbin/init` on vol 1: mode 100755, uid/gid 0, decmpfs type 4, uncompressed 52256 B.

Images xx1 and vv1 were not written: `boot-equuleus-xx1.img` still 21663744 B /
`89b32692976aa685b31e70123e2f8f4783e47cbf3a797cd711256ed4af353ebf`, vv1 untouched.

## 7. Expected effect

```
loader: XNUP ramdisk (combined.apfs) -> md0, two volumes
kernel: root = Boot (md0, v=-1 -> first volume with a root dir = [0] Boot); /sbin/launchd = stage0
stage0: mount("apfs", "/redwood", MNT_RDONLY, "/dev/md0,v=1")
        -> apfs_mount splits "md0" + v=1, looks up /dev/md0, apfs_mount_common(container 0,
           volume 1) -> "apfs: volume 1 "redwood" of container 0 (at 0 MB): 485 files, ..."
        -> execve("/redwood/sbin/init") -> userland
```

Previously: `/dev/md1` does not exist in a one-ramdisk payload → `vnode_lookup` ENOENT →
`stage0: cannot mount /dev/md1 on /redwood: No such file or directory` → `reboot(RB_HALT)`.

Not yet exercised: the boot itself (no flash, no QEMU run). The remaining unknown is downstream of
this fix — whether `redwood`'s `/sbin/init` is happy being mounted from a merged container at
`/redwood` rather than as the second RAM disk; nothing about that changed here.
