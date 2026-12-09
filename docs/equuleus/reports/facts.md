# 8UD（equuleus / Xiaomi Mi 8 UD）只读实机基线事实清单

- 采集时间：2026-12-01 13:54–14:00（本地主机时间）
- 设备：`adb devices -l` → `<DEVICE_SERIAL> device usb:1-7 product:equuleus model:MI_8_Pro device:equuleus`（raw/20261201T135958_adb_devices.txt）
- 采集账号：`uid=2000(shell)`，**无 root**（raw/20261201T135420_id_whoami.txt）→ 所有 `brw------- root root` 的块设备节点不可读
- 单位约定：`/sys/block/*/size|start` 恒为 **512 B 扇区**；`sgdisk/lpdump` 会按 `queue/logical_block_size`=4096 计 LBA。表中同时给 512 与 4K LBA（4K = 512/8）
- 全流程**无任何写操作**（本目录只有读取命令；未 remount、未 reboot、未碰 /dev/block 写入）

---

## A. 存储底层

| 事实 | 值 | 证据（raw/…） |
|---|---|---|
| /dev/block/sda 是否 GPT | **是**（内核已从 GPT 生成 `/dev/block/by-name` 软链 91 项 + sysfs `PARTNAME`；disk 末尾 40 个 512 扇区留作备份 GPT 头） | 20261201T135427_by_name_full.txt、20261201T135440_sysfs_sda_partitions.txt |
| 逻辑扇区大小 | **4096 B** | 20261201T135427_sda_queue_attrs.txt（`/sys/block/sda/queue/logical_block_size` = 4096） |
| 物理扇区大小 | **4096 B** | 同上（`physical_block_size` = 4096） |
| 总容量 | **240,304,128 × 512 B = 123,035,713,536 B = 114.59 GiB（123.04 GB）**；4K LBA 总量 **30,038,016** | 20261201T135427_sda_queue_attrs.txt |
| rotational | 0（非旋转，UFS） | 同上 |
| UFS 控制器 | `soc/1d84000.ufshc`，host0/target0:0:0 | 20261201T135812_ufs_lun_map.txt |
| UFS LUN 数量 | **6 个可枚举 LUN（0–5 → sda…sdf）**，另见 3 个无块设备的 well-known scsi 设备 `0:0:0:49456/49476/49488` | 20261201T135812_ufs_lun_map.txt |
| GPT 类型 GUID（每分区） | **UNKNOWN** — 需要读 /dev/block/sda，shell 无权限（见 BLOCKED-1） | 20261201T135420_sgdisk_p_sda.txt |

### A.1 UFS LUN 划分（512 B 扇区）

| LUN | 设备 | 容量（512 扇区） | 字节 | 用途（由 by-name 映射实测归纳） | 证据 |
|---|---|---|---|---|---|
| 0 | sda | 240,304,128 | 114.59 GiB | userdata 大 LUN：cust/persist/misc/keystore/cache/metadata… | 135427_sda_queue_attrs + 135440_sysfs_sda_partitions |
| 1 | sdb | 16,384 | 8 MiB | xbl_a + xbl_config_a | 135506_sysfs_sdb_to_sdf.txt |
| 2 | sdc | 16,384 | 8 MiB | xbl_b + xbl_config_b（= A/B 只存在于引导链，见 C） | 同上 |
| 3 | sdd | 65,536 | 32 MiB | bk31/cdt/ddr/bk32/bk33 | 同上 |
| 4 | sde | 9,437,184 | 4.50 GiB | 主 LUN：boot/dtbo/modem/abl/tz/vendor/system(super 承载) | 同上 |
| 5 | sdf | 65,536 | 32 MiB | fsc/ImageFv/modemst1/modemst2/bk5x | 同上 |

### A.2 /dev/block/sda 全表（实测，sysfs `start`/`size`，512 扇区）

`/dev/block/by-name/<name> -> <dev>` 实测对应（raw/20261201T135414_ls_by_name.txt、135427_by_name_full.txt）

