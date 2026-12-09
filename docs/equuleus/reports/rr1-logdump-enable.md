# RR-1 — 打开内核日志写入 `logdump`（sda16）并重打 oneshot 镜像

- 日期：2026-12-01
- 范围：改 `platform_dipper.no_log_write` 1→0、重编 `loader.efi`、重编 GCC5 FD、重打 oneshot boot 镜像并校验
- **未刷设备**，未运行 fastboot/adb，输入素材全部只读

---

## 1. 改动（1 行）

`work/hackios/xnuloader/loader.c:626`（`platform_dipper`，equuleus 走的就是这个 platform）：

```diff
@@ -623,7 +623,7 @@
 	.fb_base = 0x9D400000,
 	.midr_part = { 0x802, 0x803 },
 	.vtimer_intid = 19,      /* measured on core 0, EXP-0028 / F-017; the kernel's default is 27 */
-	.no_log_write = 1,       /* Mi 8 has a stock partition named logdump: the log would overwrite its first blocks */
+	.no_log_write = 0,       /* equuleus: enable log writing to logdump (sda16) so kernel logs survive a panic; dipper used 1 */
 };
```

- 落盘：`work/8ud-baseline/rr-no-log-write.diff`（534 B，11 行，1 个 hunk，**2 行 +/-**）
- 备份：`work/hackios/xnuloader/loader.c.bak-rr`（170,243 B，sha256 `f1aa1dd5…`）
- **只改这一处**：`platform_dipper.name`、`BLOCK_DARWIN_*`、`UFS_DARWIN_*`、`midr_part`、`vtimer_intid`、`fb_base` 全部未动（下方 §5 有二进制层面的反证）

### 二进制层面证明「只改了这一个字」

把旧 loader 从备份 FD 里解出来（`backups/SDM845_UEFI.fd-before-rr1` → LZMA FVMAIN → loader 在 0x1E01C24），
与新 `loader.efi` 逐字节比较：

| 偏移 | 旧 | 新 | 说明 |
|---|---|---|---|
| `0x80..0x83` | `33 dc 0e 6b` | `0b e2 0e 6b` | PE `TimeDateStamp`（每次编译都变，不是逻辑改动） |
| `0xb930` | `01` | `00` | **`no_log_write` 字段本身** |

只有这 3 个字节不同。`struct platform platform_dipper` 在 `.rdata` 里位于文件偏移 `0xb8e0`，字段偏移 0x50：

```
no_log_write  @0xb930 = 0        (旧: 1)
midr_part     @0xb93c = 0x802, 0x803
fb_base       @0xb934 = 0x9d400000
vtimer_intid  @0xb944 = 19
```

内层 FVMAIN 共 31,537,608 B，新旧仅差 3 B，且全部落在 loader 镜像窗口内（`all(diffs inside loader)` = True）。

---

## 2. 新 loader.efi

```
$ REFERENCE_REPO=<WORKSPACE> BUILD_UEFI=0 bash work/hackios/build-equuleus-loader-uefi.sh
exit=0
```

| 项 | 值 |
|---|---|
| 路径 | `work/hackios/xnuloader/loader.efi` |
| 大小 | **73,216 B**（旧 73,216 B，同尺寸：只改了一个立即数） |
| sha256 | **`58f1652c9094247d8baf246e99bfe9191447ecc9ce8cd4f7e3788dcfccb3b5a8`** |
| 旧 sha256（从备份 FD 解出） | `cd982fb99d113624739146376ee9e1a31bf8f1e59010e0ecfbef5cc75ffd26c3` |
| 格式 | `PE32+ executable for EFI (application), ARM64, 4 sections` |

> 注：任务里写的「预期 72,704」是更早一版（g4b 阶段）的尺寸；本次基线是 73,216 B（jj1 之后加入 fastboot 修复的版本），改后尺寸不变。

---

## 3. 新 FD（GCC5）

```
$ newgrp docker <<'EOF'
docker run --rm --network=host \
  -v <WORKSPACE>:<WORKSPACE> \
  -w <WORKSPACE>/work/edk2 \
  edk2-sdm845-build:local bash -lc "bash build.sh -d equuleus -t GCC5 --skip-rootfs-gen"
EOF
exit=0
```

