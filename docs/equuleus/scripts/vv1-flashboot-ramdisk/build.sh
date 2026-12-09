#!/bin/sh
# VV-1: repack the equuleus one-shot boot image so the XNUP "ramdisk" entry (which the loader
# exposes as md0) is flashboot.apfs instead of root.apfs.
#
# Root cause fixed here: the kernel execs /sbin/launchd from md0.  root.apfs has no launchd
# (485 files / 20 dirs, only /sbin/init) -> panic: Process 1 exec of /sbin/launchd failed,
# errno 2 @kern_exec.c:7154.  flashboot.apfs DOES carry /sbin/launchd (3 files, 8 dirs).
# root.apfs is consumed later by userland init (init.c:1460) via root_apfs=ufs_darwin, so
# dropping it from the payload does not lose the root mount.
#
# Shape is otherwise the rr1 one-shot image: BootShim + GCC5 FD + XNUP(loader.efi, kernel,
# ramdisk, cmdline) with NO "usb" marker, gzip'd, then one appended DTB (54dac879...).
# Inputs are read-only; nothing is flashed.
set -e
WS=${WS:-<WORKSPACE>}
OUT="$WS/work/runs/vv1-flashboot-ramdisk"
TMP=${TMP:-/tmp/vv1-build}

FD="$WS/work/edk2/workspace/Build/equuleus/RELEASE_GCC5/FV/SDM845_UEFI.fd"
SHIM="$WS/work/edk2/tools/BootShim/BootShim.bin"
OFF_IMG="$WS/work/8ud-baseline/official/boot-equuleus.img"
LOADER="$WS/work/hackios/xnuloader/loader.efi"
KERNEL="$WS/work/hackios/xnu-src/xnu-8796.121.2/BUILD/obj/DEVELOPMENT_ARM64_BCM2837/mach.development.bcm2837"
FLASHBOOT="$WS/work/hackios/userland/flashboot.apfs"
DTB="$WS/work/8ud-baseline/equuleus.dtb.bak-dipper-copy"

mkdir -p "$OUT" "$TMP"
test -f "$FD" -a -f "$SHIM" -a -f "$OFF_IMG" -a -f "$LOADER" -a -f "$KERNEL" -a -f "$FLASHBOOT" -a -f "$DTB"

CMDLINE="bootcpu=7 cpus=7 ufs=2 root_apfs=ufs_darwin"

echo "== payload (no usb marker: one-shot), ramdisk = flashboot.apfs"
python3 "$WS/work/hackios/xnuloader/mkpayload.py" -o "$TMP/payload.bin" \
  loader.efi="$LOADER" \
  kernel="$KERNEL" \
  ramdisk="$FLASHBOOT" \
  --cmdline "$CMDLINE"
cp "$TMP/payload.bin" "$OUT/payload.bin"

echo "== kernel section = gzip(BootShim + FD + XNUP) + 1 DTB"
python3 - "$WS" "$TMP" "$DTB" <<'PY'
import hashlib, sys
ws, tmp, dtb_path = sys.argv[1:4]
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
print(f"  flashboot_sha256={hashlib.sha256(open(f'{ws}/work/hackios/userland/flashboot.apfs','rb').read()).hexdigest()}")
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
  -o "$OUT/boot-equuleus-vv1.img"

printf '%s' "$CMDLINE" > "$OUT/cmdline.txt"
cp "$FD" "$OUT/SDM845_UEFI.fd"
cp "$LOADER" "$OUT/loader.efi"
echo "== verify"
python3 "$OUT/verify_vv1.py"
cd "$OUT" && sha256sum boot-equuleus-vv1.img payload.bin > SHA256SUMS
