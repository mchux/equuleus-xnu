# G5 payload 打包报告（接管自被超时中断的 50fa3418）

生成时间：2026-12-01 16:45 CST

## 1. 盘点结果

| 项 | 结果 |
|---|---|
| 编译进程 | **无**。`ps aux \| grep -E 'meson\|ninja\|cc1\|clang\|ld64'` 空输出 |
| 最新日志 | `work/hackios/logs/g5-userland-20261201-163852.log`（3222 B，16:39 收尾） |
| 日志尾部 | `Host compilation completed. Device layout, Wi-Fi inputs and boot arguments still need review.` — **正常收尾，无 error/FAILED** |
| userland 产物 | `work/hackios/userland/root.apfs`（10,702,848 B，dbd85334…）、`flashboot.apfs`（4,194,304 B，13fb98d6…）均已生成；`logs/g5-userland-current.txt` = 20261201-163852 |
| loader 镜像 | `work/edk2/boot-equuleus.img` 6,567,936 B，8f34e2f7…（16:39 前的 15:38 版） |
| build-payload.py 参数化 | **已完成**（`<WORKSPACE>/tools/build/build-payload.py:50-52,71-81` 有 `--boot-img` / `$BOOT_IMG` / `boot_img.name`；`work/hackios/build-payload-equuleus.diff` 已落地到工作副本）。`work/hackios/tools/build/` 目录不存在，真实副本在仓库根 `tools/build/` |
| 目录状态 | `work/runs/` 之前不存在；`work/hackios/*.apfs` 无 → **上一轮从未产出 payload/candidate**（确认"改造前无 payload"） |

内核：`work/hackios/xnu-src/xnu-8796.121.2/BUILD/obj/DEVELOPMENT_ARM64_BCM2837/mach.development.bcm2837`（15,713,184 B，16:03）

## 2. 走的分支：C（userland 已完成 → 继续打包）

userland 在接管前 1 分钟已正常完成，Mesa 超时的编译不是本链路的阻塞点。直接打包，未重启任何编译。

启动命令（后台 + 立即返回）：

```
cd <WORKSPACE> && setsid nohup python3 tools/build/build-payload.py \
  --output work/runs/g5-equuleus-payload --boot-img work/edk2/boot-equuleus.img --seconds 300 \
  > work/hackios/logs/g5-payload-20261201-164128.log 2>&1 &
```

退出：正常（日志尾部为标准完成两行，`payload.bin: 26416264 bytes`）。打包器自动构建了缺失的 `apfs-work/apfs-tool` 并完成 GPU/Wi-Fi 固件入包校验。

## 3. 产物 `work/runs/g5-equuleus-payload/`

| 文件 | 大小(B) | sha256 |
|---|---|---|
| boot-equuleus.img | 6,567,936 | 8f34e2f7dcc99dd8bb9d4999edf7b4a301d9a1a5f86e7d7892de82b6702b18aa |
| kernel.macho | 15,713,184 | cbef0d080de692c81c4f6b98c15d9998edbf1ccdeb70988ffb4741350fbfb60e |
| root.apfs | 10,702,848 | dbd85334b495581f8123b8e22463fd3f525ce0fef543a0dc2d4f66bfcb48c4d3 |
| flashboot.apfs | 4,194,304 | 13fb98d6204744c1605900165b8a968857b41537e29164e270e373c36c62c486 |
| loader.efi | 72,704 | cc4e117c07def788d9de97a5214e0fbbc02a4a7461d5fbb7d272fd0d9debe362 |
| **payload.bin** | **26,416,264** | 4f6878bb35bf41fe836e4255e784981be2e2b4df0c97a643675cd82f720b0717 |
| cmdline.txt | 127 | 81552e568fa2436a96f63bc23a1eebd57d512eb8173aee1544ddc3cacd2bc01e |
| manifest.json / SHA256SUMS | 1435 / 475 | — |

## 4. 验证

1. **XNUP payload 非空**：`xxd -l 32 payload.bin` → `XNUP` magic(0x50554E58) + size 字段 0x01931480(26,416,256) = len-8；条目解析 `kernel 15713184 / ramdisk 10702848 / cmdline 127`。较改造前的"无 payload"（`work/runs/` 不存在）→ **首次真正产出 payload**。
2. **镜像层链路自洽**：img[2048:] → zlib gzip → 7,340,296 B，内含 `FVMAIN_COMPACT.Fv` 字节完全一致（True），尾部 `XNUP` 头 @7,340,224。
3. **身份 = equuleus**：三层压缩（raw img 直搜命中 0，符合 g4b 结论），在解压层 `Build/equuleus/RELEASE_CLANG38/FV/FVMAIN.Fv` 中 `grep -a -o -i equuleus` = **52 次**。
4. **dipper 计数 = 2**：同一 FVMAIN.Fv 中 `grep -a -o -i dipper` = **2**（未增加）；打包目录文本内 `dipper` 计数 = 0（文件名/清单/cmdline 均无 dipper）。
5. 打包器自身校验通过：GPU 固件 a630_* 4 件、APFS 容器 NXSB、launchd 权限、输入 sha256 复制前后一致。

## 5. 恢复/复现命令

重跑（同一目录需先删除，脚本要求 output 不存在）：

```
rm -rf work/runs/g5-equuleus-payload && cd <WORKSPACE> && setsid nohup \
  python3 tools/build/build-payload.py --output work/runs/g5-equuleus-payload \
  --boot-img work/edk2/boot-equuleus.img --seconds 300 \
  > work/hackios/logs/g5-payload-$(date +%Y%m%d-%H%M%S).log 2>&1 &
```

只观察日志：`tail -f work/hackios/logs/g5-payload-<ts>.log`

userland 若需重建：`bash work/hackios/logs/run-g5-userland.sh`（上次 16:39 正常完成）。

## 6. 残留风险

- payload **未上机验证**（本轮禁 adb/fastboot），主机包仅证明打包链路与身份字符串，设备 GPT/RAM boot 未测。
- cmdline 仍带 `mi8rp_mss=0 wifi_lx=0 wifi_station=0 bt=0`（打包器 Mi8 无线电默认档）；本轮未启用 `--wifi`，对桌面启动无影响，但语义上仍是 dipper 命名，后续如需 equuleus 专用参数档需另开任务。
- `boot-equuleus.img` 的 DTB 追加段（gzip 流后 496,944 B）未在本轮重新校验内容，仅确认 magic/位置。