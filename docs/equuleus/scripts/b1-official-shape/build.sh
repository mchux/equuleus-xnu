#!/bin/sh
# B1: rebuild boot-equuleus-shape.img (official header shape, our UEFI payload).
# Inputs are read-only; nothing is flashed.
set -e
WS=${WS:-<WORKSPACE>}
OUT="$WS/work/runs/b1-official-shape"
TMP=${TMP:-/tmp/b1-build}

mkdir -p "$OUT" "$TMP"

# --- V-1 materials -------------------------------------------------------
# 1. our UEFI payload: gunzip the kernel section of the h1/m1 image
#    (gzip stream = 6,068,920 B; the DTB that follows it is dropped)
unpack_bootimg --boot_img "$WS/work/edk2/boot-equuleus.img" --out "$TMP/h1" >/dev/null
python3 - "$TMP" <<'PY'
import sys, zlib
tmp = sys.argv[1]
d = open(f"{tmp}/h1/kernel", "rb").read()
o = zlib.decompressobj(16 + zlib.MAX_WBITS)
payload = o.decompress(d)            # 192 B BootShim + 7,340,032 B FD + 72 B XNUP
open(f"{tmp}/v-kernel-payload.bin", "wb").write(payload)
open(f"{tmp}/v-official.dtb", "wb").write(o.unused_data)   # official 494,189 B DTB
PY

# 2. official ramdisk placeholder (1 byte, 0x0a) + DTB straight from official image
unpack_bootimg --boot_img "$WS/work/8ud-baseline/official/boot-equuleus.img" --out "$TMP/off" >/dev/null
cp "$TMP/off/ramdisk" "$TMP/v-ramdisk.bin"
# the DTB written above came from our image; overwrite with the official copy
python3 - "$TMP" <<'PY'
import sys, zlib
tmp = sys.argv[1]
d = open(f"{tmp}/off/kernel", "rb").read()
o = zlib.decompressobj(16 + zlib.MAX_WBITS)
o.decompress(d)
open(f"{tmp}/v-official.dtb", "wb").write(o.unused_data)   # sha 54dac879...
PY

# 3. re-gzip payload (official XFL=00 => gzip default level 6; -n for determinism)
gzip -n -6 -c "$TMP/v-kernel-payload.bin" > "$TMP/v-kernel.bin.gz"

# 4. kernel section = gzip stream + appended DTB (same layout as official)
cat "$TMP/v-kernel.bin.gz" "$TMP/v-official.dtb" > "$TMP/v-kernel-section.bin"

# --- V-2 official-shape packaging ---------------------------------------
# Upstream invocation recovered from work/8ud-baseline/h-build.log:1248.
# No --base / --pagesize: mkbootimg.py defaults are base=0x10000000, pagesize=2048.
python3 "$WS/work/edk2/tools/mkbootimg.py" \
  --kernel "$TMP/v-kernel-section.bin" \
  --ramdisk "$TMP/v-ramdisk.bin" \
  --kernel_offset 0x00000000 \
  --ramdisk_offset 0x00000000 \
  --tags_offset 0x00000000 \
  --os_version 9.0.0 \
  --os_patch_level 2020-09 \
  --header_version 1 \
  -o "$OUT/boot-equuleus-shape.img"

python3 "$OUT/verify_shape.py"
cd "$OUT" && sha256sum boot-equuleus-shape.img > SHA256SUMS