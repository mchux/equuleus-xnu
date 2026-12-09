# D-1 任务报告：fastboot 写入 darwin.img → darwin 分区

**最终结论：✅ 刷写成功（经 fastbootd 路径）。**
- 写入命令：`fastboot -s <DEVICE_SERIAL> -S 256M flash darwin work/images/darwin.img`（在 **fastbootd** 下执行）
- 结果：`Sending sparse 'darwin' 1/30 … 30/30` 全部 OKAY、`Writing 'darwin'` ×30 全部 OKAY、**0 FAILED**、`Finished. Total time: 234.519s`
- 分区几何未变：fastbootd `partition-size:darwin: 0x5FFFFB000` = 50,331,608 × 512 B = 24.00 GiB；Android 侧 `sda22=50331608`
- Android 完好：`boot_completed=1`、`release=17`、`sda21=186826752`、`/data` 87G、RW 测试通过
- 内容级校验：**UNKNOWN（Android uid=2000 读不了块设备）→ 需在 recovery 下 `dd | sha256sum` 复核，期望 `9efb156f…735560`**

- 设备：`<DEVICE_SERIAL>`（Xiaomi Mi 8 Pro `equuleus`，Android 17）
- 主机：`fastboot 37.0.0p1-android-tools`
- 全程**未写**除 `darwin`/`sda22` 之外的任何分区；未做 `erase`/`-w`/`set_active`/`oem`/`flashing`；未动 GPT；未格式化 darwin；镜像未被修改。

---

## D-0 刷前校验（全部通过，第 5 项按指示记 UNKNOWN）

| # | 检查项 | 期望 | 实测 | 结果 |
|---|---|---|---|---|
| 1 | `ls -l work/images/darwin.img` | 8,365,539,328 B | `8365539328` | ✅ |
| 2 | `sha256sum work/images/darwin.img` | `9efb156f…735560` | `9efb156f417e32b6f92d709af33c0e8e584693c3fbd29eaf139b57eee3735560` | ✅ |
| 3 | `adb devices -l` / `boot_completed` | device / 1 | `device usb:1-7 product:equuleus model:MI_8_Pro` / `1` | ✅ |
| 4a | `/dev/block/by-name/darwin` | 存在 | `-> /dev/block/sda22` | ✅ |
| 4b | `/sys/block/sda/sda22/size` | 50,331,608 | `50331608` | ✅ |
| 5 | darwin 前 1 MiB sha256 | — | `e3b0c442…b855`（**空输入**哈希，`dd` 报 `Permission denied`） | ⚠️ UNKNOWN |

第 5 项为 shell(uid=2000) 无块设备读权限所致，`e3b0c44…` 是空输入 sha256，**不代表分区为空**；按任务指示不据此停止。

## 路线 A：abl bootloader fastboot —— ❌ 不可行（两次失败）

### A-1 进 bootloader（17:08:28）
```
adb -s <DEVICE_SERIAL> reboot bootloader   → exit 0
fastboot devices                    → "<DEVICE_SERIAL>	 fastboot"     ✅ 首次即出现
fastboot -s <DEVICE_SERIAL> getvar partition-size:darwin
  → getvar:partition-size:darwin   FAILED (Write to device failed (No such file or directory))
fastboot -s <DEVICE_SERIAL> getvar all     → 挂起，120 s 超时
```
随后设备从 USB 完全消失（`lsusb` 无手机 VID、`adb` 空），持续轮询 ~10 分钟无恢复 → 用户第一次物理重启。

### A-2 重试刷写（17:20:58，用户重启后设备回 bootloader `18d1:d00d`）
```
Warning: skip copying darwin image avb footer (darwin partition size: 0, darwin image size: 8365539328).
Invalid sparse file format at header magic
Sending sparse 'darwin' 1/30 (260763 KB)           FAILED (Write to device failed (No such device))
fastboot: error: Command failed
```
耗时 ~5 s（第 1/30 块即失败），设备再次掉线。