- 前置：`work/hackios/xnuloader/loader.efi` → `work/packages/XnuLoaderPkg/Binary/loader.efi`（`equuleus.dsc` 用的是 `dipper.fdf.inc`，其中 `SECTION PE32 = XnuLoaderPkg/Binary/loader.efi`）
- 同路径挂载（`-v` 两侧路径相同），三个包符号链接（`XnuLoaderPkg` / `UniXNUPkg` / `DarwinBootPkg`）在容器内不断链

| 项 | 值 |
|---|---|
| 路径 | `work/edk2/workspace/Build/equuleus/RELEASE_GCC5/FV/SDM845_UEFI.fd` |
| 大小 | **7,340,032 B (0x700000, 7 MiB)** |
| sha256 | **`5c58f5eee10fde00ad7f2a7385b5c3c5bd9c860d56ec18452b33fafa567e4311`** |
| 旧 sha256 | `dd8e5d56f10b9bce859cd354fe6c00168e74951c335181300b9beae9ef097692`（备份 `work/8ud-baseline/backups/SDM845_UEFI.fd-before-rr1`） |
| 编译日志 | `error:` **0** 条；`warning:` 54 条（全部是既有的 DSC 解析器警告 `QcomCommonDsc.inc(26): Suspicious expression`） |
| 内层 FVMAIN | 31,537,608 B（LZMA@69392），**新 loader 已在内**：`inner.find(loader.efi) == 31464356` |

---

## 4. 新镜像

`work/runs/rr1-logdump/boot-equuleus-rr1.img`

| 项 | 值 |
|---|---|
| 大小 | **21,497,856 B** |
| sha256 | **`dcff86afbd8e08eb0e3485645741bab99a9e81f66758572da1879802b845a22c`** |
| payload sha256 | `667ef4be3ae7d6554afc842c230aab0dbc1a84fe513ea8bca61ff2680abefa65` |
| XNUP sha256 | `7556f1b69b5aefc9d77a54116acaca872408e69e61391aea0eb68e2a2ce5b4be` |

结构（与 kk1 oneshot 同形状，只换了 FD/loader）：

```
page 2048 | ANDROID! hdr v1 | kernel section = gzip(BootShim 192 B + FD 7,340,032 B + XNUP 26,489,456 B) | 1× DTB 494,189 B | ramdisk 1 B
```

XNUP 条目（4 个，**无 `usb`**）：

| 条目 | 大小 | sha256(前 16) |
|---|---|---|
| `loader.efi` | 73,216 | `58f1652c9094247d` |
| `kernel` | 15,713,184 | `cbef0d080de692c8` |
| `ramdisk` | 10,702,848 | `dbd85334b495581f` |
| `cmdline` | 71 | `15649cd10c2a1225` |

`cmdline`：`bootcpu=7 cpus=7 ufs=2 root_apfs=ufs_darwin wifi_mac=00:11:22:33:44:55`

构建脚本：`work/runs/rr1-logdump/build.sh`（`sh build.sh`，exit 0）

---

## 5. 校验（`work/runs/rr1-logdump/verify_rr1.py`）

```
$ python3 work/runs/rr1-logdump/verify_rr1.py
exit=0
RESULT: PASS (37 assertions)
```

关键断言（全部 PASS）：