| # | name | start(512) | start(4K) | size(512) | size(4K) | ≈字节 | by-name |
|---|---|---|---|---|---|---|---|
| 1 | switch | 48 | 6 | 32 | 4 | 16 KiB | switch |
| 2 | ssd | 80 | 10 | 64 | 8 | 32 KiB | ssd |
| 3 | bk01 | 144 | 18 | 880 | 110 | 440 KiB | bk01 |
| 4 | bk02 | 1024 | 128 | 512 | 64 | 256 KiB | bk02 |
| 5 | bk03 | 1536 | 192 | 512 | 64 | 256 KiB | bk03 |
| 6 | keystore | 2048 | 256 | 1024 | 128 | 512 KiB | keystore |
| 7 | frp | 3072 | 384 | 1024 | 128 | 512 KiB | frp |
| 8 | bk04 | 4096 | 512 | 4096 | 512 | 2 MiB | bk04 |
| 9 | misc | 8192 | 1024 | 8192 | 1024 | 4 MiB | misc |
| 10 | logfs | 16384 | 2048 | 16384 | 2048 | 8 MiB | logfs |
| 11 | oops | 32768 | 4096 | 32768 | 4096 | 16 MiB | oops |
| 12 | devinfo | 65536 | 8192 | 32768 | 4096 | 16 MiB | devinfo |
| 13 | bk05 | 98304 | 12288 | 32768 | 4096 | 16 MiB | bk05 |
| 14 | persist | 131072 | 16384 | 131072 | 16384 | 64 MiB | persist（挂 /mnt/vendor/persist） |
| 15 | persistbak | 262144 | 32768 | 131072 | 16384 | 64 MiB | persistbak |
| 16 | **logdump** | 393216 | 49152 | 131072 | 16384 | 64 MiB | logdump ← ROM 把它挂成 **/metadata** |
| 17 | minidump | 524288 | 65536 | 262144 | 32768 | 128 MiB | minidump |
| 18 | **cust** | 786432 | 98304 | 1,703,936 | 212,992 | 832.0 MiB | cust ← **也是 super 的第二承载设备** |
| 19 | recovery | 2490368 | 311296 | 131072 | 16384 | 64 MiB | recovery |
| 20 | cache | 2621440 | 327680 | 524288 | 65536 | 256 MiB | cache |
| 21 | **userdata** | 3145728 | 393216 | 237,158,360 | 29,644,795 | 113.09 GiB | userdata |
| — | （无分区） | 240,304,128 | 30,038,016 | — | — | 盘尾 40 个 512 扇区 = 备份 GPT + 尾对齐 | — |

尾部算术：userdata 末扇区 = 3,145,728 + 237,158,360 − 1 = **240,304,087**（即 4K LBA 30,038,010.875，**不按 4K 对齐**）；盘总 240,304,128 → userdata 之后只剩 **40 个 512 扇区 = 20,480 B（20 KiB）**，其中 GPT 备份头本身占用。

> 备注：sda 起点全部 8 扇区对齐（48,80,144,…,3145728 均为 8 的倍数）；size 有 880(=110×8)、1,703,936(=212,992×8)、237,158,360(=29,644,795×8) 等，故 4K LBA 长度可能非 8 对齐，写 GPT 时必须用 512 扇区口径换算。

### A.3 其它 LUN 分区（完整原始数据见 raw/20261201T135506_sysfs_sdb_to_sdf.txt）

- sdb1 xbl_config_a (48,1024) / sdb2 xbl_a (1072,14336)
- sdc1 xbl_config_b (48,1024) / sdc2 xbl_b (1072,14336)
- sdd1 bk31 (48,64) / sdd2 cdt (112,256) / sdd3 bk32 (368,1728) / sdd4 ddr (2096,2048) / sdd5 bk33 (4144,2048)
- sde: sec, limits, bk41, qupfw_a/b, apdp, msadp, vbmeta(2048,256), bk42, storsec_a/b, devcfg_a/b, aop_a/b, bk43/44, cmnlib_a/b, cmnlib64_a/b, keymaster_a/b, bluetooth, bk45, hyp_a/b, dip, bk46, sti, toolsfv, abl_a/b, tz_a/b, fsg, **dtbo(81920,16384=8 MiB)**, bk47, spunvm, bk48/49, splash, logo, dsp, **boot(393216,131072=64 MiB)**, modem, **vendor(917504,2097152=1.00 GiB)**, **system(3014656,6291456=3.00 GiB)**
- sdf: fsc, bk51, bk52, ImageFv, bk53, modemst1, modemst2

