# I 任务：刷入「真实 DTB」boot 镜像后的首次引导测试

- 时间：2025-12-01 18:23:54 – 18:32:40（本地时间）
- 设备：Xiaomi Mi 8 Pro（equuleus），serial `<DEVICE_SERIAL>`
- 结论一句话：**`boot` 分区写入成功（`Sending OKAY` / `Writing OKAY`，partition-size 0x4000000），但引导后 USB 全程零枚举（t+15s…t+500s 共 9 个时间点 `fastboot`/`adb`/`lsusb` 全空，且主机 kernel log 只有 1 条 `USB disconnect`、无任何重新枚举记录），Android 也未回落 ⇒ **仍为分支 C（卡 logo、USB 全静默）**，`xnuloader` 未出现。需用户物理按键进 recovery 恢复 `boot`。**

> **写入声明**：本次唯一被写的分区是 `boot`（`/dev/block/sde45`）。未使用 `erase` / `-w` / `set_active` / `sgdisk` / 格式化；未执行 `adb reboot bootloader`（全程走 fastbootd）；未对 abl 发送任何 fastboot 命令。

---

## 1. 刷前确认（I-0）

| 项 | 实测值 | 期望 | 判定 |
|---|---|---|---|
| `adb devices -l` | `<DEVICE_SERIAL> device usb:1-7 product:equuleus model:MI_8_Pro device:equuleus` | `device` | ✔ |
| `getprop sys.boot_completed` | `1` | 1 | ✔ |
| `getprop ro.build.version.release` | `17` | 17 | ✔ |
| 镜像大小 | `6,555,648` B | 6,555,648 | ✔ |
| 镜像 sha256 | `abadc77e79f00934e5a51d3d26db6566d7ab04d165f4665da3e8c1a0ace904e2` | `abadc77e…` | ✔ |
| 备份大小/sha | `67,108,864` B / `0de4cd55dd19680fb764cdbea0cefa528ccb5589901fa6cb4d69ea7cd1225559` | 同 | ✔ |

### 1.1 append-DTB 直接解自镜像本体（不看日志）

方法：Android boot header（`ANDROID!`, header_version=1, page_size=2048, kernel_size=6,549,597）→ 取第 1 页之后的 kernel 段 → 段内 gzip 解压成功（`eof=True`, `unused=0`, 解出 7,340,296 B）→ kernel 段尾部 FDT magic `d00dfeed`（偏移 6,068,920，`fdt totalsize` 字段 = 480,677 = 实际长度，自洽）。

```
dtb offset 6068920  len 480677
dtb sha256 = 51f75a8699ab2cb6a40efd029bcc0ae01b82e6b986ad2e218a1b357919beffa4
fdt totalsize field 480677  matches_len True
```

FDT 结构块解析结果：

```
/ model = Xiaomi Technologies, Inc. Equuleus MP v2.1
/ qcom,board-id cells ['0x4f', '0x0']          # = 79
```

- 镜像内 append-DTB sha256 `51f75a86…` = `work/runs/h1-real-dtb/equuleus-real.dtb` 的 sha256（一致，`SHA256SUMS` 亦一致）。
- `strings` 全表检索：`"Xiaomi Technologies, Inc. Equuleus MP v2.1"` 存在，**`Dipper` 0 命中** ⇒ 原先的 dipper 副本确已被替换。
- **判定：append-DTB 就是 equuleus，model/board-id 均正确，可以刷。**

---

## 2. 进 fastbootd（I-1，未碰 abl）

```
18:23:57  adb -s <DEVICE_SERIAL> reboot fastboot        # exit 0
18:24:41  sleep 40 结束
18:24:42  fastboot devices
          <DEVICE_SERIAL>	 fastbootd                    # ✔ 带 "d"，是 fastbootd 不是 abl
18:24:42  lsusb | grep -E '18d1|2717|05c6'
          Bus 001 Device 043: ID 18d1:4ee0 Google Inc. Nexus/Pixel Device (fastboot)   # ✔ fastbootd 的 PID
```