**根因（已确认）**：`darwin partition size: 0` 是 **abl 自己报告的值** —— Qualcomm abl 有独立分区视图，不认识我们在 GPT 里新增的 `darwin` 条目，对它的任何写入都触发 USB 掉线。与 `pending-report.md:304` 预判一致。
→ **`fastboot flash darwin` 在 abl bootloader 上不可能成功**（与 `getvar`、`-S`、线缆无关）。已停止该路线，未再重试。

## 路线 B：fastbootd —— ✅ 成功（本次实际执行）

### B-1 环境确认（17:26:21）
```
fastboot devices  → "<DEVICE_SERIAL>	 fastbootd"          ← 关键差异：fastbootd 而非 bootloader
lsusb             → 18d1:4ee0 Google Inc. Nexus/Pixel Device (fastboot)
adb devices       → 空
```
按指示**未发任何 getvar**，直接试刷。

### B-2 刷写（后台，17:26:24 → 17:30:18，日志 `d1-flashd.log`）
```
setsid nohup fastboot -s <DEVICE_SERIAL> -S 256M flash darwin <WORKSPACE>/work/images/darwin.img \
  > work/8ud-baseline/d1-flashd.log 2>&1 &
```
- 日志共 62 行；`OKAY` 计数 **60**；`FAILED` 计数 **0**
- 进度：`Sending sparse 'darwin' 1/30 … 30/30`，每块后跟 `Writing 'darwin' … OKAY`
- 单块大小 232,844–262,141 KB（sparse 编码，零块以 FILL 压缩 → 传输总量 7,671,771 KB ≈ 7,312 MiB < 镜像 7,978 MiB 属正常）
- **`Finished. Total time: 234.519s`**（≈ 3 min 55 s），无 `partition size: 0` 警告
- 写入目标唯一：`grep "Writing '…'"` → `30  Writing 'darwin'`（无其他分区）

### B-3 刷后 fastbootd 校验（17:31:0x）
```
fastboot -s <DEVICE_SERIAL> getvar partition-size:darwin
  → partition-size:darwin: 0x5FFFFB000        (= 25,769,783,296 B = 50,331,608 × 512 = 24.00 GiB ✅)
  → Finished. Total time: 0.006s               (fastbootd 下 getvar 安全，未挂死)
```
写入覆盖范围（镜像 8,365,539,328 B ÷ 4096 = 2,042,368 个 LBA）：
**LBA 23,746,560 … 25,788,927**，远小于分区末尾 30,038,010 → 无越界。

## D-4 回 Android 验证（`fastboot reboot` 17:31:25 → 17:33:27 已 device）

| 检查项 | 期望 | 实测 | 结果 |
|---|---|---|---|
| `sys.boot_completed` | 1 | `1` | ✅ |
| `ro.build.version.release` | 17 | `17` | ✅ |
| `/sys/block/sda/sda21/size` | 186,826,752 | `186826752` | ✅ 未变 |
| `/sys/block/sda/sda22/size` | 50,331,608 | `50331608` | ✅ 几何未变 |
| `df -h /data` | ≈ 87G | `/dev/block/sda21 87G 1.6G 81G 3%` | ✅ |
| RW 测试 | ok | `echo ok > /data/local/tmp/d1 && cat && rm` → `ok`，exit 0 | ✅ |
| darwin 内容读回 | NXSB 等 | `dd if=/dev/block/sda22` → `Permission denied`（uid=2000，无 su） | ⚠️ UNKNOWN |

**内容级校验结论：UNKNOWN_NEED_RECOVERY** —— Android 无 root，读不了块设备；`which su` 不存在。
建议在 recovery（uid=0）下执行：
```
dd if=/dev/block/sda22 bs=1M count=7978 | sha256sum
# 期望 9efb156f417e32b6f92d709af33c0e8e584693c3fbd29eaf139b57eee3735560
```

## 路线 C：recovery 分块 dd —— 未使用（B 已成功，避免多余风险）

