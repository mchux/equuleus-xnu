#!/bin/sh
# KK-1: repack the boot image with a *complete* XNUP payload inside the container.
#
# Earlier images (b1/h1/m1/dd1) carried a 72-byte XNUP container holding only the "usb"
# marker and no payload at all. parse_payload() accepted it (magic is valid), so
# have_payload==1; usb_start() then either took over or failed, and run_kernel() printed
# "no kernel in payload" and returned. platform_dipper has no_log_write=1, so the loader
# dropped into its "-- held: long-press the power key to reset the phone --" loop, which
# never starts the fastboot server -- hence the 120 s getvar timeouts.
#
# This build puts the real payload in. Two variants:
#   boot-equuleus-kk1.img        + "usb" marker: loader stays resident and answers fastboot
#                                (xl-compatible; this is the one to flash)
#   boot-equuleus-kk1-oneshot.img  no marker: runs the embedded kernel, then holds
#
# Inputs are read-only; nothing is flashed. Header parameters are identical to dd1-gcc5.
set -e
WS=${WS:-<WORKSPACE>}
OUT="$WS/work/runs/kk1-payload-embedded"
TMP=${TMP:-/tmp/kk1-build}

FD="$WS/work/edk2/workspace/Build/equuleus/RELEASE_GCC5/FV/SDM845_UEFI.fd"
SHIM="$WS/work/edk2/tools/BootShim/BootShim.bin"
OFF_IMG="$WS/work/8ud-baseline/official/boot-equuleus.img"
LOADER="$WS/work/hackios/xnuloader/loader.efi"
KERNEL="$WS/work/hackios/xnu-src/xnu-8796.121.2/BUILD/obj/DEVELOPMENT_ARM64_BCM2837/mach.development.bcm2837"
ROOT="$WS/work/hackios/userland/root.apfs"

mkdir -p "$OUT" "$TMP"
test -f "$FD" -a -f "$SHIM" -a -f "$OFF_IMG" -a -f "$LOADER" -a -f "$KERNEL" -a -f "$ROOT"

# --- KK-2: complete payload (mkpayload.py, same shape xl uses) -------------------------
# cmdline: xl's documented default set (xl header: bootcpu=7, cpus=7, ufs=2, root_apfs=ufs_darwin)
# plus the radio MAC recorded for this phone in work/runs/g6-b-wifi/cmdline.txt.
CMDLINE="bootcpu=7 cpus=7 ufs=2 root_apfs=ufs_darwin wifi_mac=00:11:22:33:44:55"

build_payload() { # build_payload <outfile> [--usb]
	out=$1; shift
	python3 "$WS/work/hackios/xnuloader/mkpayload.py" -o "$out" \
	  loader.efi="$LOADER" \
	  kernel="$KERNEL" \
	  ramdisk="$ROOT" \
	  --cmdline "$CMDLINE" "$@"
}

build_image() { # build_image <xnup> <out.img>
	xnup_file=$1; img_out=$2
	python3 - "$WS" "$TMP" "$xnup_file" "$img_out" <<'PY'
import hashlib, struct, sys, zlib
ws, tmp, xnup_file, img_out = sys.argv[1:5]

fd = open(f"{ws}/work/edk2/workspace/Build/equuleus/RELEASE_GCC5/FV/SDM845_UEFI.fd", "rb").read()
shim = open(f"{ws}/work/edk2/tools/BootShim/BootShim.bin", "rb").read()
xnup = open(xnup_file, "rb").read()
assert xnup[:4] == b"XNUP"

payload = shim + fd + xnup
open(f"{tmp}/kernel-payload.bin", "wb").write(payload)

# official ramdisk (1 B) + official DTB (dipper copy, sha 54dac879...)
off = open(f"{ws}/work/8ud-baseline/official/boot-equuleus.img", "rb").read()
ops = struct.unpack_from("<I", off, 36)[0]
rds = struct.unpack_from("<I", off, 16)[0]
oks = struct.unpack_from("<I", off, 8)[0]
open(f"{tmp}/ramdisk.bin", "wb").write(off[ops + oks:ops + oks + rds])
d2 = zlib.decompressobj(16 + zlib.MAX_WBITS)
d2.decompress(off[ops:ops + oks])
open(f"{tmp}/dtb.bin", "wb").write(d2.unused_data)

print(f"  shim={len(shim)} fd={len(fd)} xnup={len(xnup)} payload={len(payload)}")
print(f"  fd_sha256={hashlib.sha256(fd).hexdigest()}")
print(f"  payload_sha256={hashlib.sha256(payload).hexdigest()}")
print(f"  dtb={len(d2.unused_data)} dtb_sha256={hashlib.sha256(d2.unused_data).hexdigest()}")
PY

	gzip -n -6 -c "$TMP/kernel-payload.bin" > "$TMP/kernel.bin.gz"
	cat "$TMP/kernel.bin.gz" "$TMP/dtb.bin" > "$TMP/kernel-section.bin"

	python3 "$WS/work/edk2/tools/mkbootimg.py" \
	  --kernel "$TMP/kernel-section.bin" \
	  --ramdisk "$TMP/ramdisk.bin" \
	  --kernel_offset 0x00000000 \
	  --ramdisk_offset 0x00000000 \
	  --tags_offset 0x00000000 \
	  --os_version 9.0.0 \
	  --os_patch_level 2020-09 \
	  --header_version 1 \
	  -o "$img_out"
}

echo "== primary: resident loader (usb marker, xl-compatible)"
build_payload "$TMP/payload.bin" --usb
build_image "$TMP/payload.bin" "$OUT/boot-equuleus-kk1.img"
cp "$TMP/payload.bin" "$OUT/payload.bin"

echo "== variant: one-shot (no usb marker)"
build_payload "$TMP/payload-oneshot.bin"
build_image "$TMP/payload-oneshot.bin" "$OUT/boot-equuleus-kk1-oneshot.img"
cp "$TMP/payload-oneshot.bin" "$OUT/payload-oneshot.bin"

printf '%s' "$CMDLINE" > "$OUT/cmdline.txt"
python3 "$OUT/verify_kk1.py"
cd "$OUT" && sha256sum boot-equuleus-kk1.img boot-equuleus-kk1-oneshot.img \
  payload.bin payload-oneshot.bin > SHA256SUMS