关键：`by-name` 中**没有 `super`**（raw/20261201T135434_ls_key_links.txt）；`system` 分区即 super 的承载设备（见 B）。

---

## B. 动态分区（retrofit，super 横跨 3 个物理分区）

| 事实 | 值 | 证据 |
|---|---|---|
| 是否动态分区 | **是**；`ro.boot.dynamic_partitions=true`，`/proc/cmdline` 有 `androidboot.super_partition=system`；`/vendor/etc/fstab.qcom` 中 system/system_ext/product/vendor/odm 全是 `logical` | 135409_getprop_all.txt、135440_proc_cmdline.txt、135547_fstab_qcom_full.txt |
| super 承载设备 | **多块设备 retrofit**：`system`(sde48) + `vendor`(sde47) + `cust`(sda18)。实测 dm-linear 的 slaves 同时引用这三者 | 135547_dm_topology.txt（dm-1/dp-4 slaves = sda18+sde47+sde48） |
| super 地址空间总大小（实测相加） | 6,291,456 + 2,097,152 + 1,703,936 = **10,092,544 × 512 B = 5,167,382,528 B（4.81 GiB）** | 135440_sysfs_sda_partitions.txt、135506_sysfs_sdb_to_sdf.txt |
| 与源码声明对照 | `BOARD_SUPER_PARTITION_SIZE := 5167382528` **完全一致**（逐字节相符） | rom/evolution-17/device/xiaomi/sdm845-common/BoardConfigCommon.mk:87 |
| group 名 | `qti_dynamic_partitions`（`BOARD_SUPER_PARTITION_GROUPS`），group 上限 `BOARD_QTI_DYNAMIC_PARTITIONS_SIZE := 5163188224`（= total − 4 MiB） | BoardConfigCommon.mk:92,94 |
| lpdump 逻辑分区/group 明细 | **UNKNOWN** — `lpdump` 无法打开 `/dev/block/by-name/system`（0700 root），返回 `Failed to read metadata.`（见 BLOCKED-2）。下表用 dm 实测尺寸替代**尺寸**，group 归属仍 UNKNOWN | 135427_lpdump_default.txt |

### B.1 逻辑分区实测尺寸（来自 /sys/block/dm-N/size，512 扇区）

| 逻辑分区 | dm | size(512) | 字节 | ≈ |
|---|---|---|---|---|
| system | dm-2 | 2,117,904 | 1,084,366,848 | 1.01 GiB |
| system_ext | dm-3 | 1,782,544 | 912,662,528 | 870.4 MiB |
| product | dm-1 | 3,185,200 | 1,630,822,400 | 1555.3 MiB |
| vendor | dm-4 | 1,320,496 | 676,093,952 | 644.8 MiB |
| odm | dm-0 | 3,376 | 1,728,512 | 1.6 MiB |
| **合计已用** | | 8,409,520 | **4,305,674,240 (4.01 GiB)** | |
| **super 剩余** | | 1,683,024 | **861,708,288 (821.8 MiB)**；按 group 上限算 **857,513,984 B (817.8 MiB)** | |

（证据：135506_dm_names_sizes.txt、135547_dm_topology.txt；dm→挂载点由 135434_df.txt 交叉验证：dm-2=/、dm-3=/system_ext、dm-1=/product、dm-4=/vendor、dm-0=/odm）

### B.2 userdata 与可切出空间

