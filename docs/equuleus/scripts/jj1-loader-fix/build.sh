#!/bin/sh
# DD-1: repack a boot img in the official shape using the *GCC5 / zero-BaseTools-patch*
# UEFI FD. Header parameters are identical to work/runs/b1-official-shape/build.sh.
# Read-only on all inputs; writes only under work/runs/dd1-gcc5.
set -e
WS=${WS:-<WORKSPACE>}
OUT="$WS/work/runs/jj1-loader-fix"
TMP=${TMP:-/tmp/dd1-build}

FD="$WS/work/edk2/workspace/Build/equuleus/RELEASE_GCC5/FV/SDM845_UEFI.fd"
SHIM="$WS/work/edk2/tools/BootShim/BootShim.bin"
OFF_IMG="$WS/work/8ud-baseline/official/boot-equuleus.img"
# XNUP container (72 B, header only) is bit-identical in every earlier run (h1/m1/b1);
# carry it over from the b1 image so the payload layout stays comparable.
B1_IMG="$WS/work/runs/b1-official-shape/boot-equuleus-shape.img"

mkdir -p "$OUT" "$TMP"
test -f "$FD" -a -f "$SHIM" -a -f "$OFF_IMG" -a -f "$B1_IMG"

python3 - "$WS" "$TMP" <<'PY'
import hashlib, struct, sys, zlib
ws, tmp = sys.argv[1], sys.argv[2]

fd = open(f"{ws}/work/edk2/workspace/Build/equuleus/RELEASE_GCC5/FV/SDM845_UEFI.fd", "rb").read()
shim = open(f"{ws}/work/edk2/tools/BootShim/BootShim.bin", "rb").read()

# 72-byte XNUP trailer from b1
b1 = open(f"{ws}/work/runs/b1-official-shape/boot-equuleus-shape.img", "rb").read()
ps = struct.unpack_from("<I", b1, 36)[0]
ks = struct.unpack_from("<I", b1, 8)[0]
d = zlib.decompressobj(16 + zlib.MAX_WBITS)
p = d.decompress(b1[ps:ps + ks]) + d.flush()
xnup = p[192 + 7340032:]
assert xnup[:4] == b"XNUP" and len(xnup) == 72, (xnup[:4], len(xnup))

payload = shim + fd + xnup
open(f"{tmp}/payload.bin", "wb").write(payload)
open(f"{tmp}/xnup.bin", "wb").write(xnup)

# official ramdisk (1 B) + official DTB (dipper copy, sha 54dac879...)
off = open(f"{ws}/work/8ud-baseline/official/boot-equuleus.img", "rb").read()
ops = struct.unpack_from("<I", off, 36)[0]
rds = struct.unpack_from("<I", off, 16)[0]
oks = struct.unpack_from("<I", off, 8)[0]
open(f"{tmp}/ramdisk.bin", "wb").write(off[ops + oks:ops + oks + rds])
d2 = zlib.decompressobj(16 + zlib.MAX_WBITS)
d2.decompress(off[ops:ops + oks])
open(f"{tmp}/dtb.bin", "wb").write(d2.unused_data)

print(f"shim={len(shim)} fd={len(fd)} fd_sha256={hashlib.sha256(fd).hexdigest()}")
print(f"xnup={len(xnup)} payload={len(payload)} payload_sha256={hashlib.sha256(payload).hexdigest()}")
print(f"ramdisk={rds} dtb={len(d2.unused_data)} dtb_sha256={hashlib.sha256(d2.unused_data).hexdigest()}")
PY

# gzip -n -6 == official XFL=00 behaviour (same flags b1 used)
gzip -n -6 -c "$TMP/payload.bin" > "$TMP/kernel.bin.gz"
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
  -o "$OUT/boot-equuleus-jj1.img"

python3 "$OUT/verify_jj1.py"
cd "$OUT" && sha256sum boot-equuleus-jj1.img > SHA256SUMS