刷前 Android 侧基线为 `Bus 001 Device 042: ID 18d1:4e11 Google Inc. Nexus One`（18:23:54，MTP/adb 复合）。
→ `18d1:4e11 → 18d1:4ee0` 的变化即 Android→fastbootd 的确认证据。

---

## 3. 写 boot（I-2）

```
18:24:44  $ fastboot -s <DEVICE_SERIAL> flash boot work/runs/h1-real-dtb/boot-equuleus.img
          Sending 'boot' (6402 KB)                           OKAY [  0.157s]
          Writing 'boot'                                     OKAY [  0.038s]
          Finished. Total time: 0.211s
          exit=0

18:24:44  $ fastboot -s <DEVICE_SERIAL> getvar partition-size:boot
          partition-size:boot: 0x4000000                     # 64 MiB，符合
          Finished. Total time: 0.004s
```

6402 KB = 6,555,648 B（fastboot 以 KiB 显示），与镜像一致。

---

## 4. 引导与探测时间线（I-3）

```
18:24:48  $ fastboot -s <DEVICE_SERIAL> reboot
          Rebooting                                          OKAY [  0.000s]
          exit=0
18:24:48  kernel: usb 1-7: USB disconnect, device number 43   # 设备从 USB 消失
```

| t | 时刻 | `fastboot devices` | `adb devices` | `lsusb`(18d1/2717/05c6) |
|---|---|---|---|---|
| +15s | 18:25:05 | 空 | 空 | **无** |
| +30s | 18:25:21 | 空 | 空 | **无** |
| +45s | 18:25:36 | 空 | 空 | **无** |
| +60s | 18:25:51 | 空 | 空 | **无** |
| +90s | 18:26:24 | 空 | 空 | **无** |
| +120s | 18:26:54 | 空 | 空 | **无** |
| +180s | 18:27:56 | 空 | 空 | **无** |
| +240s | 18:28:56 | 空 | 空 | **无** |
| +400s | 18:30:45 | 空 | 空 | **无** |
| +500s | 18:32:25 | 空 | 空 | **无** |

主机 USB 全表 diff（`lsusb` 前/后）：
- t+120s：`NO USB CHANGE`（主机仍见 8 个自有设备 + 2 个 root hub，**手机条目彻底消失**）
- t+240s：`NO USB CHANGE`
- `adb kill-server && adb start-server && adb devices -l` → `List of devices attached`（空）

主机 kernel log 自 18:24:30 起，与手机相关的只有：
```
12月 01 18:24:48 <HOSTNAME> kernel: usb 1-7: USB disconnect, device number 43
```
（其后无任何 `new high-speed USB device` / 重新枚举记录 ⇒ 不是「枚举了但驱动不认」，而是**设备侧根本没有发起 USB 连接**。）

`18:32:40` 收尾复测：`fastboot devices` 空、`adb devices` 空、`lsusb` 无 18d1/2717/05c6。

---

## 5. 分支判定

| 分支 | 判据 | 本次 |
|---|---|---|
| A | 出现 `xnuloader` | ✘ 从未出现（10 个时间点 0 次） |
| B | 出现新 USB 设备但非 xnuloader | ✘ 无任何新 USB 设备 |
| C | USB 全空、无 adb 回落 | **✔ 即此分支** |

- `xnuloader_seen = false`，`stage/oem run` **未执行**（无目标设备）。
- `branch = C`。Android **没有**回落（500 秒内 `adb` 一次都没出现）。
- 与 f1（dipper DTB 版）现象**完全一致**：米 logo + USB 零枚举（f1 的 5 分钟 11 点全空，本次 8 分钟 10 点全空）。
  → **结论：换用真实 equuleus DTB 并没有改变引导行为。** 说明断点很可能**不在 DTB 的 model/board-id**，而在更早的位置（BootShim 取到执行权后到 UEFI USB 初始化之前），或 DTB 之外的因素（如 DTB 内容/内存节点与 UEFI 期望不符、镜像 header/page-size/AVB 对 abl 的影响等）。这一点值得下一步单独分析：**DTB 修复不是本故障的根因**。
