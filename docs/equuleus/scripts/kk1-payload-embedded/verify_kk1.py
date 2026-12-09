#!/usr/bin/env python3
"""KK-5: assert boot-equuleus-kk1.img carries a *complete* XNUP payload.

Checks, in order:
  1. header identical to the official image except content-derived fields
  2. kernel section = gzip(BootShim + GCC5 FD + XNUP) + exactly one DTB
  3. the XNUP container after the FD is non-trivial: loader.efi, kernel, ramdisk, cmdline
  4. DTB sha256 == 54dac879..., ramdisk 1 B, page 2048, base 0x10000000
"""

import hashlib
import struct
import sys
import zlib

WS = "<WORKSPACE>"
OFF = f"{WS}/work/8ud-baseline/official/boot-equuleus.img"
NEW = f"{WS}/work/runs/kk1-payload-embedded/boot-equuleus-kk1.img"
ONESHOT = f"{WS}/work/runs/kk1-payload-embedded/boot-equuleus-kk1-oneshot.img"
FD = f"{WS}/work/edk2/workspace/Build/equuleus/RELEASE_GCC5/FV/SDM845_UEFI.fd"
SHIM = f"{WS}/work/edk2/tools/BootShim/BootShim.bin"
LOADER = f"{WS}/work/hackios/xnuloader/loader.efi"
KERNEL = (f"{WS}/work/hackios/xnu-src/xnu-8796.121.2/BUILD/obj/"
          "DEVELOPMENT_ARM64_BCM2837/mach.development.bcm2837")
ROOT = f"{WS}/work/hackios/userland/root.apfs"
OFFICIAL_DTB_SHA = "54dac87914edea4d29377da9e3295425028f5b9bbdbfe24f58f8bf18f70fc47f"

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
    """Return (entries, declared_total, available) for an XNUP container."""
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
    print(f"{'field':18}{'official':>22}{'kk1':>22}  verdict")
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
        "page_size==2048": n["page_size"] == 2048,
        "kernel_addr==0x10000000": n["kernel_addr"] == 0x10000000,
        "ramdisk_addr==0x10000000": n["ramdisk_addr"] == 0x10000000,
        "tags_addr==0x10000000": n["tags_addr"] == 0x10000000,
        "cmdline empty": n["cmdline"] == b"",
        "extra_cmdline empty": n["extra_cmdline"] == b"",
        "ramdisk_size==1": n["ramdisk_size"] == 1,
        "header_version==1": n["header_version"] == 1,
        "os_version matches official (9.0.0/2020-09)": n["os_version"] == o["os_version"],
        "name empty": n["name"] == b"",
        "payload[0:192] == BootShim.bin": payload[:len(shim)] == shim,
        "payload[192:192+FD] == GCC5 FD": payload[len(shim):xnup_at] == fd,
        "FD _FVH count==1": payload[len(shim):xnup_at].count(b"_FVH") == 1,
        "XNUP magic right after FD": xnup[:4] == b"XNUP",
        "XNUP total > 20 MB": avail > 20 * 1024 * 1024,
        "XNUP has payload (not the old 72 B header-only)": avail > 72,
        "entry loader.efi present": "loader.efi" in by_name,
        "entry loader.efi == xnuloader/loader.efi": by_name.get("loader.efi", (0, b""))[1] == loader,
        "entry kernel present": "kernel" in by_name,
        "entry kernel == mach.development.bcm2837": by_name.get("kernel", (0, b""))[1] == kern,
        "entry kernel is MH_MAGIC_64": by_name.get("kernel", (0, b"\0\0\0\0"))[1][:4] == b"\xcf\xfa\xed\xfe",
        "entry ramdisk present": "ramdisk" in by_name,
        "entry ramdisk == userland/root.apfs": by_name.get("ramdisk", (0, b""))[1] == root,
        "entry cmdline present": "cmdline" in by_name,
        "entry cmdline NUL-terminated": by_name.get("cmdline", (0, b""))[1].endswith(b"\x00"),
        "'usb' marker present (resident loader, xl-compatible)": "usb" in by_name,
        "usb marker is 2 B '1\\0'": by_name.get("usb", (0, b""))[1] == b"1\x00",
        "appended DTB count==1": tail[:4] == b"\xd0\x0d\xfe\xed" and tail.count(b"\xd0\x0d\xfe\xed") == 1,
        "appended DTB sha==official 54dac879": hashlib.sha256(tail).hexdigest() == OFFICIAL_DTB_SHA,
        "appended DTB size==494189": len(tail) == 494189,
        "kernel section padding 0x00": img[2048 + ks:2048 + ks + 731] == b"\x00" * 731,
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

    # --- variant: one-shot image, same payload minus the "usb" marker ---------------
    print("\nvariant boot-equuleus-kk1-oneshot.img:")
    oimg = open(ONESHOT, "rb").read()
    oks = struct.unpack_from("<I", oimg, 8)[0]
    oz = zlib.decompressobj(16 + zlib.MAX_WBITS)
    opay = oz.decompress(oimg[2048:2048 + oks])
    otail = oz.unused_data
    oentries, odecl, oavail = parse_xnup(opay[len(shim) + len(fd):])
    onames = {n for n, _s, _d in oentries}
    print(f"  size={len(oimg)} sha256={hashlib.sha256(oimg).hexdigest()}")
    print(f"  entries: {sorted(onames)}")
    vchecks = {
        "oneshot: no 'usb' marker": "usb" not in onames,
        "oneshot: has loader.efi": "loader.efi" in onames,
        "oneshot: has kernel": "kernel" in onames,
        "oneshot: payload > 20 MB": oavail > 20 * 1024 * 1024,
        "oneshot: DTB sha==official": hashlib.sha256(otail).hexdigest() == OFFICIAL_DTB_SHA,
        "oneshot: same shim+FD": opay[:len(shim) + len(fd)] == shim + fd,
    }
    for name, ok in vchecks.items():
        print(f"  [{'PASS' if ok else 'FAIL'}] {name}")
        if not ok:
            fails.append(name)

    if fails:
        print(f"\nRESULT: FAIL -> {fails}")
        return 1
    print("\nRESULT: PASS (complete payload embedded, header == official shape)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