| 项 | 值 |
|---|---|
| userdata LBA（512） | start 3,145,728 … end 240,304,087 → 即 4K LBA 393,216 … 30,038,010.875 |
| userdata 容量 | 237,158,360 × 512 = **121,425,080,320 B = 113.09 GiB** |
| 文件系统占用（df，实测） | total **116,131,812 KiB (118,918,975,488 B = 110.75 GiB)**，used **2,002,748 KiB (1.91 GiB)**，avail 108,183,728 KiB (103.1 GiB)，2% |
| 分区容量 − fs 容量 | **2,506,104,832 B = 2.33 GiB 差**（fs 比分区小）。原因 UNKNOWN，需 `tune2fs -l`/`resize2fs` 才能解释；形成结论：**fs 没有扩到分区尾**（历史低估尺寸的可能性最大，但未证实，不填推测） |
| userdata 之后的自由空间 | **无实用空间**：仅 40 个 512 扇区（20 KiB），且 GPT 备份头占其中 |
| 能否切出 ≥8 GiB 给 iOS | **能。** 算术见下 |

**算术过程（全部基于实测值）**
1. 8 GiB = 8,589,934,592 B = **2,097,152 个 4K 扇区**（= 16,777,216 个 512 扇区）。
2. 从 userdata 尾部切 8 GiB：新 size(512) = 237,158,360 − 16,777,216 = **220,381,144** → **105.09 GiB**；新末扇区 = 3,145,728 + 220,381,144 − 1 = **223,526,871**（4K LBA 27,940,858.875，与磁盘总 4K 30,038,016 相距 2,097,157 个 4K 扇区）。
3. 新分区 105.09 GiB 仍是当前 fs 已用 1.91 GiB 的 55 倍，余量充足。
4. **但**：当前 fs 自身已占 110.75 GiB > 切后分区 105.09 GiB → 必须先把 fs `resize2fs` 缩到 ≤105.09 GiB（相对分区还需缩 5.67 GiB，或先扩到分区尾再缩到目标，等同）。此步是写操作，属后续阶段。
5. 若照 dipper 的 24 GiB darwin 区规模切：区间 4K LBA 23,746,560…30,038,013 长 6,291,453 扇区 = 25,769,791,488 B = **24.00 GiB**，8UD 同样能切（余量更大），但需 fs 缩 21.7 GiB。

（证据：135427_sda_queue_attrs.txt、135440_sysfs_sda_partitions.txt、135434_df.txt、135604_df_data_h.txt、135604_proc_mounts.txt）

---

## C. 启动链

