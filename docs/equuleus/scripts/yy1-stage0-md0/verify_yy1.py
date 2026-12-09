#!/usr/bin/env python3
"""YY-1: assert work/runs/yy1-stage0-md0/boot-equuleus-yy1.img ships ONE APFS container
holding BOTH volumes in the XNUP "ramdisk" slot (md0): [0] Boot with /sbin/launchd and
[1] redwood with /sbin/init, and that the stage0 in [0] mounts "/dev/md0,v=1" (was /dev/md1,
which the one-ramdisk payload does not have).

Checks, in order:
  1. header identical to the official image (page 2048, base 0x10000000, offsets 0,
     cmdline empty, ramdisk 1 B, header_version 1, os_version 9.0.0/2020-09)
  2. kernel section = gzip(BootShim + GCC5 FD + XNUP) + exactly one appended DTB
  3. XNUP after the FD holds loader.efi + kernel + ramdisk + cmdline and NO "usb" marker
  4. the ramdisk entry is byte-identical to work/runs/yy1-stage0-md0/combined.apfs
  5. that container's NXSB says nx_block_count covers every byte and nx_max_file_systems covers
     every volume, and apfs-tool (the kernel's own apfs_lib) lists BOTH volumes
  6. each volume's census is byte-identical to the census of the image it came from
     (Boot <- flashboot.apfs, redwood <- root.apfs)
  7. the loader.efi entry is byte-identical to the rebuilt xnuloader/loader.efi
  8. the appended DTB is 54dac879... (494189 B)
Exit code 0 only when every assertion passes.
"""

import hashlib
import os
import struct
import subprocess
import sys
import zlib

WS = "<WORKSPACE>"
OUT = f"{WS}/work/runs/yy1-stage0-md0"
OFF = f"{WS}/work/8ud-baseline/official/boot-equuleus.img"
NEW = f"{OUT}/boot-equuleus-yy1.img"
COMBINED = f"{OUT}/combined.apfs"
FD = f"{WS}/work/edk2/workspace/Build/equuleus/RELEASE_GCC5/FV/SDM845_UEFI.fd"
SHIM = f"{WS}/work/edk2/tools/BootShim/BootShim.bin"
LOADER = f"{WS}/work/hackios/xnuloader/loader.efi"
KERNEL = (f"{WS}/work/hackios/xnu-src/xnu-8796.121.2/BUILD/obj/"
          "DEVELOPMENT_ARM64_BCM2837/mach.development.bcm2837")
FLASHBOOT = f"{WS}/work/hackios/userland/flashboot.apfs"
ROOT = f"{WS}/work/hackios/userland/root.apfs"
TOOL = f"{WS}/work/hackios/apfs-work/apfs-tool"

OFFICIAL_DTB_SHA = "54dac87914edea4d29377da9e3295425028f5b9bbdbfe24f58f8bf18f70fc47f"
RR1_FD_SHA = "5c58f5eee10fde00ad7f2a7385b5c3c5bd9c860d56ec18452b33fafa567e4311"
LOADER_SHA_PREFIX = "58f1652c"
FLASHBOOT_SHA = "763ef78f09fa83a0a096d370caf9573849b8b5e20e2fbda2a638c1f38d30e0f5"  # rebuilt with the new stage0
STAGE0_SHA = "d5071cefb8dadf59d456594787bd160d592660bda46f6447de132c3190fe8f52"
ROOT_SHA = "dbd85334b495581f8123b8e22463fd3f525ce0fef543a0dc2d4f66bfcb48c4d3"
LAUNCHD_SIZE = 34536
INIT_SIZE = 52256
COMBINED_SIZE = 10969088
COMBINED_SHA = "see SHA256SUMS"          # content-derived: printed, not asserted against a constant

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


def census(image, volume):
    env = dict(os.environ, APFS_TOOL_VOLUME=str(volume))
    return subprocess.run([TOOL, "census", image], capture_output=True,
                          env=env, check=True).stdout


def stat_file(image, volume, path):
    env = dict(os.environ, APFS_TOOL_VOLUME=str(volume))
    r = subprocess.run([TOOL, "stat", image, path], capture_output=True,
                       env=env, check=False)
    return r.returncode, r.stdout.decode("utf-8", "replace")


