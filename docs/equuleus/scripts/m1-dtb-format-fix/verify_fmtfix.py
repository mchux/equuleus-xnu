#!/usr/bin/env python3
"""M1: verify the candidate image against the ROM build's own boot image (structural diff)."""
import struct, zlib, hashlib, sys, os

ROOT = '<WORKSPACE>'
CAND = os.path.join(ROOT, 'work/runs/m1-dtb-format-fix/boot-equuleus-fmtfix.img')
VEND = os.path.join(ROOT, 'work/8ud-baseline/boot-backup.img')
BUILD = os.path.join(ROOT, 'rom/evolution-17/out/target/product/equuleus/obj/KERNEL_OBJ/arch/arm64/boot/Image.gz-dtb')

def hdr(path):
    d = open(path, 'rb').read()
    ps = struct.unpack_from('<I', d, 36)[0]
    f = {}
    f['magic'] = d[:8]
    for off, name in [(8, 'kernel_size'), (12, 'kernel_addr'), (16, 'ramdisk_size'), (20, 'ramdisk_addr'),
                      (24, 'second_size'), (28, 'second_addr'), (32, 'tags_addr'), (36, 'page_size'),
                      (40, 'header_version'), (44, 'os_version')]:
        f[name] = struct.unpack_from('<I', d, off)[0]
    f['name'] = d[48:64].split(b'\0')[0]
    f['cmdline'] = d[64:64 + 512].split(b'\0')[0]
    f['id'] = d[576:608]
    f['extra_cmdline'] = d[608:1632].split(b'\0')[0]
    f['recovery_dtbo_size'] = struct.unpack_from('<I', d, 1632)[0]
    f['recovery_dtbo_offset'] = struct.unpack_from('<Q', d, 1636)[0]
    f['header_size'] = struct.unpack_from('<I', d, 1644)[0]
    f['_data'] = d
    return f

v = hdr(VEND)
c = hdr(CAND)
print('--- header field diff (candidate vs ROM build boot.img) ---')
same = True
for k in ['magic', 'kernel_addr', 'ramdisk_addr', 'second_size', 'second_addr', 'tags_addr',
          'page_size', 'header_version', 'os_version', 'name', 'cmdline', 'extra_cmdline',
          'recovery_dtbo_size', 'recovery_dtbo_offset', 'header_size']:
    ok = v[k] == c[k]
    same &= ok
    print('%-20s vendor=%s cand=%s %s' % (k, v[k], c[k], 'OK' if ok else 'DIFF'))
print('kernel_size         vendor=%d cand=%d (expected differ)' % (v['kernel_size'], c['kernel_size']))
print('ramdisk_size        vendor=%d cand=%d' % (v['ramdisk_size'], c['ramdisk_size']))
print('header bytes id      vendor=%s cand=%s' % (v['id'].hex(), c['id'].hex()))
print('non-size fields identical:', same)

# header page byte-compare excluding kernel_size(8:12), ramdisk_size(16:20), id(576:608)
def masked(d):
    b = bytearray(d[:4096])
    b[8:12] = b'\0' * 4; b[16:20] = b'\0' * 4; b[576:608] = b'\0' * 32
    return bytes(b)
print('header page identical (sizes+id masked):', masked(v['_data']) == masked(c['_data']))

# ---- kernel segment: gzip + 18 DTBs ----
d = c['_data']
ps = c['page_size']; ks = c['kernel_size']; rs = c['ramdisk_size']
kern = d[ps:ps + ks]
dec = zlib.decompressobj(31)
payload = dec.decompress(kern) + dec.flush()
gz_used = len(kern) - len(dec.unused_data)
h1 = open(os.path.join(ROOT, 'work/runs/h1-real-dtb/boot-equuleus.img'), 'rb').read()
h1ks = struct.unpack_from('<I', h1, 8)[0]
h1gz = h1[2048:2048 + h1ks]
hd = zlib.decompressobj(31); h1payload = hd.decompress(h1gz) + hd.flush()
h1used = len(h1gz) - len(hd.unused_data)
print('kernel seg: gz_stream=%d (h1 %d, identical=%s) payload=%d (h1 %d, identical=%s)' % (
    gz_used, h1used, kern[:gz_used] == h1gz[:h1used], len(payload), len(h1payload), payload == h1payload))
open('/tmp/cand_payload.bin', 'wb').write(payload)

tail = kern[gz_used:]
pos = 0; idx = 0; rows = []
while pos < len(tail):
    assert tail[pos:pos + 4] == b'\xd0\x0d\xfe\xed', 'no magic at %d' % pos
    tot = struct.unpack_from('>I', tail, pos + 4)[0]
    blob = tail[pos:pos + tot]
    rows.append((idx, gz_used + pos, pos, tot, hashlib.sha256(blob).hexdigest()))
    pos += tot; idx += 1
print('DTB count in candidate:', idx, 'tail bytes consumed:', pos, '== len(tail):', pos == len(tail))

# ---- compare with the ROM build's own dtb list from Image.gz-dtb ----
raw = open(BUILD, 'rb').read()
dz = zlib.decompressobj(31); dz.decompress(raw)
vt = raw[len(raw) - len(dz.unused_data):]
vpos = 0; vind = []
while vpos < len(vt):
    t = struct.unpack_from('>I', vt, vpos + 4)[0]
    vind.append((vpos, t, hashlib.sha256(vt[vpos:vpos + t]).hexdigest()))
    vpos += t
print('ROM build Image.gz-dtb dtb count:', len(vind))
mismatch = [i for i, (_, _, _, t, h) in enumerate(rows) if (vind[i][1], vind[i][2]) != (t, h)]
print('per-DTB (size,sha256) mismatches vs ROM build:', mismatch or 'none')

BUILDDTS = os.path.join(ROOT, 'rom/evolution-17/out/target/product/equuleus/obj/KERNEL_OBJ/arch/arm64/boot/dts/qcom')
names = sorted(os.listdir(BUILDDTS))
bysha = {}
for n in names:
    if n.endswith('.dtb'):
        p = os.path.join(BUILDDTS, n)
        bysha[hashlib.sha256(open(p, 'rb').read()).hexdigest()] = n
print('\nidx  off_in_kernel  size     sha256(16)      build .dtb')
for i, abs_off, t_off, t, h in rows:
    print('%2d   %10d   %7d  %s  %s' % (i, abs_off, t, h[:16], bysha.get(h, '*** NO MATCH ***')))

# ---- board-id 0x4f rows ----
sys.path.insert(0, '/tmp')
from fdt import parse
print('\nboard_id=0x4f / msm-id entries:')
for i, abs_off, t_off, t, h in rows:
    info = parse(data=tail[t_off:t_off + t])
    b = info['props'].get(':qcom,board-id')
    if b and b[0] == '0x4f':
        print('  idx=%d size=%d model=%s msm-id=%s sha256=%s' % (
            i, t, info['props'].get(':model'), info['props'].get(':qcom-msm-id') or info['props'].get(':qcom,msm-id'), h))
print('\ncandidate sha256:', hashlib.sha256(d).hexdigest())
print('candidate size:', len(d))