| 事实 | 值 | 证据 |
|---|---|---|
| `/proc/cmdline` 全文 | 见 raw；关键项：`root=/dev/dm-0 dm="system none ro,0 1 android-verity /dev/sde48"`、`androidboot.boot_devices=soc/1d84000.ufshc`、`androidboot.super_partition=system`、`buildvariant=userdebug`、`msm_drm.dsi_display0=dsi_ss_ea8074_notch_fhd_cmd_display:`、`androidboot.verifiedbootstate=orange`、`androidboot.veritymode=enforcing`、`androidboot.serialno=<DEVICE_SERIAL>`、`androidboot.cert=M1807E8A`、`androidboot.hwversion=7.9.0`、`androidboot.dtb_idx=-1347440721`（哨兵/无效值） | 135440_proc_cmdline.txt |
| boot_devices 是否 soc/1d84000.ufshc | **是**（cmdline、`ro.boot.boot_devices`、`ro.boot.bootdevice=1d84000.ufshc` 三处一致） | 135440_proc_cmdline.txt、135409_boot_props_selected.txt |
| boot 分区 | `boot -> /dev/block/sde45`，start 393,216 / size 131,072（512）= **64 MiB** | 135434_ls_key_links.txt、135506_sysfs_sdb_to_sdf.txt |
| boot header（解析） | magic `ANDROID!`，**header v1**，page size 4096，os version 17.0.0 / patch 2026-11，kernel 22,761,453 B，ramdisk 1,802,539 B，boot header size 1648，recovery_dtbo size 0 | 135612_unpack_bootimg.txt |
| header 内 cmdline | 与 /proc/cmdline 的**前段完全一致**，止于 `print-fatal-signals=1`（bootloader 追加的 root/dm/verifiedboot 等不在 header 内） | 135612_unpack_bootimg.txt |
| 解析来源说明 | **设备上的 boot 分区不可读**（`sde45` = `brw------- root root`）。改用**本机同一次构建产物** `rom/evolution-17/out/target/product/equuleus/boot.img`（67,092,480 B，正好 ≤64 MiB 分区，kernel 段与 `obj/KERNEL_OBJ/arch/arm64/boot/Image.gz-dtb` 2,276,1453 B 同尺寸）**只读拷贝到 /tmp/8ud-boot/ 解析，未写回设备** | 135958_local_artifacts.txt、135612_unpack_bootimg.txt |
| 是否 A/B | **否（A-only）**：`ro.build.ab_update=false`，`ro.boot.slot_suffix` 为空，无 `system_a/system_b`；仅引导链固件保留 `_a/_b`（xbl、abl、tz、hyp、aop、devcfg、keymaster、cmnlib、qupfw、storsec） | 135409_getprop_all.txt、135427_by_name_full.txt |
| 当前 slot | **无 slot**（A-only，UNKNOWN 不适用） | 同上 |
| dynamic_partitions | `ro.boot.dynamic_partitions=true`；`ro.boot.dynamic_partitions_retrofit` **未设置（空）**，但源码 `BOARD_SUPER_PARTITION_BLOCK_DEVICES := system vendor cust` + 实测 multi-slave dm 证明是 retrofit-多设备形态 | 135409_getprop_all.txt、135547_dm_topology.txt、BoardConfigCommon.mk:85 |
| vbmeta / 校验状态 | 属性：`ro.boot.verifiedbootstate=green`、`ro.boot.veritymode=enforcing`、`ro.boot.flash.locked=1`；**但同一 boot 的 /proc/cmdline 写 `androidboot.verifiedbootstate=orange`** → **两处矛盾，未解释，标 UNKNOWN 置信**。设备端 vbmeta 内容无法读（`sde8` 0700 root）。本机构建产物 `vbmeta.img` 的 `avbtool info_image`：Flags=**3**（verification+hashtree 均 disabled），Rollback Index 0，SHA256_RSA4096，release string `avbtool 1.4.0`，指纹 `Xiaomi/lineage_equuleus/...:17/CP2A.260605.016/eng.androi:userdebug/test-keys` — 该产物是否等于设备上的 vbmeta **UNKNOWN** | 135409_boot_props_selected.txt、135440_proc_cmdline.txt、135958_avbtool_local_vbmeta.txt |
| dtbo | 设备侧有 dtbo 分区（sde37，8 MiB）；但**本机构建不产 dtbo.img**（`out/target/product/equuleus` 下无 dtbo.img），内核以 `Image.gz-dtb`（含追加 dtb，按 `qcom,board-id` 选择）方式启动；`androidboot.dtb_idx=-1347440721` 为无效哨兵 | 135958_local_artifacts.txt、135440_proc_cmdline.txt |
| 运行中 DT 身份 | `model = "Xiaomi Technologies, Inc. Equuleus MP v2.1"`；`qcom,board-id = 00 00 00 4f 00 00 00 00` → **board-id 0x4f = 79, subtype 0**；`qcom,msm-id = 00 00 01 41 00 02 00 01` → sdm845(0x141=321), version 2, rev 1。dts 链：`equuleus-mp-v2.1.dts → equuleus-mp.dtsi → equuleus-p1.dtsi → equuleus-p0.dtsi` | 135635_dt_ids.txt；dts 目录实测（rom/evolution-17/kernel/xiaomi/sdm845/arch/arm64/boot/dts/qcom/） |

---

## D. 硬件节点（实测优先；与 dts 声明不一致处已显式标注）