## 变更 / 落盘
- `work/8ud-baseline/d1-flash-darwin-report.md`（本报告）
- `work/8ud-baseline/d1-flash.log`（路线 A 失败日志，281 B）
- `work/8ud-baseline/d1-flash.start`、`d1-flashd.start`（时间戳）
- `work/8ud-baseline/d1-flashd.log`（路线 B 成功日志，62 行）
- 设备变更仅限 `/dev/block/sda22`（darwin）；GPT、sda21/`/data`、其余分区未改；镜像未改（sha256 17:34 复验一致）

## 残留风险
1. **内容未回读校验**（UNKNOWN）。若需强证明，须 recovery 下 sha256 读回。
2. 路线 A 的两次掉线各有一块 ≤256 MiB 在 Sending 阶段中断；这些字节已被路线 B 的完整写入覆盖（同一 sda22 头部区域），但若路线 B 曾跳过某些零块（FILL），理论上仍以整段重写为准——本次 30/30 全块 OKAY 已覆盖全镜像。
3. abl 不认识 `darwin` 意味着**未来任何 bootloader 侧操作（如 `fastboot flash`、`fastboot -w`）都不涉及该分区**；若需 abl 侧可见，需重刷 abl 或让 abl 重新读取 GPT（本任务未尝试，禁止改动）。

---

# 附录 D：读回校验（recovery 下 sha256 全量读回，纯读零写）

任务：E — 在 recovery（uid=0）下读回 `/dev/block/sda22` 前 8,365,539,328 B 并比对 sha256。本阶段**无任何写操作**：未 `dd` 写块设备、未 `sgdisk`、未 `fastboot`、未格式化/wipe、未挂载或卸载 darwin。

## D.1 recovery 身份确认

```
$ adb -s <DEVICE_SERIAL> reboot recovery          # exit=0, 17:35 左右
$ sleep 60
$ adb -s <DEVICE_SERIAL> devices -l
<DEVICE_SERIAL>   recovery usb:1-7 product:equuleus model:MI_8_Pro device:equuleus transport_id:4

$ adb -s <DEVICE_SERIAL> shell id
uid=0(root) gid=0(root) groups=0(root),1004(input),1007(log),1011(adb),1015(sdcard_rw),
1028(sdcard_r),1078(ext_data_rw),1079(ex_obb_rw),3001(net_bt_admin),3002(net_bt),
3003(inet),3006(net_bw_stats),3009(readproc),3011(uhid),3012(readtracefs) context=u:r:su:s0

$ adb -s <DEVICE_SERIAL> shell "cat /sys/block/sda/sda22/size; cat /sys/block/sda/sda22/dev"
50331608
259:6
```
- recovery 模式 ✅，**uid=0(root) ✅**，`sda22` = 50,331,608 × 512 B = 24.00 GiB（几何未变，仅写入前 8.36 GB）。

## D.2 读回命令与完整输出

一次性 60 秒首轮即到位，未触发重试；未反复 reboot（全程 reboot 2 次：进 recovery 1 次、回 Android 1 次）。

镜像侧基准（本机先复验，排除本地镜像被改）：
```
$ sha256sum work/images/darwin.img
9efb156f417e32b6f92d709af33c0e8e584693c3fbd29eaf139b57eee3735560  work/images/darwin.img
$ stat -c %s work/images/darwin.img
8365539328
```

读回（`count=7978` MiB = 8,365,539,328 / 1,048,576）：
```
$ adb -s <DEVICE_SERIAL> shell "dd if=/dev/block/sda22 bs=1M count=7978 2>/dev/null | sha256sum"
9efb156f417e32b6f92d709af33c0e8e584693c3fbd29eaf139b57eee3735560  -
```
日志：`work/8ud-baseline/d1-readback.log`（68 B，17:36:16 启动 → 17:37 出结果，约 60–90 s）。

独立字节数/退出码复验（同样纯读，不抑制 stderr，专门看 dd 自身统计，排除“提前截断也能撞哈希”的可能）：
```
$ adb -s <DEVICE_SERIAL> shell "dd if=/dev/block/sda22 bs=1M count=7978 of=/dev/null; echo DD_EXIT=\$?"
7978+0 records in
7978+0 records out
8365539328 bytes (7.7 G) copied, 13.266 s, 601 M/s
DD_EXIT=0
```
日志：`work/8ud-baseline/d1-readback-count.log`。