def main():
    fails = []
    o, n = hdr(OFF), hdr(NEW)
    print(f"{'field':18}{'official':>22}{'yy1':>22}  verdict")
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
    comb = open(COMBINED, "rb").read()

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

    # --- the container the ramdisk entry carries ------------------------------
    bc = struct.unpack_from("<Q", comb, 40)[0]
    bs = struct.unpack_from("<I", comb, 36)[0]
    maxfs = struct.unpack_from("<I", comb, 180)[0]
    fs_oid = [struct.unpack_from("<Q", comb, 184 + 8 * i)[0] for i in range(4)]
    nonzero = [x for x in fs_oid if x]
    info = subprocess.run([TOOL, "info", COMBINED], capture_output=True, check=True).stdout.decode()
    print("\ncombined.apfs NXSB:")
    print(f"  magic={comb[32:36]!r} block_size={bs} nx_block_count={bc} "
          f"-> {bc * bs} B (file is {len(comb)} B)")
    print(f"  nx_max_file_systems={maxfs}  nx_fs_oid={fs_oid}")
    print(f"  volumes in fs_oid[]: {len(nonzero)}")
    print("\napfs-tool info combined.apfs:")
    for line in info.splitlines():
        print("  " + line)

    vol_lines = [l for l in info.splitlines() if l.startswith("  [")]
    rc_l, out_l = stat_file(COMBINED, 0, "/sbin/launchd")
    rc_i, out_i = stat_file(COMBINED, 1, "/sbin/init")
    print(f"\nvol0 /sbin/launchd: rc={rc_l} "
          f"{'uncompressed %d' % LAUNCHD_SIZE if f'uncompressed {LAUNCHD_SIZE}' in out_l else 'MISSING'}")
    print(f"vol1 /sbin/init:    rc={rc_i} "
          f"{'uncompressed %d' % INIT_SIZE if f'uncompressed {INIT_SIZE}' in out_i else 'MISSING'}")

    # census equality: each volume against the image it was extracted from
    v0_same = census(COMBINED, 0) == census(FLASHBOOT, 0)
    v1_same = census(COMBINED, 1) == census(ROOT, 0)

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
        # --- the point of XX-1: one container, both volumes ----------------------
        f"entry ramdisk size == {COMBINED_SIZE} (combined.apfs)":
            by_name.get("ramdisk", (0, b""))[0] == COMBINED_SIZE,
        "entry ramdisk == work/runs/yy1-stage0-md0/combined.apfs (byte-identical)":
            by_name.get("ramdisk", (0, b""))[1] == comb,
        "vol0 /sbin/launchd sha256 == the new stage0 (d5071cef)":
            hashlib.sha256(subprocess.run([TOOL, "cat", COMBINED, "/sbin/launchd"],
                capture_output=True, check=True,
                env=dict(os.environ, APFS_TOOL_VOLUME="0")).stdout).hexdigest() == STAGE0_SHA,
        "vol0 /sbin/launchd carries \"/dev/md0,v=1\"":
            b"/dev/md0,v=1" in subprocess.run([TOOL, "cat", COMBINED, "/sbin/launchd"],
                capture_output=True, check=True,
                env=dict(os.environ, APFS_TOOL_VOLUME="0")).stdout,
        "vol0 /sbin/launchd does NOT carry \"/dev/md1\"":
            b"/dev/md1" not in subprocess.run([TOOL, "cat", COMBINED, "/sbin/launchd"],
                capture_output=True, check=True,
                env=dict(os.environ, APFS_TOOL_VOLUME="0")).stdout,
        "entry ramdisk is NOT flashboot.apfs alone (4194304 B)":
            by_name.get("ramdisk", (0, b""))[1] != fb,
        "entry ramdisk is NOT root.apfs alone (10702848 B)":
            by_name.get("ramdisk", (0, b""))[1] != root,
        "combined.apfs NXSB magic": comb[32:36] == b"NXSB",
        "combined.apfs nx_block_count covers every byte": bc * bs == len(comb),
        "combined.apfs nx_max_file_systems covers every volume": maxfs >= len(nonzero),
        "combined.apfs nx_fs_oid has exactly 2 volumes": len(nonzero) == 2,
        "combined.apfs nx_block_count > 1024 (not a cat of flashboot.apfs)": bc > 1024,
        # --- 5. both volumes readable by the kernel's own reader -----------------
        "apfs-tool info lists exactly 2 volumes": len(vol_lines) == 2,
        "apfs-tool volume [0] is Boot": any("[0] Boot" in l for l in vol_lines),
        "apfs-tool volume [1] is redwood": any("[1] redwood" in l for l in vol_lines),
        f"vol0 /sbin/launchd present, {LAUNCHD_SIZE} B":
            rc_l == 0 and f"uncompressed {LAUNCHD_SIZE}" in out_l,
        f"vol1 /sbin/init present, {INIT_SIZE} B":
            rc_i == 0 and f"uncompressed {INIT_SIZE}" in out_i,
        "vol0 census == flashboot.apfs census": v0_same,
        "vol1 census == root.apfs census": v1_same,
        # --- 6. the inputs are the ones named in the task ------------------------
        "flashboot.apfs sha==763ef78f (rebuilt with the new stage0)": hashlib.sha256(fb).hexdigest() == FLASHBOOT_SHA,
        "root.apfs sha==dbd85334": hashlib.sha256(root).hexdigest() == ROOT_SHA,
        # --- 7. cmdline ----------------------------------------------------------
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
    print(f"combined size={len(comb)} sha256={hashlib.sha256(comb).hexdigest()}")
    print(f"payload size={len(open(f'{OUT}/payload.bin','rb').read())} B")
    if fails:
        print(f"\nFAILED: {len(fails)} check(s): {fails}")
        return 1
    print("\nALL CHECKS PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