### D.1 屏下指纹 goodix
| 项 | 实测 | 证据 |
|---|---|---|
| 总线/地址 | **无 i2c 地址**。驱动以 platform 设备绑定：`/sys/bus/platform/drivers/goodix_fp/soc:fingerprint_goodix`；i2c 总线上（4 条总线 13 个设备）**没有** goodix 节点；spi 上只有 `spi0.0 = qcom,wcd-spi-v2` | 135617_i2c_devices.txt、135650_i2c_details.txt、135626_spi_input_drivers.txt、135635_goodix_bind.txt |
| irq | **tlmm 121**（`/proc/interrupts: 376: … msmgpio-dc 121 Edge  gf`，实时计数 2） | 135644_interrupts_gpio_all.txt；DT `goodix,gpio-irq = <&tlmm 121 0>`（135708_dt_goodix_full.txt） |
| 复位引脚 | **tlmm 37**（DT `gooidx,gpio-reset`，注意 dts 里就是这个拼写） | 135708_dt_goodix_full.txt |
| 电源引脚 | **tlmm 94**（DT `fp-gpio-pwr`；由 `fp_vdd_vreg` 供电：`regulator-name=fp_vdd_vreg`, gpio=`<&tlmm 94 0>`, always-on, 4000 us） | 135708_dt_goodix_full.txt、135750_dt_force_vdd.txt |
| `force_vdd_vreg` 是否 tlmm96 | **是** —— 但它是**压感 NDT 的供电**（`ndt,vdd-supply = <&force_vdd_vreg>`），**不是**指纹供电。实测 DT 节点存在，gpio cell = `0x60 = 96`，`regulator-name=force_vdd_vreg`，`regulator-boot-on` | 135750_dt_force_vdd.txt、dts equuleus-p0.dtsi:117-124 |
| 同名竞争实现 | DT 里 **`fingerprint_synaptics` 也是 `status="ok"`**，用**完全相同**的 pin（reset 37 / ready(irq) 121）→ 两驱动同时 enabled，属需处理的冲突点 | 135708_dt_goodix_full.txt、135743_dt_fp_node_ls.txt |
| 输入设备 | `input1 = uinput-goodix`（用户态 uinput，非内核 event 直通） | 135626_spi_input_drivers.txt |

### D.2 FTS 触控
| 项 | 实测 | 证据 |
|---|---|---|
| i2c 地址 | **0x49 @ i2c-3 (a98000.i2c)**，`3-0049 name=fts compat=st,fts`，`input4=fts` | 135650_i2c_details.txt、135626_spi_input_drivers.txt |
| irq | **tlmm 31**（`/proc/interrupts: 286: … msmgpio-dc 31 Level fts`，计数 35760）；DT `interrupts = <31 0x2008>` | 135644_interrupts_gpio_all.txt、dts:522 |
| reset | **tlmm 32**（`fts,reset-gpio = <&tlmm 32 0x00>`，`fts,reset-gpio-enable`）—— 与 dipper 同值 | dts equuleus-p0.dtsi:533 |
| 固件名 | **`st_fts_e8.ftb`**（`fts,default-fw-name` / 子节点 `fts,fw-name`） | dts equuleus-p0.dtsi:544,547 |

### D.3 NDT 压感
| 项 | 实测 | 证据 |
|---|---|---|
| 节点 | **ndt@50（compatible `ndt,press-f60`）与 ndt@72（`ndt,press-m65`）都在 i2c-3 (a98000.i2c)**，两者均存在并已 probe（`input2 = ndt_force`） | 135650_i2c_details.txt、135804_dt_spi_tas_ndt.txt、135626_spi_input_drivers.txt |
| irq113 | **DT 声明 `ndt,irq-gpio = <&tlmm 113 0>`（实测 cell `0x71 = 113`），但 `/proc/interrupts` 中没有 tlmm113/ndt 条目**（113 号被 WLAN_CE_2/PDC-GIC 448 占用，属不同 irq domain）。原因 UNKNOWN（可能 gpio-irq 仅在需要时申请），**不推测** | 135820_ndt_irq113_check.txt、135812_dt_ndt_irq.txt、135644_interrupts_gpio_all.txt |
| 供电 | `ndt,vdd-supply=<&force_vdd_vreg>`（tlmm96）、`ndt,vddio-supply=<&disp_vddio_vreg>` | dts equuleus-p0.dtsi:552-572 |