## D.3 实测 vs 期望

| 项 | 期望 | 实测 | 结果 |
|---|---|---|---|
| 读回 sha256 | `9efb156f417e32b6f92d709af33c0e8e584693c3fbd29eaf139b57eee3735560` | `9efb156f417e32b6f92d709af33c0e8e584693c3fbd29eaf139b57eee3735560` | ✅ 完全一致 |
| 读取字节数 | 8,365,539,328 | `7978+0 records in / out` = `8365539328 bytes` | ✅ |
| dd 退出码 | 0 | `DD_EXIT=0` | ✅ 无读错误 |
| 记录计数 | `7978+0`（无 partial） | `7978+0` | ✅ 无短读 |
| `sda22` 几何 | 50,331,608 扇区 | `50331608`（`259:6`） | ✅ 未被动过 |

四项不符定位（头部 1 MiB / NXSB 魔数 / 尾部 1 MiB / 非零起点探测）：**未触发**——整体哈希相等已是最强证据，无需片段级定位，故 `mismatch_analysis` 为 `null`。

## D.4 回 Android 无损伤确认

```
$ adb -s <DEVICE_SERIAL> reboot     # exit=0, 17:39:40
$ sleep 120
$ adb -s <DEVICE_SERIAL> devices -l
<DEVICE_SERIAL>   device usb:1-7 product:equuleus model:MI_8_Pro device:equuleus transport_id:5

$ adb -s <DEVICE_SERIAL> shell "getprop sys.boot_completed; cat /sys/block/sda/sda21/size; \
    cat /sys/block/sda/sda22/size; df -h /data; getprop ro.build.version.release"
1
186826752
50331608
Filesystem       Size Used Avail Use% Mounted on
/dev/block/sda21  87G 1.7G   81G   3% /data/user/0
17
```

| 检查项 | 期望 | 实测 | 结果 |
|---|---|---|---|
| `sys.boot_completed` | 1 | `1` | ✅ |
| `ro.build.version.release` | 17 | `17` | ✅ |
| `sda21` | 186,826,752 | `186826752` | ✅ |
| `sda22` | 50,331,608 | `50331608` | ✅ |
| `/data` | ≈ 87G | `87G, 1.7G used, 81G avail` | ✅ |

## D.5 结论

**PASS（分区内容 = `work/images/darwin.img`）**

- `/dev/block/sda22` 前 8,365,539,328 B 的 sha256 与本地 `darwin.img` **逐字节完全一致**，且 dd 报告 `7978+0` 全量记录、退出码 0、无短读/无 I/O 错误。
- 由此为路线 B（`fastboot -S 256M flash darwin`，30/30 chunks OKAY）提供了**内容级终局证明**；路线 A 中两处中断的 ≤256 MiB 片段确认已被完整覆盖，附录 C 残留风险 1（内容 UNKNOWN）**就此关闭**。
- 全过程零写操作（读回为 `dd ... of=/dev/null` 与 stdout 管道，未写块设备）；未挂载/卸载 darwin；未使用任何 `fastboot` 子命令；未修改 GPT。
- Android 侧回滚正常：开机完成、`/data` 可读写、sda21/sda22 几何与擦写前一致。
- 残留（非阻塞）：24 GiB 分区**仅前 8.36 GB 有内容**，其余 15.64 GiB 为刷写前既有数据/fastboot 未触及区域；abl 仍不认识 `darwin` GPT 条目（属既有已知限制，不影响内容正确性）。

## D.6 本阶段落盘

- `work/8ud-baseline/d1-readback.log`（读回 sha256 输出，68 B）
- `work/8ud-baseline/d1-readback-count.log`（dd 字节数/退出码复验）
- `work/8ud-baseline/d1-flash-darwin-report.md`（本附录 D 追加，未改动正文与附录 A/B/C）
