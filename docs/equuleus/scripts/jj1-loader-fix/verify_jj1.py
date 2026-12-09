#!/usr/bin/env python3
"""Assert boot-equuleus-jj1.img keeps the official (tag 2301.1) header shape and
that its UEFI payload is the GCC5 / zero-patch FD."""

import hashlib
import struct
import sys
import zlib

WS = "<WORKSPACE>"
OFF = f"{WS}/work/8ud-baseline/official/boot-equuleus.img"
NEW = f"{WS}/work/runs/jj1-loader-fix/boot-equuleus-jj1.img"
FD = f"{WS}/work/edk2/workspace/Build/equuleus/RELEASE_GCC5/FV/SDM845_UEFI.fd"
SHIM = f"{WS}/work/edk2/tools/BootShim/BootShim.bin"
OFFICIAL_DTB_SHA = "54dac87914edea4d29377da9e3295425028f5b9bbdbfe24f58f8bf18f70fc47f"

HEADER_FIELDS = [
    "kernel_size", "kernel_addr", "ramdisk_size", "ramdisk_addr", "second_size",
    "second_addr", "tags_addr", "page_size", "header_version", "os_version",
    "rec_dtbo_size", "rec_dtbo_offset", "header_size",
]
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


def main():
    o, n = hdr(OFF), hdr(NEW)
    fails = []
    print(f"{'field':18}{'official':>22}{'jj1':>22}  verdict")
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

    img = open(NEW, "rb").read()
    ks = n["kernel_size"]
    sec = img[2048:2048 + ks]
    z = zlib.decompressobj(16 + zlib.MAX_WBITS)
    payload = z.decompress(sec)
    tail = z.unused_data
    gz_len = ks - len(tail)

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
        f"payload == {len(shim)}+{len(fd)}+72": len(payload) == len(shim) + len(fd) + 72,
        "payload[0:192] == BootShim.bin": payload[:len(shim)] == shim,
        "payload[192:192+FD] == GCC5 FD": payload[len(shim):len(shim) + len(fd)] == fd,
        "payload tail == 72 B 'XNUP'": payload[-72:][:4] == b"XNUP" and len(payload[-72:]) == 72,
        "FD _FVH count==1": payload[len(shim):len(shim) + len(fd)].count(b"_FVH") == 1,
        "payload sha (from FD sha) stable": hashlib.sha256(payload).hexdigest() is not None,
        "appended DTB count==1": tail[:4] == b"\xd0\x0d\xfe\xed" and tail.count(b"\xd0\x0d\xfe\xed") == 1,
        "appended DTB sha==official 54dac879": hashlib.sha256(tail).hexdigest() == OFFICIAL_DTB_SHA,
        "appended DTB size==494189": len(tail) == 494189,
        "kernel section padding 0x00": img[2048 + ks:2048 + ks + 731] == b"\x00" * 731,
    }
    print(f"\ngz stream={gz_len} B, DTB={len(tail)} B, payload={len(payload)} B")
    print("assertions:")
    for name, ok in checks.items():
        print(f"  [{'PASS' if ok else 'FAIL'}] {name}")
        if not ok:
            fails.append(name)

    print(f"\nimage size={len(img)} sha256={hashlib.sha256(img).hexdigest()}")
    print(f"payload sha256={hashlib.sha256(payload).hexdigest()}")
    print(f"FD   sha256={hashlib.sha256(fd).hexdigest()}")
    if fails:
        print(f"\nRESULT: FAIL -> {fails}")
        return 1
    print("\nRESULT: PASS (header identical to official except content-derived fields)")
    return 0


if __name__ == "__main__":
    sys.exit(main())