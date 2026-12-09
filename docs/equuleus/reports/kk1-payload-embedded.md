# KK-1 — 把 payload 打进 XNUP 容器

日期：2026-12-01　状态：镜像已产出，**未刷设备**

## 1. 根因确认（读源码，非猜测）

之前所有镜像（b1 / h1 / m1 / dd1 / g6）的 XNUP 容器都是 **72 B 头 + 只有 `usb` 标记，零 payload**：

```
XNUP @inflated 0x7000C0 (7340224), size field=0x40, total 72 B
entries: [('usb', 2)]
```

loader 侧的行为链（`xnuloader/loader.c`）：

1. `parse_payload()`（L2601）只校验 magic `XNUP`，容器合法 → `have_payload = 1`
2. `usb_mode` 被置 1 → `usb_start()`（L4337）被调用
3. `run_kernel()`（L2707）里 `pi.kernel == NULL` → 打印 `no kernel in payload` 并返回
4. `platform_dipper.no_log_write = 1`（L626）→ 落到 `-- held: long-press the power key to reset the phone --` 死循环（L4358）
5. 该循环**不启动 fastboot server** → `getvar` 永不回应 → 120 s 满额超时

所以「xnuloader 不响应」不是 loader 的 bug，是**镜像里没有 payload**。前提假设成立。

## 2. mkpayload.py 用法（源码 59 行，已通读）

```
mkpayload.py -o payload.bin name=file [name=file ...] [--cmdline "..."]
             [--usb] [--physbase HEX] [--rdres HEX] [--checkpoint N]
```

容器格式：

```
header : u32 magic "XNUP" (0x50554E58), u32 size (header 之后的字节数)
entries: char name[16], u32 size, u32 reserved, data 补齐到 16 字节
end    : name[0] == 0 的条目（24 B 全零）
```

条目名是**自由字符串**，`name=path` 的左边就是条目名。loader 只认这几个：
`kernel`、`ramdisk`、`cmdline`、`physbase`、`rdres`、`checkpoint`、`usb`、`timerprobe`、`idprobe`。
`loader.efi` **不是** loader 消费的条目 —— 它是 `xl enter` 路径用来把 loader 本体送进
`0xF0000000` 的（shim 只搬 XNUP，loader 自己解析 kernel/ramdisk）。

### `--usb` 是什么

**只追加一个 2 B 的 `usb` 条目（内容 `b"1\0"`），不抑制任何其他条目。** 实测：

```
mkpayload.py -o t1.bin loader.efi=$L --usb  → 72800 B [('loader.efi', 72704), ('usb', 2)]
mkpayload.py -o t2.bin loader.efi=$L        → 72760 B [('loader.efi', 72704)]
```

所以之前用 `--usb` 并不是「只生成 usb 标记」的原因；**原因是 `xl enter` 那次调用本来就只传了 `loader.efi=`，没有 kernel/ramdisk**。
`xl run` 走的是另一条路径（`--cmdline ... kernel=$K ramdisk=$rd` + `fastboot stage`），所以那条路径一直是好的 ——
它把 payload 用 `stage` 传进 RAM，不依赖镜像内嵌。

`--usb` 的语义是「loader 常驻 + 走 USB 命令通道」，即 `xl` 需要的 resident 模式。

## 3. 生成的 payload 条目清单

主镜像 `payload.bin`（26,488,984 B，含 `usb`）：

| 条目 | 大小 (B) | sha256 (前 16) |
|---|---:|---|
| `loader.efi` | 72,704 | `27a64a8e9de26db7` |
| `kernel` | 15,713,184 | `cbef0d080de692c8` |
| `ramdisk` | 10,702,848 | `dbd85334b495581f` |
| `cmdline` | 71 | `15649cd10c2a1225` |
| `usb` | 2 | `e79e418e48623569` |

`payload-oneshot.bin` 同上但去掉 `usb`（26,488,944 B）。

cmdline 内容：

```
bootcpu=7 cpus=7 ufs=2 root_apfs=ufs_darwin wifi_mac=00:11:22:33:44:55
```

前四项取自 `xl` 头部文档的默认值；MAC 取自 `work/runs/g6-b-wifi/cmdline.txt`
（`work/hackios/fw-wifi/mac` 是空的，只有 `firmware-5.bin`）。

**没有**放 `loader_return_after=`：一次性引导不需要它，避免无谓地把控制权交回。
（若之后要做 `xl` 那种「跑 N 秒回 loader」，需要把该参数加进 cmdline 重打包。）

输入文件 sha256：

- `loader.efi`：`27a64a8e9de26db7ec02bbb65683989d77e8ebdbb6b51a2ecc57b229fe525c8e`
  （注意：与 `work/runs/g6-a-conservative/loader.efi` 的 `cc4e117c…` **不同** —— 当前这份是 12-01 18:17 重建的）
- `kernel`：`cbef0d080de692c81c4f6b98c15d9998edbf1ccdeb70988ffb4741350fbfb60e`
- `root.apfs`：`dbd85334b495581f8123b8e22463fd3f525ce0fef543a0dc2d4f66bfcb48c4d3`
- FD (GCC5)：`331555d2d3f7e4361dd8d4a4ef07cce021251eaa1bc3f5f985019a2188e38d19`
- DTB：`54dac87914edea4d29377da9e3295425028f5b9bbdbfe24f58f8bf18f70fc47f`

## 4. 打包参数

