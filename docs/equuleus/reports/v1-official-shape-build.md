# V1 — 把 UEFI 打成官方形状（实验 B，仅生成、不刷写）

- 产物：`work/runs/b1-official-shape/boot-equuleus-shape.img`
- 大小 **6,567,936 B**，sha256 `569c927fd636b33a599e0763c72e68b57a027da1453d2e14d88943c0270c7339`
- 方法：`mkbootimg`（官方上游同一条调用），**未**走 header_patch 兜底路径
- 校验：`work/runs/b1-official-shape/verify_shape.py` → 全部 PASS，exit 0
- 详细构建信息：`work/runs/b1-official-shape/BUILD-INFO.md`

## 1. 素材来源（全部只读，先校验后用）

| 素材 | 取自 | 大小 | sha256 |
|---|---|---|---|
| UEFI payload | `work/edk2/boot-equuleus.img` kernel 段 gunzip（= m1 的 payload，逐字节相同，已实测）| 7,340,296 B | `0a7d0c56a6b630abfbef80f0ff58a5eca184a7d18bf7d4fccc504e15dd857292` |
| 追加 DTB | 官方镜像 kernel 段尾部 gzip 之后的 494,189 B | 494,189 B | `54dac87914edea4d29377da9e3295425028f5b9bbdbfe24f58f8bf18f70fc47f` |
| ramdisk 占位 | 官方镜像 ramdisk 段 | 1 B (`0x0a`) | `01ba4719c80b6fe911b091a7c05124b64eeece964e09c058ef8f9805daca546b` |

校验结论：
- `sha256sum /tmp/v-official.dtb work/8ud-baseline/equuleus.dtb.bak-dipper-copy` → **两个 sha 相同**，
  且与 `official/extracted/boot-equuleus.dtb` 也相同 → 三份抄本一致，用官方镜像里那份（已实际使用该份）。
- m1（`boot-equuleus-fmtfix.img`）与 h1（`work/edk2/boot-equuleus.img`）kernel gzip 流解压后均为
  7,340,296 B、sha `0a7d0c56…` → 二者 kernel 段内容相同（实测确认，非推测）。

### payload 结构
```
官方 payload 33,554,560 B = 128 B shim + 32 MiB FV      （`_FVH` @128，无 XNUP）
我们 payload  7,340,296 B = 192 B shim + 7,340,032 FD + 72 B XNUP（`_FVH` @232，`XNUP` @7,340,224）
```

## 2. 打包参数（实际执行）

官方调用取自 `work/8ud-baseline/h-build.log:1248`（edk2-msm 上游 build 脚本原样记录）：

```
python3 work/edk2/tools/mkbootimg.py --kernel <kernel> --ramdisk <ramdisk> \
  --kernel_offset 0x00000000 --ramdisk_offset 0x00000000 --tags_offset 0x00000000 \
  --os_version 9.0.0 --os_patch_level 2020-09 --header_version 1 -o boot-equuleus.img
```

关键：**不传 `--base`、不传 `--pagesize`** → 用 `mkbootimg.py` 默认 `base=0x10000000`、
`pagesize=2048`。这正是官方 header 的形状；m1 的 `--base 0 --kernel_offset 0x8000`
显式覆盖是 `kernel_addr=0x8000` 的根因（h1 没覆盖，形状本来就对）。

本轮执行（`work/runs/b1-official-shape/build.sh` 可复现）：

```
python3 work/edk2/tools/mkbootimg.py \
  --kernel  /tmp/v-kernel-section.bin \   # gzip(6,068,920) + 官方 DTB(494,189) = 6,563,109
  --ramdisk /tmp/v-ramdisk.bin \          # 1 B
  --kernel_offset 0x00000000 --ramdisk_offset 0x00000000 --tags_offset 0x00000000 \
  --os_version 9.0.0 --os_patch_level 2020-09 --header_version 1 \
  -o work/runs/b1-official-shape/boot-equuleus-shape.img      # exit 0
```

两项偏离任务卡示例、已在 BUILD-INFO 记录理由：
1. **os_version 用 9.0.0 / 2020-09（官方真实值）**，不是示例里的 0.0.0 / 2000-01 —— 目标是 header 与官方完全一致。
2. **不用 `--dtb`**：header v1 无 dtb 字段，官方把 DTB 直接追加在 kernel 段 gzip 流之后；
   故把 gz+DTB 拼成单个 kernel 文件传入，与官方布局同构。
3. gzip 用 **`gzip -n -6`**（官方 gzip 头 `XFL=00` → 默认级别 6，非 -9）；得到 6,068,920 B，
   与 h1 原 gzip 流同大小，侧证参数正确。唯一差别是 `MTIME=0` vs 官方 release 时间戳，引导无关。

## 3. 逐字段对照表（verify_shape.py 实测输出）

