#!/usr/bin/env python3
"""VV-1: assert work/runs/vv1-flashboot-ramdisk/boot-equuleus-vv1.img ships flashboot.apfs in
the XNUP "ramdisk" slot (md0) so the kernel can exec /sbin/launchd.

Checks, in order:
  1. header identical to the official image (page 2048, base 0x10000000, offsets 0,
     cmdline empty, ramdisk 1 B, header_version 1, os_version 9.0.0/2020-09)
  2. kernel section = gzip(BootShim + GCC5 FD + XNUP) + exactly one appended DTB
  3. XNUP after the FD holds loader.efi + kernel + ramdisk + cmdline and NO "usb" marker
  4. entry ramdisk is 4194304 B and byte-identical to userland/flashboot.apfs (NOT root.apfs)
  5. the loader.efi entry is byte-identical to the rebuilt xnuloader/loader.efi
  6. the appended DTB is 54dac879... (494189 B)
Exit code 0 only when every assertion passes.
"""

import hashlib
import struct
import sys
import zlib

WS = "<WORKSPACE>"
OFF = f"{WS}/work/8ud-baseline/official/boot-equuleus.img"
NEW = f"{WS}/work/runs/vv1-flashboot-ramdisk/boot-equuleus-vv1.img"
FD = f"{WS}/work/edk2/workspace/Build/equuleus/RELEASE_GCC5/FV/SDM845_UEFI.fd"
SHIM = f"{WS}/work/edk2/tools/BootShim/BootShim.bin"
LOADER = f"{WS}/work/hackios/xnuloader/loader.efi"
KERNEL = (f"{WS}/work/hackios/xnu-src/xnu-8796.121.2/BUILD/obj/"
          "DEVELOPMENT_ARM64_BCM2837/mach.development.bcm2837")
FLASHBOOT = f"{WS}/work/hackios/userland/flashboot.apfs"
ROOT = f"{WS}/work/hackios/userland/root.apfs"
OFFICIAL_DTB_SHA = "54dac87914edea4d29377da9e3295425028f5b9bbdbfe24f58f8bf18f70fc47f"
RR1_FD_SHA = "5c58f5eee10fde00ad7f2a7385b5c3c5bd9c860d56ec18452b33fafa567e4311"
FLASHBOOT_SHA = "13fb98d6204744c1605900165b8a968857b41537e29164e270e373c36c62c486"
LOADER_SHA_PREFIX = "58f1652c"
RAMDISK_SIZE = 4194304

CONTENT_DERIVED = {"kernel_size", "id"}


def hdr(path):
    d = open(path, "rb").read(2048)

    def u32(o):
        return struct.unpack_from("<I", d, o)[0]

    return {
        "magic": d[:8],
        "kernel_size": u32(8),
        "kernel_addr": u32(12),
        "ramdisk_size": u32(16),
        "ramdisk_addr": u32(20),
        "second_size": u32(24),
        "second_addr": u32(28),
        "tags_addr": u32(32),
        "page_size": u32(36),
        "header_version": u32(40),
        "os_version": u32(44),
        "name": d[48:64].rstrip(b"\x00"),
        "cmdline": d[64:576].rstrip(b"\x00"),
        "id": d[576:608].hex(),
        "extra_cmdline": d[608:1632].rstrip(b"\x00"),
        "rec_dtbo_size": u32(1632),
        "rec_dtbo_offset": struct.unpack_from("<Q", d, 1636)[0],
        "header_size": u32(1644),
    }


def show(key, v):
    if isinstance(v, bytes):
        return repr(v)
    if isinstance(v, int) and (key.endswith("_addr") or key.endswith("_offset")):
        return hex(v)
    return str(v)


def parse_xnup(blob):
    assert blob[:4] == b"XNUP", blob[:4]
    size = struct.unpack_from("<I", blob, 4)[0]
    entries = []
    off = 8
    while off + 24 <= 8 + size:
        name, sz, _res = struct.unpack_from("<16sII", blob, off)
        if name[0] == 0:
            break
        data = blob[off + 24:off + 24 + sz]
        entries.append((name.rstrip(b"\x00").decode(), sz, data))
        off += 24 + ((sz + 15) & ~15)
    return entries, 8 + size, len(blob)


