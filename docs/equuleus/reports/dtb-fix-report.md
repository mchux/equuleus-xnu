# H 任务：用设备真实 equuleus DTB 替换 dipper DTB，重建 UEFI / boot 镜像（未刷写）

- 执行时间：2026-12-01 18:15 – 18:25 CST（主机时钟）
- 设备：`<DEVICE_SERIAL>`（`product:equuleus`，`model:MI_8_Pro`，`ro.build.version.release=17`），全程 **只读 adb**，未进 bootloader、未 fastboot、未写任何分区
- 结论一句话：**已用设备实机回读的真实 equuleus DT 替换 `FdtBlob_compat/equuleus.dtb`（旧值=dipper 副本 `54dac879…`），重建 UEFI FD 与 boot 镜像成功，新镜像 append-DTB = `51f75a86…`，`model = "Xiaomi Technologies, Inc. Equuleus MP v2.1"`、`qcom,board-id = 0x4f (79)`。候选镜像待用户确认后刷写。**

> 写入声明：本轮**没有向设备写入任何分区**。设备侧只在 `/data/local/tmp/dtdump`（tmpfs）里做了一次 `cp -r /proc/device-tree`（Android 临时目录），未触碰 `/data`、boot/dtbo 分区。主机侧改动的仓库文件只有 `work/edk2/Platform/Xiaomi/sdm845/FdtBlob_compat/equuleus.dtb`（+ 新增报告/候选目录）。`work/8ud-baseline/boot-backup.img` 与 `pending-report.md` 均未修改。

---

## 1. H-1 根因复核（当前错误的 DTB）

| 项 | 值 |
|---|---|
| 目录 | `<WORKSPACE>/work/edk2/Platform/Xiaomi/sdm845/FdtBlob_compat/` |
| 构建时被 append 的文件 | 该目录下的 `equuleus.dtb` |
| 旧 `equuleus.dtb` | 494,189 B，sha256 **`54dac87914edea4d29377da9e3295425028f5b9bbdbfe24f58f8bf18f70fc47f`** |
| 旧 `dipper.dtb` | 494,189 B，sha256 **`54dac87914edea4d29377da9e3295425028f5b9bbdbfe24f58f8bf18f70fc47f`**（**完全相同**） |
| 同目录其它 dtb | beryllium `5d37576c…`、perseus `3107a653…`、polaris `47c16017…`、skr-a0 `3cd99e65…` |

旧 `equuleus.dtb` 的 `/` 节点（`dtc -I dtb -O dts`）：

```
model = "Xiaomi Technologies, Inc. Dipper new P1 v2.1 cn";
compatible = "qcom,sdm845-mtp\0qcom,sdm845\0qcom,mtp";
qcom,msm-id = <0x141 0x20001>;
qcom,board-id = <0x33 0x00>;        /* 0x33 = 51 = dipper */
```

**构建时它是怎么被选中的**（机制，非 PCD）：

- `work/edk2/Platform/Xiaomi/sdm845/equuleus.dsc` 里**没有任何** `.dtb`/FDT 路径（`grep FdtBlob|\.dtb` → 0 命中）；它只定义 `DEVICE_DXE_FV_COMPONENTS = Platform/Xiaomi/sdm845/dipper.fdf.inc`（equuleus 无自己的 `.fdf.inc`）。
- append 由 `work/edk2/Silicon/platform.sh.inc:9-17` 的 `platform_build_kernel()` 决定，路径模板是
  `${ROOTDIR}/Platform/${VENDOR_NAME}/${SOC_PLATFORM_L}/FdtBlob_compat/${PLATFORM_NAME}.dtb`
  → `configs/devices/equuleus.conf` 的 `VENDOR_NAME=Xiaomi / SOC_PLATFORM=SDM845 / PLATFORM_NAME=equuleus` 代入后就是
  `Platform/Xiaomi/sdm845/FdtBlob_compat/equuleus.dtb`；`gzip -c` 后的 `uefi-equuleus.img.gz` 再 `cat` 该 dtb 成为 kernel 段。

## 2. H-2 从设备抓真实 DTB

| 尝试 | 命令 | 结果 |
|---|---|---|
| ① `/sys/firmware/fdt` | `adb -s <DEVICE_SERIAL> shell 'ls -l /sys/firmware/fdt'` → `-r-------- root root 480724`；`cat` 到 `/data/local/tmp/…` | **失败 rc=1**（shell 是 `uid=2000(shell)`，文件 0400 root-only；设备**无 su**：`/system/bin/sh: su: inaccessible or not found`） |
| ② `/proc/device-tree` 反编译 | 见下 | **成功** |