| 断言 | 结果 |
|---|---|
| `payload[0:192] == BootShim.bin`（sha `2f568306…`） | PASS |
| `payload[192:192+FD] == 重编 GCC5 FD` | PASS |
| `FD sha256 == 5c58f5ee…`（RR-1 这次编出来的那份） | PASS |
| `FD _FVH count == 1` | PASS |
| XNUP magic 紧跟 FD（offset 7,340,224） | PASS |
| 条目 = `loader.efi` + `kernel` + `ramdisk` + `cmdline`，**恰好 4 个** | PASS |
| **无 `usb` 标记** | PASS |
| `loader.efi` 条目 == 新编 `loader.efi`（sha `58f1652c…`，73,216 B） | PASS |
| `kernel` 条目 == `mach.development.bcm2837` 且 `MH_MAGIC_64` | PASS |
| `ramdisk` 条目 == `userland/root.apfs` | PASS |
| DTB 1 份，sha `54dac87914edea4d29377da9e3295425028f5b9bbdbfe24f58f8bf18f70fc47f`，494,189 B | PASS |
| header：page 2048 / base 0x10000000×3 / cmdline 空 / extra_cmdline 空 / ramdisk_size 1 / header_version 1 / os_version 9.0.0+2020-09 | PASS |
| header 与官方镜像逐字段一致（仅 `kernel_size`/`id` 为内容派生） | PASS |
| header 前 1632 B 除 size/addr/id 外**无任何字节不同** | PASS |
| kernel section 从 page 边界 2048 开始（gzip magic `1f 8b`） | PASS |
| 镜像 = 2048 + align(kernel_size) + align(1 B ramdisk) = 21,497,856 | PASS |
| kernel section 尾部 731 B 补 0 | PASS |

> `header_version=1` 的 header 没有 `*_offset` 字段（offset 只在 v2 header 里）。offset 因此用两条间接断言代替：
> kernel section 正好从 page 0 开始、镜像长度正好等于 `2048 + align(ks) + align(rds)`，两者都 PASS。

---

## 6. 日志写入机制（panic 后怎么读）

改完之后 `PLAT->no_log_write == 0`，于是：

1. `log_write_disabled = PLAT->no_log_write`（`loader.c:4395`）→ **0**，即「允许写」；
2. `find_log_partition()`（`loader.c:261`）不再提前 `return NULL`，改为遍历 `EFI_PARTITION_INFO`，
   按名字匹配 `u"logdump"`（`#define LOG_PARTITION u"logdump"`，`loader.c:37`）并返回它的 `efi_block_io`；
3. `write_logs(klog, klog_len)`（`loader.c:337`）把「loader 自己的日志 + 内核日志」合成到 `out_buf`
   （`compose_logs`，上限 2 MiB），**按块从 LBA 0 开始写**：
   `bio->write_blocks(bio, media_id, 0, len, out_buf)` + `flush_blocks`，随后读回比对，
   在屏幕上打印 `log: N bytes written to logdump (...), read back the same|DIFFERENT`；
4. 触发点（内核侧配合 `osfmk/arm64/loader_return.c`）：
   - panic → `panic_spin_forever()` → `loader_return()`（`osfmk/kern/debug.c:1155`）
   - 内核主动返回 → `write_logs(klog, klog_len)`（`loader.c:3521`）
   - 内核挂住（心跳停 50 s）→ `write_logs(...)`（`loader.c:3429`）
   - UEFI 同步异常 / SError → `exception_handler` → `flush_log()`（`loader.c:2554`）
5. 行为变化（**重要**）：`no_log_write=0` 后，原来那两处「跑完内核就死等电源键」的分支
   （`loader.c:4419` 无 payload 时、`loader.c:4435` 内核返回后）**不再进入**，而是走到 `reboot()`。
   也就是说 panic 后机器会**自动重启**，日志留在 `sda16` 里 —— 这正是要的行为。

**读法**（recovery 里）：

```sh
# 日志从 sda16 的 LBA 0 开始，最多 2 MiB（out_buf 上限），按 4 KiB 块写
dd if=/dev/block/sda16 bs=1M count=64 of=/tmp/logdump.bin
strings -n 4 /tmp/logdump.bin | head -200

# 只要最后那次 panic（尾部往往更有用）：
dd if=/dev/block/sda16 bs=1M count=64 2>/dev/null | strings -n 4 | tail -200
```

分区表（`recovery-authoritative.md` §3）：`logdump` = **sda16**，LBA `49152..65535`（512 B 单位），
即 393,216 个 512 B 扇区 = **192 MiB 起 64 MiB**（4 K 单位 `49152..65535`，64 MiB）。
loader 从分区**偏移 0** 开始写，写的是合成日志（含 `== KERNEL LOG ==` / `== END OF LOG ==` 分隔行）。