def main():
    fails = []
    o, n = hdr(OFF), hdr(NEW)
    print(f"{'field':18}{'official':>22}{'vv1':>22}  verdict")
    for k in o:
        same = o[k] == n[k]
        if not same and k not in CONTENT_DERIVED:
            fails.append(k)
        print(f"{k:18}{show(k, o[k]):>22}{show(k, n[k]):>22}  "
              f"{'OK' if same else ('DIFF(content-derived)' if k in CONTENT_DERIVED else 'MISMATCH')}")

    skip = set()
    for base, ln in [(8, 4), (12, 4), (16, 4), (20, 4), (24, 4), (28, 4), (32, 4), (576, 32)]:
        skip.update(range(base, base + ln))
    do = open(OFF, "rb").read(1632)
    dn = open(NEW, "rb").read(1632)
    stray = [i for i in range(1632) if do[i] != dn[i] and i not in skip]
    print(f"\nheader bytes differing outside size/addr/id: {stray}")
    if stray:
        fails.append("header-bytes")

    fd = open(FD, "rb").read()
    shim = open(SHIM, "rb").read()
    loader = open(LOADER, "rb").read()
    kern = open(KERNEL, "rb").read()
    fb = open(FLASHBOOT, "rb").read()
    root = open(ROOT, "rb").read()

    img = open(NEW, "rb").read()
    ks = n["kernel_size"]
    sec = img[2048:2048 + ks]
    z = zlib.decompressobj(16 + zlib.MAX_WBITS)
    payload = z.decompress(sec)
    tail = z.unused_data
    gz_len = ks - len(tail)

    xnup_at = len(shim) + len(fd)
    xnup = payload[xnup_at:]
    entries, decl_total, avail = parse_xnup(xnup)
    by_name = {name: (sz, data) for name, sz, data in entries}

    print(f"\ngz stream={gz_len} B, DTB={len(tail)} B, inflated payload={len(payload)} B")
    print(f"XNUP at {xnup_at} (192 + {len(fd)}), container {avail} B "
          f"(declared {decl_total}, trailing pad {avail - decl_total})")
    print("XNUP entries:")
    for name, sz, data in entries:
        print(f"  {name:12s} {sz:10d} B  sha256={hashlib.sha256(data).hexdigest()[:16]}")

    checks = {
        # --- 1. header shape, same as the official image -------------------------
        "page_size==2048": n["page_size"] == 2048,
        "kernel_addr==0x10000000": n["kernel_addr"] == 0x10000000,
        "ramdisk_addr==0x10000000": n["ramdisk_addr"] == 0x10000000,
        "tags_addr==0x10000000": n["tags_addr"] == 0x10000000,
        "kernel section starts at page boundary 2048 (gzip magic)": sec[:2] == b"\x1f\x8b",
        "image is exactly 2048 + align(kernel_size) + align(1 B ramdisk)":
            len(img) == 2048 + ((ks + 2047) & ~2047) + 2048,
        "cmdline empty": n["cmdline"] == b"",
        "extra_cmdline empty": n["extra_cmdline"] == b"",
        "ramdisk_size==1": n["ramdisk_size"] == 1,
        "header_version==1": n["header_version"] == 1,
        "os_version matches official (9.0.0/2020-09)": n["os_version"] == o["os_version"],
        "name empty": n["name"] == b"",
        "magic==ANDROID!": n["magic"] == b"ANDROID!",
        # --- 2. kernel section layout --------------------------------------------
        "payload[0:192] == BootShim.bin": payload[:len(shim)] == shim,
        "payload[192:192+FD] == rebuilt GCC5 FD": payload[len(shim):xnup_at] == fd,
        "FD sha256 == RR-1 build (5c58f5ee, GCC5 not CLANG38)": hashlib.sha256(fd).hexdigest() == RR1_FD_SHA,
        "FD _FVH count==1": payload[len(shim):xnup_at].count(b"_FVH") == 1,
        "XNUP magic right after FD": xnup[:4] == b"XNUP",
        "appended DTB count==1": tail[:4] == b"\xd0\x0d\xfe\xed" and tail.count(b"\xd0\x0d\xfe\xed") == 1,
        "appended DTB sha==54dac879": hashlib.sha256(tail).hexdigest() == OFFICIAL_DTB_SHA,
        "appended DTB size==494189": len(tail) == 494189,
        # --- 3. XNUP contents ----------------------------------------------------
        "entry loader.efi present": "loader.efi" in by_name,
        "entry kernel present": "kernel" in by_name,
        "entry ramdisk present": "ramdisk" in by_name,
        "entry cmdline present": "cmdline" in by_name,
        "NO 'usb' marker (one-shot image)": "usb" not in by_name,
        "exactly 4 entries": len(entries) == 4,
        "entry order == loader.efi,kernel,ramdisk,cmdline":
            [name for name, _, _ in entries] == ["loader.efi", "kernel", "ramdisk", "cmdline"],
        # --- 4. entry contents ---------------------------------------------------
        "entry loader.efi == rebuilt xnuloader/loader.efi": by_name.get("loader.efi", (0, b""))[1] == loader,
        "rebuilt loader.efi is 73216 B": len(loader) == 73216,
        f"rebuilt loader.efi sha starts {LOADER_SHA_PREFIX}":
            hashlib.sha256(loader).hexdigest().startswith(LOADER_SHA_PREFIX),
        "entry kernel == mach.development.bcm2837": by_name.get("kernel", (0, b""))[1] == kern,
        "entry kernel is 15713184 B": by_name.get("kernel", (0, b""))[0] == 15713184,
        "entry kernel is MH_MAGIC_64": by_name.get("kernel", (0, b"\0\0\0\0"))[1][:4] == b"\xcf\xfa\xed\xfe",
        # --- the point of VV-1 ---------------------------------------------------
        f"entry ramdisk size == {RAMDISK_SIZE} (flashboot.apfs)":
            by_name.get("ramdisk", (0, b""))[0] == RAMDISK_SIZE,
        "entry ramdisk == userland/flashboot.apfs (byte-identical)":
            by_name.get("ramdisk", (0, b""))[1] == fb,
        "flashboot.apfs sha==13fb98d6": hashlib.sha256(fb).hexdigest() == FLASHBOOT_SHA,
        "entry ramdisk is NOT root.apfs (10702848 B)":
            by_name.get("ramdisk", (0, b""))[1] != root,
        "entry cmdline NUL-terminated": by_name.get("cmdline", (0, b""))[1].endswith(b"\x00"),
        "entry cmdline carries ufs=2 root_apfs=ufs_darwin":
            b"root_apfs=ufs_darwin" in by_name.get("cmdline", (0, b""))[1],
        "payload fits PAYLOAD_MAX_SIZE (0x04000000)": len(shim) + len(fd) + avail < 0x04000000,
    }
    print("\nassertions:")
    for name, ok in checks.items():
        print(f"  [{'PASS' if ok else 'FAIL'}] {name}")
        if not ok:
            fails.append(name)

    print(f"\nimage size={len(img)} sha256={hashlib.sha256(img).hexdigest()}")
    print(f"payload sha256={hashlib.sha256(payload).hexdigest()}")
    print(f"XNUP  sha256={hashlib.sha256(xnup).hexdigest()}")
    print(f"FD    sha256={hashlib.sha256(fd).hexdigest()}")
    print(f"shim  sha256={hashlib.sha256(shim).hexdigest()}")
    print(f"loader sha256={hashlib.sha256(loader).hexdigest()}")
    print(f"ramdisk(flashboot) sha256={hashlib.sha256(fb).hexdigest()}")

    if fails:
        print(f"\nRESULT: FAIL -> {fails}")
        return 1
    print(f"\nRESULT: PASS ({len(checks)} assertions)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