- 未能观测到屏幕内容（无人值守），但从「USB 零枚举 + 无回落」可以断定设备停在早期引导阶段。

### 参考：如果出现分支 A，本应执行的命令（本次未跑到）
```
fastboot -s xnuloader getvar product
fastboot -s xnuloader oem ramdisk
fastboot -s xnuloader stage work/runs/g6-a-conservative/flashboot.apfs   # h1-real-dtb/ 目录内无 flashboot.apfs
fastboot -s xnuloader stage work/runs/g6-a-conservative/payload.bin
fastboot -s xnuloader oem run
```
（stage 源文件来源说明：`work/runs/h1-real-dtb/` 只有 `boot-equuleus.img` / `equuleus-real.dtb` / `SHA256SUMS`，无 `flashboot.apfs`/`payload.bin`；最近一次构建产物在 `work/runs/g6-a-conservative/`，另有 `work/hackios/userland/flashboot.apfs`、`work/runs/g5-equuleus-payload/`。）

---

## 6. 恢复 boot 分区（**需用户物理操作，本次未执行任何恢复写入**）

设备当前 USB 全静默，主机无法下发任何命令。

### 用户操作（唯一需要人工的一步）
1. **长按电源 10–15 秒** 强制关机。
2. 关机瞬间按 **音量上 + 电源** 进 recovery。
   - 若进了「米兔」fastboot 画面 ⇒ 按成了音量下，长按电源重来。
   - **不要**在 abl fastboot 里发任何 fastboot 命令。

### 进入 recovery 后（主机侧执行）
```bash
# 0) 确认在 recovery（期望 <DEVICE_SERIAL>  recovery）
adb -s <DEVICE_SERIAL> devices -l

# 1) 先做只读校验：确认刚才的 flash 真的写进去了（不强求，但很有价值）
adb -s <DEVICE_SERIAL> shell "dd if=/dev/block/sde45 bs=2048 count=3201 2>/dev/null | sha256sum"
#    期望 = abadc77e79f00934e5a51d3d26db6566d7ab04d165f4665da3e8c1a0ace904e2（6,555,648 B）

# 2) 推送备份并写回（备份只在主机侧持久保存；recovery 里 /tmp 是 tmpfs，重启即丢）
adb -s <DEVICE_SERIAL> push work/8ud-baseline/boot-backup.img /tmp/boot-backup.img
adb -s <DEVICE_SERIAL> shell "dd if=/tmp/boot-backup.img of=/dev/block/sde45 bs=1M; sync"

# 3) 读回校验（必须完全等于备份 sha）
adb -s <DEVICE_SERIAL> shell "dd if=/dev/block/sde45 bs=1M count=64 2>/dev/null | sha256sum"
#    必须 = 0de4cd55dd19680fb764cdbea0cefa528ccb5589901fa6cb4d69ea7cd1225559

# 4) 回 Android
adb -s <DEVICE_SERIAL> reboot
# 回来后确认：adb -s <DEVICE_SERIAL> shell getprop sys.boot_completed  → 1
```

> 该恢复流程在 f1 中已实际跑通一次（写入/读回 sha256 双向一致），可直接复用。

---

## 7. 关键结论摘要

1. 镜像本体自证：append-DTB = equuleus（`model="Xiaomi Technologies, Inc. Equuleus MP v2.1"`，`board-id=<0x4f 0x0>`，480,677 B，sha `51f75a86…`），无 dipper 残留。
2. fastbootd 路径确认无误（`18d1:4ee0`），`flash boot` 双向 OKAY，`partition-size:boot=0x4000000`。
3. 引导结果与 f1（dipper DTB 版）**完全一致**：USB 零枚举（10 点 × 8 分钟）、无 adb 回落、无 xnuloader。
4. ⇒ **DTB 的 model/board-id 不是本故障的根因**；断裂点在 BootShim→UEFI 更早段，或 DTB 内容层面的其它差异（下一步值得做：DTB 内容级 diff、UEFI 对 DTB 的期望节点、镜像 header/page size/AVB 策略）。
5. `boot` 分区需要通过用户物理按键 + recovery `dd` 写回备份；恢复命令已在上节给出。