②的具体过程（`/proc/device-tree -> /sys/firmware/devicetree/base`，属性文件 world-readable）：

```
adb -s <DEVICE_SERIAL> shell 'cat /proc/device-tree/model'      # "Xiaomi Technologies, Inc. Equuleus MP v2.1"
adb -s <DEVICE_SERIAL> shell 'mkdir -p /data/local/tmp/dtdump && cp -r /proc/device-tree/. /data/local/tmp/dtdump/'
adb -s <DEVICE_SERIAL> pull /data/local/tmp/dtdump work/8ud-baseline/dtdump   # 18763 files, 220,023 B payload
rom/evolution-17/prebuilts/kernel-build-tools/linux-x86/bin/dtc -I fs -O dtb \
    -o work/8ud-baseline/equuleus-real.dtb work/8ud-baseline/dtdump    # rc=0
```

- `dtc -I fs` 输出 **1920 条 warning、0 error**（`unique_unit_address` / `clocks_property` 等 vendor DTB 常见告警，属正常；日志 `work/8ud-baseline/dtc-fs.warn.log`）。
- 说明：`adb pull`/`cp` 均能正确搬运 procfs 的 0 字节逻辑文件（即值为空的 boolean 属性，1491 个），值长度与 `/proc` 一致（抽查 `model` = 43 B 完全一致）。

**校验（实测）**

| 检查 | 结果 |
|---|---|
| magic | `d0 0d fe ed` ✅ |
| totalsize 自洽 | 头 4+4 = `0007 55a5` → 480,677 = 文件长度 ✅ |
| `model` | **`Xiaomi Technologies, Inc. Equuleus MP v2.1`** ✅（不是 Dipper） |
| `compatible` | `qcom,sdm845-mtp\0qcom,sdm845\0qcom,mtp` ✅ |
| `qcom,board-id` | `<0x4f 0x00>` = **79** ✅（原始字节 `0000 004f 0000 0000`） |
| `qcom,msm-id` | `<0x141 0x20001>` ✅ |
| 与 `/sys/firmware/fdt` 关系 | 后者 480,724 B（root-only，读不到）；roundtrip 480,677 B（少 47 B：string table/对齐差异），语义一致 |

dtb_source = **`proc_device_tree`**（`dtc -I fs` 回编译）。
保留说明：回读树含 bootloader 运行期节点（`/chosen{bootargs,kaslr-seed,linux,initrd-start/end}`、`/firmware/android`、`/memory`、调整后的 `/reserved-memory`）。这是 abl 实际交给内核的同一棵树，**原样保留**（不做裁剪），以免删掉 loader/内核可能读取的节点。

## 3. H-3 替换并重建

```
cp FdtBlob_compat/equuleus.dtb  work/8ud-baseline/equuleus.dtb.bak-dipper-copy   # 备份，sha 54dac879…
cp work/8ud-baseline/equuleus-real.dtb  FdtBlob_compat/equuleus.dtb                # 替换
bash work/hackios/build-equuleus-loader-uefi.sh                                    # 重建（exit 0，日志 work/8ud-baseline/h-build.log）
```

| 文件 | 替换前 | 替换后 |
|---|---|---|
| `FdtBlob_compat/equuleus.dtb` | 494,189 B / `54dac879…` | **480,677 B / `51f75a8699ab2cb6a40efd029bcc0ae01b82e6b986ad2e218a1b357919beffa4`** |
| `boot-equuleus.img` | 6,567,936 B / `8f34e2f7dcc99dd8bb9d4999edf7b4a301d9a1a5f86e7d7892de82b6702b18aa` | **6,555,648 B / `abadc77e79f00934e5a51d3d26db6566d7ab04d165f4665da3e8c1a0ace904e2`** |
| `Build/equuleus/RELEASE_CLANG38/FV/SDM845_UEFI.fd` | 7,340,032 B / `720a356325d32f55373b44d0f6980a359dea1e081646892543981b2db392ca5b` | **7,340,032 B / `744efb0838e88f0c1cd31aa5c85a18cf0530f74a676c889c64a9057eb6641e0e`** |
| `xnuloader/loader.efi` | 72,704 B / `cc4e117c07def788d9de97a5214e0fbbc02a4a7461d5fbb7d272fd0d9debe362` | 72,704 B / `27a64a8e9de26db7ec02bbb65683989d77e8ebdbb6b51a2ecc57b229fe525c8e` |