### D.4 TAS2557 功放
| 项 | 实测 | 证据 |
|---|---|---|
| i2c 地址 | **0x4c @ i2c-2 (894000.i2c)**，`2-004c name=tas2557 compat=ti,tas2557` | 135650_i2c_details.txt |
| irq | **tlmm 30**（`/proc/interrupts: 285: … msmgpio-dc 30 Level tas2557`） | 135644_interrupts_gpio_all.txt |
| spk_id 引脚 | **无** —— 实测 DT 节点属性只有 `ti,bypass-tmax / ti,cdc-reset-gpio / ti,i2s-bits / ti,irq-gpio`，**不存在 spk-id-gpio**；对照 dipper dts 有 `spk_id_pin: spk-id-pin@27` 与 `spk_id_*` pinctrl | 135804_dt_spi_tas_ndt.txt；dts dipper-p0.dtsi:142、dipper-p0-pinctrl.dtsi:243 |
| 固件 | `/vendor/firmware/tas2557_uCDSP.bin` 存在（该目录仅 21 个文件） | 135626_fw_slpi.txt |

### D.5 EA8074 面板
| 项 | 实测 | 证据 |
|---|---|---|
| 活动面板节点 | `/proc/device-tree/soc/qcom,mdss_dsi_ss_notch_fhd_ea8074_cmd`（cmdline `msm_drm.dsi_display0=dsi_ss_ea8074_notch_fhd_cmd_display`） | 135650_dt_soc_names.txt、135440_proc_cmdline.txt |
| ESD 检测方式 | **`qcom,mdss-dsi-panel-status-check-mode = "reg_read"`**；`panel-status-command = 06 01 00 01 00 00 01 0a | … 01 0d` → 读 **DCS 0x0A 与 0x0D**；`panel-status-read-length = 1,1`；`panel-status-value = 0x9c, 0x00` —— **与预期完全一致**；`panel-status-command-state = "dsi_hs_mode"` | 135659_dt_panel_values.txt |
| esd-check-enabled | **属性存在（boolean，0 长度）** | 135659_dt_panel_props_list.txt、135659_dt_panel_values.txt |
| 私有 on-command | **无** —— 面板属性表里没有 `panel-on-command`/私有 on 序列（与 dipper 的私有 on-command 形成差异） | 135659_dt_panel_props_list.txt |
| TE | `qcom,platform-te-gpio` 存在；`/proc/interrupts: 265: … msmgpio-dc 10 Edge TE_GPIO` → **tlmm 10** | 135644_interrupts_gpio_all.txt |
| 分辨率 | UNKNOWN（本次未采 `qcom,mdss-dsi-panel-width/height`：属性名不在该节点，改用 `/sys/class/drm` 未展开；不推测） | — |
| ESD err irq | **无 `esd-err-irq-gpio`**（dipper 有 tlmm52）；实际用 reg_read 轮询 | 135659_dt_panel_props_list.txt |

### D.6 其它外设（用于后续 patch 定位）
| 项 | 实测 | 证据 |
|---|---|---|
| slpi 固件名 | **`slpi_us`**（DT 声明 `ssc_sensors: qcom,msm-ssc-sensors { qcom,firmware-name = "slpi_us"; }`，dts equuleus-p0.dtsi:976-980；dipper 为 `slpi_dp`）。设备侧直接验证 **UNKNOWN**：`/vendor/firmware_mnt/image` 为 0700 root 不可读，`/vendor/firmware/` 中无 slpi 文件 | dts:976-980、135617_firmware_names.txt、135626_fw_slpi.txt、135743_dt_slpi_nodes.txt |
| torch/LED | `0-0063 leds-lm3644`；irq `lm3644_ito_det = tlmm 119`（echo `leds-lm3644`）；另有 `0-0034 rtmv20` | 135650_i2c_details.txt、135644_interrupts_gpio_all.txt |
| NFC | `1-0028 nq-nci`，irq tlmm 63 | 135650_i2c_details.txt、135644_interrupts_gpio_all.txt |
| 辅助 PMIC 链路 | `0-0008/0-000c i2c-pmic`；UART wakeup tlmm48、hall_key tlmm124、sdhci cd tlmm126、ttyBCM tlmm129 | 135650_i2c_details.txt、135644_interrupts_gpio_all.txt |
| 电池 | DT `qcom,e1_atl_3000mAh` 与 `qcom,e1_coslight_3070mAh` 两套 profile 均存在（**3000 mAh 命名与 3070 mAh 命名并存**） | 135635_dt_vendor_list.txt |

