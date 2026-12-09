#!/bin/sh
# YY-1: repack the equuleus one-shot boot image so the XNUP "ramdisk" entry (which the loader
# exposes as md0) is ONE APFS container holding BOTH volumes:
#
#   [0] Boot     flashboot.apfs  -- /sbin/launchd, the 34536 B stage0 Mach-O the kernel execs
#   [1] redwood  root.apfs       -- /sbin/init, the userland root
#
# Why not `cat flashboot.apfs root.apfs`: an APFS container's size is nx_block_count in its NXSB
# superblock and its volumes are nx_fs_oid[] entries there, so appending bytes leaves a 1024-block
# container with one volume (measured: apfs-tool info showed only [0] Boot).  flashboot.apfs is
# itself several containers back to back (userland/build.sh:761), which is why it looks cat-able.
# The merge is a rebuild: mkapfs.py writes one container with both volumes
# (`mkapfs.py -o out Boot=DIR redwood=DIR`), so the volumes are extracted first.
#
# Root cause fixed in tools/apfs/mkapfs.py: nx_max_file_systems (NXSB offset 180) was
# min(100, size/512MB), which is 1 for any container under 512 MB -- the readers walk fs_oid[]
# only up to that count, so volume 1 was invisible however many volumes were written.
#
# Shape is otherwise the vv1 one-shot image: BootShim + GCC5 FD + XNUP(loader.efi, kernel,
# ramdisk, cmdline) with NO "usb" marker, gzip'd, then one appended DTB (54dac879...).
# YY-1 rebuilds flashboot.apfs with stage0.c mounting "/dev/md0,v=1" (redwood is volume 1
# of the merged container the loader exposes as md0) instead of the nonexistent /dev/md1.
# Inputs are read-only; nothing is flashed.
set -e
WS=${WS:-<WORKSPACE>}
OUT="$WS/work/runs/yy1-stage0-md0"
TMP=${TMP:-/tmp/yy1-build}

FD="$WS/work/edk2/workspace/Build/equuleus/RELEASE_GCC5/FV/SDM845_UEFI.fd"
SHIM="$WS/work/edk2/tools/BootShim/BootShim.bin"
OFF_IMG="$WS/work/8ud-baseline/official/boot-equuleus.img"
LOADER="$WS/work/hackios/xnuloader/loader.efi"
KERNEL="$WS/work/hackios/xnu-src/xnu-8796.121.2/BUILD/obj/DEVELOPMENT_ARM64_BCM2837/mach.development.bcm2837"
FLASHBOOT="$WS/work/hackios/userland/flashboot.apfs"
ROOT="$WS/work/hackios/userland/root.apfs"
DTB="$WS/work/8ud-baseline/equuleus.dtb.bak-dipper-copy"
MKAPFS="$WS/work/hackios/tools/apfs/mkapfs.py"

mkdir -p "$OUT" "$TMP"
test -f "$FD" -a -f "$SHIM" -a -f "$OFF_IMG" -a -f "$LOADER" -a -f "$KERNEL" \
	-a -f "$FLASHBOOT" -a -f "$ROOT" -a -f "$DTB"

COMBINED="$TMP/combined.apfs"

echo "== XX-1: extract both volumes out of their containers"
rm -rf "$TMP/xf" "$TMP/xr"
python3 "$OUT/extract_apfs.py" "$FLASHBOOT" 0 "$TMP/xf"
python3 "$OUT/extract_apfs.py" "$ROOT" 0 "$TMP/xr"

echo "== XX-2: rebuild ONE container with both volumes"
python3 "$MKAPFS" -z --plain fw -o "$COMBINED" Boot="$TMP/xf" redwood="$TMP/xr"
ls -l "$COMBINED"
cp "$COMBINED" "$OUT/combined.apfs"

echo "== XX-2: the container has to show both volumes to the kernel's own reader"
"$WS/work/hackios/apfs-work/apfs-tool" info "$COMBINED"

CMDLINE="bootcpu=7 cpus=7 ufs=2 root_apfs=ufs_darwin"

echo "== payload (no usb marker: one-shot), ramdisk = combined.apfs"
python3 "$WS/work/hackios/xnuloader/mkpayload.py" -o "$TMP/payload.bin" \
  loader.efi="$LOADER" \
  kernel="$KERNEL" \
  ramdisk="$COMBINED" \
  --cmdline "$CMDLINE"
cp "$TMP/payload.bin" "$OUT/payload.bin"

echo "== kernel section = gzip(BootShim + FD + XNUP) + 1 DTB"
python3 - "$WS" "$TMP" "$DTB" "$COMBINED" <<'PY'
import hashlib, sys
ws, tmp, dtb_path, combined = sys.argv[1:5]
fd = open(f"{ws}/work/edk2/workspace/Build/equuleus/RELEASE_GCC5/FV/SDM845_UEFI.fd", "rb").read()
shim = open(f"{ws}/work/edk2/tools/BootShim/BootShim.bin", "rb").read()
xnup = open(f"{tmp}/payload.bin", "rb").read()
dtb = open(dtb_path, "rb").read()
assert xnup[:4] == b"XNUP"
assert dtb[:4] == b"\xd0\x0d\xfe\xed"
open(f"{tmp}/kernel-payload.bin", "wb").write(shim + fd + xnup)
open(f"{tmp}/dtb.bin", "wb").write(dtb)
print(f"  shim={len(shim)} fd={len(fd)} xnup={len(xnup)} payload={len(shim)+len(fd)+len(xnup)}")
print(f"  fd_sha256={hashlib.sha256(fd).hexdigest()}")
print(f"  loader_sha256={hashlib.sha256(open(f'{ws}/work/hackios/xnuloader/loader.efi','rb').read()).hexdigest()}")
print(f"  combined_sha256={hashlib.sha256(open(combined,'rb').read()).hexdigest()}")
print(f"  dtb={len(dtb)} dtb_sha256={hashlib.sha256(dtb).hexdigest()}")
PY

gzip -n -6 -c "$TMP/kernel-payload.bin" > "$TMP/kernel.bin.gz"
cat "$TMP/kernel.bin.gz" "$TMP/dtb.bin" > "$TMP/kernel-section.bin"

# official ramdisk: 1 B, taken from the official image (header page 2048)
python3 - "$WS" "$TMP" <<'PY'
import struct, sys
ws, tmp = sys.argv[1:3]
off = open(f"{ws}/work/8ud-baseline/official/boot-equuleus.img", "rb").read()
ops = struct.unpack_from("<I", off, 36)[0]
rds = struct.unpack_from("<I", off, 16)[0]
oks = struct.unpack_from("<I", off, 8)[0]
open(f"{tmp}/ramdisk.bin", "wb").write(off[ops + oks:ops + oks + rds])
print(f"  ramdisk={rds} B")
PY

python3 "$WS/work/edk2/tools/mkbootimg.py" \
  --kernel "$TMP/kernel-section.bin" \
  --ramdisk "$TMP/ramdisk.bin" \
  --kernel_offset 0x00000000 \
  --ramdisk_offset 0x00000000 \
  --tags_offset 0x00000000 \
  --os_version 9.0.0 \
  --os_patch_level 2020-09 \
  --header_version 1 \
  -o "$OUT/boot-equuleus-yy1.img"

printf '%s' "$CMDLINE" > "$OUT/cmdline.txt"
cp "$FD" "$OUT/SDM845_UEFI.fd"
cp "$LOADER" "$OUT/loader.efi"
echo "== verify"
python3 "$OUT/verify_yy1.py"
cd "$OUT" && sha256sum boot-equuleus-yy1.img payload.bin combined.apfs > SHA256SUMS