`loader.efi` 与上一轮的差异经逐字节比对**只有 2 字节**（`cmp -l` 输出 2 行，位于 PE 头 checksum 字段 0x80/0x81），源码与行为不变；`BootShim.bin`（192 B，`2f568306…`）与上一轮 sha 完全相同。

## 4. H-4 新镜像验证（全部实测）

新候选：**`<WORKSPACE>/work/runs/h1-real-dtb/boot-equuleus.img`**（同 `work/edk2/boot-equuleus.img`，sha 相同）。结构用 Python 直接解 ANDROID! 头 + zlib 流实测：

| 层 | 值 |
|---|---|
| boot header | magic `ANDROID!`、`header_version=1`、`page_size=2048`、`kernel_size=6,549,597`、`ramdisk_size=1`、name/cmdline 空 |
| kernel 段 | gzip 流 6,068,920 B → 解压 **7,340,296 B** = **192 B BootShim + 7,340,032 B FD (=0x700000) + 72 B XNUP 容器**（`XNUP@…usb`，仍无 payload，符合本阶段） |
| BootShim | 192 B，`ARMd`/`EDK2-MSM` 标记，`0xCE000000` @+72、`0x00700000` @+80（与旧镜像同 sha `2f568306…`，未变） |
| FD | 从 kernel 段解出的 FD sha = **`744efb08…`** = 构建产物 `SDM845_UEFI.fd` sha（逐字节一致）；入口 `FD[0:4]=94 04 00 14` = **`b #0x1250`** |
| **append-DTB** | 偏移 6,068,920（gzip 流末尾），totalsize 480,677，恰好到 kernel 段末尾；sha256 = **`51f75a8699ab2cb6a40efd029bcc0ae01b82e6b986ad2e218a1b357919beffa4`** = 新 `FdtBlob_compat/equuleus.dtb` ✅ |
| append-DTB 解析 | `model = "Xiaomi Technologies, Inc. Equuleus MP v2.1"`、`compatible = qcom,sdm845-mtp/qcom,sdm845/qcom,mtp`、`qcom,board-id = <0x4f 0x00>` ✅ |
| 旧镜像对照 | `work/runs/g6-a-conservative/boot-equuleus.img`：append-DTB 494,189 B / `54dac879…`（dipper），FD `720a3563…`，BootShim 同上 |

**FD 内是否内嵌 DTB**：raw FD（`SDM845_UEFI.fd`）里 `d0 0d fe ed` 出现 **0 次**（FVMAIN_COMPACT 是 LZMA 压缩，直接 grep 无意义）。解压后的 `Build/equuleus/RELEASE_CLANG38/FV/FVMAIN.Fv`（30,590,720 B）里：

- 命中 2 处：`0x15ff9e8`（totalsize 字段 167,772,416 → 误命中，随机字节）与 `0x1cfc64c`（totalsize 103,382 → 真 DTB）。
- 该 DTB = **`Platform/Xiaomi/sdm845/FdtBlob/sdm845-xiaomi-polaris.dtb`**（sha `c7246b2805ac32aa7d2edf494a9a9c8aeb5b460af190e92c7b1874cdafac54a9`，`model = "Xiaomi Mi MIX 2S"`），来自 `dipper.fdf.inc` 的 `FILE FREEFORM 25462CDA-…{ SECTION RAW = FdtBlob/sdm845-xiaomi-polaris.dtb }`。**与 FdtBlob_compat 无关，本轮未改动**。
- `grep -rIl 25462CDA` 在 `Common/edk2-platforms/{Silicon,Platform}/Qualcomm/sdm845` 里 **0 命中**，`loader.c` 里也没有任何 dtb/fdt 引用 → 该 FFS 文件目前没有已知消费者（见 §6 风险 3）。

## 5. H-5 刷写与回退命令（**仅准备，未执行**）

```bash
CAND=<WORKSPACE>/work/runs/h1-real-dtb/boot-equuleus.img
# 0) 先确认 boot 分区仍是干净的 Android（不进 abl，走 fastbootd：先 adb reboot fastboot，再 fastboot）
sha256sum "$CAND"      # 期望 abadc77e79f00934e5a51d3d26db6566d7ab04d165f4665da3e8c1a0ace904e2

# 1) 刷写（fastbootd / 18d1:4ee0；不要用 abl 的 18d1:d00d，已证明不可靠）
fastboot -s <DEVICE_SERIAL> flash boot "$CAND"

# 2) 回退（当前可用的 Android boot 全量备份，sha 0de4cd55…1225559，本轮未改动）
#    常规路径（推荐，宿主侧 fastbootd）：
fastboot -s <DEVICE_SERIAL> flash boot <WORKSPACE>/work/8ud-baseline/boot-backup.img
#    备选（仅在已 root 的 Android 里可行；adbd 的 shell 是 uid=2000，写不了块设备）：
adb -s <DEVICE_SERIAL> push <WORKSPACE>/work/8ud-baseline/boot-backup.img /data/local/tmp/
adb -s <DEVICE_SERIAL> shell 'su -c "dd if=/data/local/tmp/boot-backup.img of=/dev/block/sde45 bs=1M; sync"'
```