与 `dd1-gcc5/build.sh` 逐字节一致，只把 XNUP 段从 72 B 换成 26.5 MB 完整容器：

```
kernel section = gzip(-n -6)( BootShim.bin(192) + SDM845_UEFI.fd(7,340,032) + XNUP(26,488,984) )
                 + 1× DTB (dipper 副本, 494,189 B, sha 54dac879…)

mkbootimg.py --header_version 1 \
  --kernel_offset 0 --ramdisk_offset 0 --tags_offset 0 \
  --os_version 9.0.0 --os_patch_level 2020-09
→ page 2048 / base 0x10000000 / cmdline 空 / ramdisk 1 B
```

## 5. 新镜像

| 镜像 | 大小 (B) | sha256 |
|---|---:|---|
| `boot-equuleus-kk1.img`（主，带 `usb`） | 21,497,856 | `b2e0a798b751831c39e37dfd91f1fb3a7746c6f523c2d994446fe6fda0a76f5e` |
| `boot-equuleus-kk1-oneshot.img`（无 `usb`） | 21,497,856 | `cb05e8e14b7069a197c44edb92139373a501f971129a9ebd55f49b1af5debe99` |

`kernel_size`：主 21,492,756 B / oneshot 21,492,745 B。容器相差 40 B（`usb` 条目 24 B 头 + 2 B 数据，补齐到 32 B，减去… 实测 26,488,984 − 26,488,944 = 40 B），gzip 后差 11 B。

## 6. 与之前镜像的对比

| 镜像 | 镜像大小 | 解压后 kernel 段 | XNUP 容器 | payload |
|---|---:|---:|---:|---:|
| official | 6,660,096 | 33,554,560 | 无 | — |
| b1 / g6 / h1 / m1 | 6,567,936 | 7,340,296 | 72 B | **0 B** |
| dd1-gcc5 | 6,676,480 | 7,340,296 | 72 B | **0 B** |
| **kk1（本次）** | **21,497,856** | **33,829,208** | **26,488,984 B** | **25.26 MB** |

payload 从 0 → 25.26 MB。镜像 6.6 MB → 21.5 MB。

## 7. 校验结果

`verify_kk1.py`：**32/32 + 6/6 断言 PASS**

- header 与官方逐字段一致，只有 `kernel_size` 与 `id`（内容派生）不同；`header bytes differing outside size/addr/id: []`
- `payload[0:192] == BootShim.bin`；`payload[192:192+7340032] == GCC5 FD`；`FD _FVH count == 1`
- `XNUP` magic 正好在 `192 + 7340032 = 7340224`
- XNUP 容器 26,488,984 B > 20 MB，`declared == available`（补齐到 16 B，无尾部填充）
- 条目 `loader.efi` / `kernel` / `ramdisk` / `cmdline` 逐字节等于输入文件
- `kernel` 头 4 B = `cf fa ed fe`（MH_MAGIC_64）
- `usb` 条目 = `b"1\x00"`
- DTB 1 份、sha `54dac879…`、494,189 B
- `len(shim)+len(fd)+len(XNUP) = 33,829,208 < PAYLOAD_MAX_SIZE (0x04000000 = 67,108,864)`

`unpack_bootimg` 独立复核（两个镜像）：`page size 2048` / `header version 1` / `os version 9.0.0` /
`ramdisk size 1` / `command line args` 空 —— 与官方一致。

## 8. 复现

```sh
sh work/runs/kk1-payload-embedded/build.sh     # 约 2 s，只读输入
```

产物（`work/runs/kk1-payload-embedded/`）：两个 `.img`、两个 `payload*.bin`、`cmdline.txt`、
`SHA256SUMS`、`build.sh`、`verify_kk1.py`。

## 9. 未做的事 / 风险

- **未刷设备**（按约束）。刷入后应先看屏幕：预期不再出现 `no kernel in payload`，
  而是 `payload entry 'kernel' size ...` 四/五行后开始跑内核。
- **主镜像用 `usb` 模式**：`usb_start()` 若在 8UD 上失败（`usb: device protocol not found` /
  `usb: start failed`），代码会继续往下走 `run_kernel()`（因为 `usb_start()` 返回 0 时 if 不成立），
  所以仍有内核可跑；但若成功则常驻等命令、不自动跑内核 —— 这是 `xl` 期望的行为。
  如果只想让它开机就跑内核，用 `boot-equuleus-kk1-oneshot.img`。
- **`loader.efi` 条目在单次引导路径下不被消费**：shim 只把整个 XNUP 搬到 `0xF0000000`，
  真正跑 loader 的是 FD 里 `FILE APPLICATION` 内嵌的那份（`XnuLoaderPkg/Binary/loader.efi`，
  与本条目同 sha）。保留它只为与 `xl enter` 的容器形状一致、且体积代价 71 KB。若后续确认无用可去掉。
- **`ramdisk` 用的是 `root.apfs`（10.7 MB）**：这是 `xl run` 的默认 `XL_RAMDISK`，挂到 `/redwood`。
  若需要大系统盘，得改用 `system.apfs` 或先 `xl ramdisk` 上传 —— 那会让容器逼近 `PAYLOAD_MAX_SIZE`。
- **cmdline 里的 MAC** 来自 `g6-b-wifi/cmdline.txt`，不是本机实时读取；换机需改。
- 之前 dd1 的 `verify_dd1.py` 断言「payload tail == 72 B XNUP」，本镜像**故意**不再满足，
  旧脚本不要拿来校验 kk1。