| field | official 2301.1 | 新镜像 | 结论 |
|---|---|---|---|
| magic | `ANDROID!` | `ANDROID!` | OK |
| kernel_size | 6,655,798 | 6,563,109 | DIFF（内容派生，预期） |
| **kernel_addr** | **0x10000000** | **0x10000000** | **OK ← 本轮修正点** |
| ramdisk_size | 1 | 1 | OK |
| ramdisk_addr | 0x10000000 | 0x10000000 | OK |
| second_size / second_addr | 0 / 0x0 | 0 / 0x0 | OK |
| tags_addr | 0x10000000 | 0x10000000 | OK |
| page_size | 2048 | 2048 | OK |
| header_version | 1 | 1 | OK |
| os_version | 301990217（9.0.0 / 2020-09）| 301990217 | OK |
| name | 空 | 空 | OK |
| cmdline | 空 | 空 | OK |
| extra_cmdline | 空 | 空 | OK |
| id | `bf739c0d…` | 不同 | DIFF（内容派生，预期） |
| recovery_dtbo_size / offset | 0 / 0 | 0 / 0 | OK |
| header_size | 1648 | 1648 | OK |

补充字节级核对：
- 前 1632 B 中，排除 `kernel_size(8..11)`、地址字段、`id(576..607)` 后，**差异字节集合为空**
  → 除内容派生字段外 header 逐字节相同（不是「数值相等」，是「字节相等」）。
- header 尾部 1632..2048 对齐区：两者均为 400 B `0x00`。
- kernel 段后填充：官方 202 B、新 731 B，全 `0x00`（长度随 kernel 大小变，风格一致）。
- ramdisk 段后填充：两者均 2047 B `0x00`。

## 4. 校验结论（V-3 断言，全部 PASS，exit 0）

- `page_size == 2048` ✅
- `kernel_addr == 0x10000000` ✅
- `ramdisk_addr == 0x10000000` ✅
- `tags_addr == 0x10000000` ✅
- `cmdline` 空（长度 0）✅
- `ramdisk_size == 1` ✅
- `header_version == 1` ✅
- 追加 DTB 份数 == **1**，sha == `54dac879…`，大小 494,189 B ✅
- 新镜像 kernel 段解压 → **7,340,296 B**，sha == V-1 payload `0a7d0c56…` ✅
- gzip 流大小 6,068,920 B、kernel 段 = gz + DTB 且 DTB 恰一份 ✅

`unpack_bootimg` 输出交叉验证：kernel load 0x10000000 / ramdisk load 0x10000000 /
tags 0x10000000 / page 2048 / header v1 / cmdline 空 / ramdisk 1 B / header size 1648 —— 与官方逐项相同。

## 5. 与官方镜像的剩余差异清单

| # | 差异 | 官方 | 我们 | 是否 header/布局层 |
|---|---|---|---|---|
| 1 | kernel 内容 | edk2-msm 官方 UEFI（带 9.0.0 OS version 对齐的构建）| 我们自编 UEFI | 内容 |
| 2 | kernel payload 大小 | 33,554,560 B | 7,340,296 B | 内容 |
| 3 | BootShim 前缀长度 | 128 B | 192 B | 内容（shim 版本不同）|
| 4 | FV 大小 | 32 MiB | 7 MiB | 内容（FV 体积不同）|
| 5 | payload 尾部 | 无 | 72 B `XNUP` 头 | 内容 |
| 6 | gzip 流大小 | 6,161,609 B | 6,068,920 B | 内容派生 |
| 7 | gzip MTIME | 1675167508 | 0 (`-n`) | 无影响 |
| 8 | kernel_size / id | 6,655,798 / `bf739c0d…` | 6,563,109 / `569c…` | 内容派生，必然不同 |
| 9 | 镜像总大小 | 6,660,096 B | 6,567,936 B | Δ 92,160 B，纯由 kernel 段大小推出 |

**header 与 boot image 布局层面：剩余差异 = 0（除必然的内容派生字段 kernel_size / id）。**
所有剩余差异都归结为 kernel 段内容（shim 版本、FV 体积、XNUP 头）。

## 6. 边界与未做的事

- **未刷写**任何镜像；未使用 adb/fastboot；未接触设备。
- 未修改 `work/8ud-baseline/official/boot-equuleus.img`（构建后复核 sha 仍为 `335361f9…`）。
- 未修改 `work/runs/` 下既有镜像（仅新建 `b1-official-shape/` 目录）。
- 未重编 UEFI，只重新打包。

## 7. 待验证的假设（供下一轮判断，非本轮结论）

本轮证明了「header 形状差异」被消除，但**不能证明它就是此前静默的根因**：
h1 镜像（`work/edk2/boot-equuleus.img`）header 早已与官方一致（含 kernel_addr 0x10000000、
page 2048、cmdline 空、ramdisk 1 B），i1 轮仍然静默。因此本轮的真实变量是：
1. 追加 DTB 从 `equuleus-real.dtb`（480,677 B）换成官方 dipper 副本（494,189 B，与官方同源）；
2. gzip 用 -6 与原 h1 一致（无变化）。
→ 若 B1 刷写后仍静默，则「appended DTB 内容」也不是根因，重心应转向 FV 体积/shim 版本
（差异 #3/#4）、或 QEMU/设备侧更深层问题。此判断留给下一轮，本轮不做刷写。