- `boot` = `/dev/block/sde45`（设备实测 `ls -l /dev/block/by-name/boot -> /dev/block/sde45`），`dtbo` = `/dev/block/sde37`（本轮未改、也不需要改）。
- 回退参考：`work/8ud-baseline/boot-backup.img` 67,108,864 B，sha256 **`0de4cd55dd19680fb764cdbea0cefa528ccb5589901fa6cb4d69ea7cd1225559`**（本轮实测复核，未变）。

## 6. 剩余风险 / 待决策

1. **DT 是 `dtc -I fs` 回编译产物**（480,677 B），不是 `boot` 分区里字节级的原 Vendor DTB；`/sys/firmware/fdt`（480,724 B）因 0400 root-only 且设备无 su 读不到。语义等价（model/compatible/board-id/msm-id/全部节点均已核对），但**属性顺序、string table、对齐**不同；如后续需要像素级一致，可在有 root 的 build 或 recovery 下 `dd if=/sys/firmware/fdt`。
2. **回读树含 bootloader 运行期节点**（`/chosen` 的 bootargs/kaslr-seed/initrd 区间、`/firmware/android`、`/memory`、`/reserved-memory`）。选择保留（等同 abl 实际下发的树），若上机后出现 DT 解析异常，第一个可疑点就是这些节点（可再做一份裁剪版 DTB 对比，属下一轮）。
3. **FD 内仍内嵌 polaris 主线性 DTB**（`FdtBlob/sdm845-xiaomi-polaris.dtb`，由 equuleus 继承的 `dipper.fdf.inc` 决定）。目前没找到任何消费者（GUID 全树 0 命中、loader.c 无 fdt 引用），但如 UEFI 某路径按 GUID 取 DT，则仍会拿到 polaris 的树 —— 需 `equuleus.fdf.inc`（含 equuleus 的 DSDT/ButtonsDxe 等）才能根治，属需人决策项（与 pending-report U10/U11 同类）。
4. **`equuleus.dsc` / `dipper.fdf.inc` / `Silicon/platform.sh.inc` 等在 work/edk2 里仍是已改状态**（前序任务留下的修改，`git status` 显示 `M`），本轮只改了 `FdtBlob_compat/equuleus.dtb`。
5. 未验证的部分：真实刷写后的 USB 枚举行为（本轮明确不刷）。若替换 DT 后**仍**卡 mi logo 且 USB 零枚举，则说明 append-DTB 假说不足以解释，需转向 BootShim/UEFI 最早段（例如 FV 解压/入口）继续排查。

## 7. 产物清单

| 路径 | 大小 | sha256 |
|---|---|---|
| `work/runs/h1-real-dtb/boot-equuleus.img` | 6,555,648 | `abadc77e79f00934e5a51d3d26db6566d7ab04d165f4665da3e8c1a0ace904e2` |
| `work/edk2/boot-equuleus.img` | 6,555,648 | 同上（同一字节） |
| `work/runs/h1-real-dtb/equuleus-real.dtb` | 480,677 | `51f75a8699ab2cb6a40efd029bcc0ae01b82e6b986ad2e218a1b357919beffa4` |
| `work/edk2/Platform/Xiaomi/sdm845/FdtBlob_compat/equuleus.dtb` | 480,677 | 同上 |
| `work/8ud-baseline/equuleus.dtb.bak-dipper-copy` | 494,189 | `54dac87914edea4d29377da9e3295425028f5b9bbdbfe24f58f8bf18f70fc47f` |
| `work/edk2/workspace/Build/equuleus/RELEASE_CLANG38/FV/SDM845_UEFI.fd` | 7,340,032 | `744efb0838e88f0c1cd31aa5c85a18cf0530f74a676c889c64a9057eb6641e0e` |
| `work/8ud-baseline/dtdump/` | 18,763 files / 220,023 B | 设备 `/proc/device-tree` 原始转储 |
| `work/8ud-baseline/dtc-fs.warn.log` | 1,920 行 | 0 error |
| `work/8ud-baseline/h-build.log` | 构建全日志 | exit 0 |