### D.7 内存保留区（实测 reg，4K 对齐解析）
| 节点 | 地址 | 大小 | 证据 |
|---|---|---|---|
| removed_region@85fc0000 | 0x85fc0000 | 0x04940000 = 76,546,048 B = 73 MiB | 135720_dt_reserved_regs.txt |
| qseecom_region@0x8ab00000 | 0x8ab00000 | 0x01400000 = 20 MiB | 同上 |
| ramdump_fb_region@af000000 | 0xaf000000 | 0x01000000 = 16 MiB | 同上 |
| ramoops@b0000000 | 0xb0000000 | 0x00400000 = 4 MiB | 同上 |
| slpi_region@0x96b00000 | 0x96b00000 | 0x01400000 = 20 MiB | 同上 |
| adsp_region@0x8c500000 | 0x8c500000 | 0x01e00000 = 30 MiB | 同上 |
| （完整清单） | 还有 camera/gpu/ipa_gsi/ips_fw/mba/modem/pil_spss/video/wlan_fw/xbl/cont_splash/secure_display | 见 raw | 135716_dt_reserved_chosen.txt |

---

## 方法学备注（重要，避免误读）

1. **`find` 在 `/proc/device-tree` 上不可靠**：本次 `find -iname "*ea8074*"`、`"*slpi*"` 返回空，但对应节点实际存在（`ls` 可见）。凡“找不到”的结论一律改由 `ls` 直接确认，否则不写 UNKNOWN 以外的东西。
2. **`sgdisk` 在本机 toybox 下不支持 `-p`**（`invalid option -- p`），且 shell 无权限打开 `/dev/block/sda`（errno 13）。GPT 表以 sysfs `start/size/PARTNAME` 重建，**类型 GUID 无法获取**。
3. **`dmesg` 被内核策略禁止**（`klogctl: Operation not permitted`，raw/20261201T135617_dmesg_try.txt），故未用 dmesg 作为证据源；全部改用 sysfs / `/proc/interrupts` / `/proc/device-tree` / `getprop`。
4. 采集期间 adb 上出现一台**无关的无线设备**（`RMX5010`），首次命令因 “more than one device” 失败（raw/20261201T135405_* 保留原始报错）。随后所有命令固定 `adb -s <DEVICE_SERIAL>`，**未 kill-server、未断开任何设备**。

---

## BLOCKED（需人工决策，本次未执行）

- **BLOCKED-1：GPT 类型 GUID / 分区属性不可得。** `sgdisk -p /dev/block/sda` 需要 root（shell uid 2000 打不开 0700 块设备）。要拿到 GUID 需满足其一：`adb root`（本 ROM `ro.debuggable=0`，不可用）、设备端 root、或在 recovery/TWRP 下读 `sgdisk`。**决定权交给人工。**
- **BLOCKED-2：`lpdump` 逻辑分区 group 明细不可得。** 同上，`/dev/block/by-name/system` 0700 root → `Failed to read metadata.`。尺寸已用 dm 实测替代；**group 名/占用、`lp_metadata` 分区表快照仍需 root**。
- **BLOCKED-3：设备端 boot.img / vbmeta.img / dtbo.img 原始字节不可读**（0700 root）。本次改用本机构建产物解析 boot header，**不能证明设备上 boot 与该产物逐字节相同**（虽尺寸吻合 64 MiB 且 kernel 段长度与 `Image.gz-dtb` 一致）。
- **BLOCKED-4：串口/内核日志**（dmesg 被禁）→ 面板初始化、goodix probe 时序等无日志级证据。