---

## 7. 风险

| 风险 | 说明 / 缓解 |
|---|---|
| **覆盖原有 Android 日志** | `logdump` 在 Android 里被当 `/metadata` 挂（`vendor fstab: by-name/logdump /metadata ext4 …`，`dev.mnt.blk.metadata=sda16`）。loader 从 LBA 0 写最多 2 MiB，会**冲掉 `/metadata` 文件系统的头部**（superblock、group descriptor、journal 起点）。后果：Android 起来时 `/metadata` 可能 mount 失败（fstab 带 `formattable`，通常会被重新格式化，即丢失 metadata 加密密钥目录）→ **已装的 Android 侧 FBE 数据可能变得不可读**。刷这个镜像前必须先备份 `sda16`。 |
| 无 sda16 备份 | 本轮**没有** `sda16` 的镜像备份（`work/8ud-baseline/` 下只有 head/tail 与 userdata 相关片段）。刷机前请先 `dd if=/dev/block/sda16 of=... bs=1M count=64` 存到外部。 |
| 写盘路径可能被跳过 | `write_logs()` 有一道守卫：`hc_list_is_uefis()` 为假（内核把 UFS 的 UTRLBA 换成了自己的传输表且没交回）时**不写**，只打印 `log: NOT WRITTEN to logdump: UEFI's transfer list is not the one in the controller`。内核返回路径会先 `hc_take_back(...)` 尝试把 UEFI 的表放回去，所以正常 panic 路径应当能写；但「写成功」只能在真机上由那行 `log: N bytes written to logdump` 确认，**本轮无法验证**。 |
| 自动重启 | 见 §6.5：panic 后不再停在「held」循环，而是重启。若希望在真机上先看屏幕，需要另外加一个开关。 |
| FD 重编 | 重编覆盖了 `work/edk2/workspace/Build/equuleus/RELEASE_GCC5/FV/SDM845_UEFI.fd` 和 `work/edk2/boot-equuleus.img`（旧 FD 已备份到 `work/8ud-baseline/backups/SDM845_UEFI.fd-before-rr1`，sha `dd8e5d56…`） |
| 未上机 | 本轮**未刷设备、未 fastboot/adb**。镜像与 FD 的 sha 是宿主机侧证据，真机行为（能否写进 sda16、能否读出）未验证。 |

---

## 8. 产物清单

| 路径 | 大小 | 说明 |
|---|---|---|
| `work/hackios/xnuloader/loader.c` | 170,243 | 改 1 行（`no_log_write` 1→0） |
| `work/hackios/xnuloader/loader.c.bak-rr` | 170,243 | 改前备份，sha `f1aa1dd5…` |
| `work/8ud-baseline/rr-no-log-write.diff` | 534 | 1 hunk 的 diff |
| `work/hackios/xnuloader/loader.efi` | 73,216 | 新 loader，sha `58f1652c…` |
| `work/packages/XnuLoaderPkg/Binary/loader.efi` | 73,216 | 进 FD 的那份（同 sha） |
| `work/edk2/workspace/Build/equuleus/RELEASE_GCC5/FV/SDM845_UEFI.fd` | 7,340,032 | 新 FD，sha `5c58f5ee…` |
| `work/8ud-baseline/backups/SDM845_UEFI.fd-before-rr1` | 7,340,032 | 旧 FD，sha `dd8e5d56…` |
| `work/runs/rr1-logdump/build.sh` | 3,741 | 打包脚本（oneshot，无 usb） |
| `work/runs/rr1-logdump/verify_rr1.py` | 8,551 | 37 条断言，exit 0 |
| `work/runs/rr1-logdump/boot-equuleus-rr1.img` | 21,497,856 | **待刷镜像**，sha `dcff86af…` |
| `work/runs/rr1-logdump/payload.bin` | 26,489,456 | XNUP payload |
| `work/runs/rr1-logdump/{loader.efi,SDM845_UEFI.fd,cmdline.txt,SHA256SUMS}` | — | 打包用的原件副本与校验和 |
| `work/8ud-baseline/rr1-logdump-enable.md` | — | 本文件 |
