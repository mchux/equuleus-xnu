# `a630_zap.mdt` 版本差异是否会导致 A630 ZAP 认证失败

- 任务：原待办第 6 项（`pending-report.md:384` T6）；纯主机只读，**未执行任何 adb/fastboot**，未改动任何既有文件。
- 日期：2026-12-01；只使用主机已有副本（`work/ios-download/firmware/`、`rom/evolution-17/`、`work/hackios/`）。
- 结论一句话：**XNU 自己只查「文件存在 + 精确大小（6684 / 0x7b0）」，不做任何 SHA/签名校验；真正的认证由 TrustZone PAS 用 mdt 内自带的、与本机 b02 摘要一致的签名哈希表完成。本机 mdt+b02 是自洽的一对（mdt[148:6684] 与松散 `a630_zap.b01` 逐字节相同），故「mdt 差异」本身不构成 G5 阻塞。**

---

## Q1. XNU 侧「authenticate A630 ZAP」到底校验什么

**校验的是「存在 + 精确大小」；hash/签名由 TrustZone（PAS id 13）做，XNU 代码里没有任何摘要运算。**

`work/hackios/xnu-src/xnu-8796.121.2/bsd/dev/mi8_adreno.c:4959-5032`（`zap_load()`，前后文完整）：

```c
4959  zap_load(bool keep)
4960  {
4961  	const uint64_t how = MI8_SCM_64 | MI8_SCM_SIP;
4962  	uint64_t mdt_size = 0, seg_size = 0, res[3], metadata_phys = 0;
4963  	const uint8_t *mdt = redwood_wifi_file("a630_zap.mdt", &mdt_size);
4964  	const uint8_t *seg = redwood_wifi_file("a630_zap.b02", &seg_size);
...
4971  	printf("mi8gpu: zap probe: this talks to TrustZone with memory (PAS id %u)\n", ZAP_PAS_ID);
4972  	if (mdt == NULL || seg == NULL || mdt_size != 6684 || seg_size != 0x7b0) {
4973  		printf("mi8gpu: zap files missing or not the expected size (mdt %llu, b02 %llu)\n", mdt_size, seg_size);
4974  		return false;
4975  	}
4976  	rc = mi8_scm_call(how | MI8_SCM_SUPPORTED, 1, ZAP_PAS_ID, 0, 0, res);
...
4990  	memcpy((void *)meta, mdt, mdt_size);          /* 整个 6684 B 原样作为 metadata */
4991  	to_memory(meta, round_page(mdt_size));
4996  	rc = mi8_scm_call(how | 0x201, 0x82, ZAP_PAS_ID, metadata_phys, 0, res);   /* PAS_INIT_IMAGE */
4998  	if (rc != 0 || res[0] != 0) {
4999  		return false;
5000  	}
5003  	rc = mi8_scm_call(how | 0x202, 3, ZAP_PAS_ID, ZAP_REGION_PHYS, 0x1000, res);   /* PAS_MEM_SETUP */
5008  	for (uint32_t i = 0; i < 0x7b0 / 4; i++) {
5009  		wr(region + 4 * i, ((const uint32_t *)seg)[i]);     /* 只写 b02 */
5010  	}
5017  	if (wrong) {
5018  		goto out;
5019  	}
5021  	rc = mi8_scm_call(how | 0x205, 1, ZAP_PAS_ID, 0, 0, res);   /* PAS_AUTH_AND_RESET */
5022  	printf("mi8gpu: PAS_AUTH_AND_RESET: rc %lld result %#llx %#llx %#llx -- %s\n", rc, res[0], res[1], res[2],
5023  	    (rc == 0 && res[0] == 0) ? "ZAP AUTHENTICATED" : "authentication refused");
5024  	zap_authenticated = rc == 0 && res[0] == 0;
```

- **文件存在**：`:4963-4964` 用 `redwood_wifi_file()` 从 `fw/`（boot 卷内小镜像）取文件；取不到即 `NULL` → `:4972-4975` 返回 false。取文件的实现 `bsd/dev/redwood_wifi.c:1274-1284` 只返回指针+大小，无摘要。
- **大小**：`mdt_size != 6684 || seg_size != 0x7b0`（`:4972`）。**这是 XNU 唯一的「内容闸」，硬编码两个确切字节数。**
- **hash / 签名 / magic / 头部结构**：XNU 一概不查。`grep -n -i "sha\|hash\|digest" mi8_adreno.c` 无任何密码学命中（仅有 `PTE_SHARED`、注释里的 "share" 等无关词）。整个 6684 B 只被 `memcpy` 成物理连续页（`:4980-4991`）后交给 TZ。
- **XNU 是否解析 ELF/mdt 头**：不解析。mdt 头是被 TZ（PAS）解析的；kernel 只信任大小。
- **对照证据（同一棵树自己的 mdt 约定）**：`bsd/dev/redwood_wifi.c:1287-1292` 注释「a 32-bit ELF whose header, table of segments and block of hashes and certificates are the file wpss.mdt」，`:1292` `#define MDT_HASH(flags) (((flags) >> 24 & 7) == 2)`；该 wifi/modem 路径的完整性判断也只有**尺寸恒等式**（`:1372`，见 Q2）。`grep -rln "sha256\|SHA256" bsd/dev/*.c bsd/dev/*.h` → 0 命中，即**没有任何驱动路径对固件做摘要校验**。
- **「认证」发生在哪**：`REPRODUCTION.md:68`「Round 1 entered XNU, mounted rootfs, and authenticated A630 ZAP」对应上面的 `PAS_AUTH_AND_RESET` 返回 rc=0/result=0；`mi8_adreno.c:1590` 也明确写着「zap authentication remains unverified (PAS_SUPPORTED=%llu)」——即第 13 步 SCM 探测不认证，认证只在 `zap_load()` 里发生。

**失败行为：不 panic、不降级、只打日志并放弃该步（GPU 保持 secure mode，系统继续跑）。**

```c
2505  		if (!zap_load(true)) {
2506  			printf("mi8gpu: zap not authenticated; the secure mode is left as it is\n");
2507  			return;                        /* gpu_zap_and_command() 直接返回，不发 CP_SET_SECURE_MODE */
2508  		}
```
（`mi8_adreno.c:2488-2518`，`gpu_zap_and_command()`；`grep -n "panic(" mi8_adreno.c` → 0 命中。旁路 `mi8gpu_zap=1` 独立探测在 `:5075-5080`，失败同样只是 `(void)zap_load(false)`。）后续 `gpu_nonsecure` 为 false → `:4603` 不再把 GPU 交给用户态绘制，GPU 不可用但系统不崩。

---

## Q2. 两份 mdt 的实际差异

### 2.1 本机 `work/ios-download/firmware/a630_zap.mdt`（6,684 B）的实际结构

`file`：`ELF 32-bit LSB executable, QUALCOMM DSP6, version 1 (SYSV), statically linked, no section header`

前 64 字节：

```
00000000: 7f45 4c46 0101 0100 0000 0000 0000 0000  .ELF............
00000010: 0200 a400 0100 0000 0050 0000 3400 0000  .........P..4...
00000020: 0000 0000 0300 0000 3400 2000 0300 0000  ........4. .....
00000030: 0000 0000 0000 0000 0000 0000 0000 0000  ................
```

ELF 头：`e_type=2(EXEC)`、`e_machine=0xa4(EM_QDSP6)`、`e_entry=0x5000`、`e_phoff=52`、`e_phnum=3`、`e_phentsize=32`、无 section header。

3 个 program header（`<8I` 解析）：

| # | p_type | offset | vaddr | filesz | memsz | p_flags | 角色 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 0 | 0 | 0x0 | 0 | 0x94 (148) | 0 | `0x07000000` | 头段 = 松散 `a630_zap.b00` |
| 1 | 0 | 0x1000 | 0x6000 | 0x1988 (6536) | 0x2000 | `0x02200000` | **哈希段**（`(flags>>24)&7 == 2`，见 `redwood_wifi.c:1292`） |
| 2 | 1 (PT_LOAD) | 0x3000 | 0x5000 | 0x7b0 (1968) | 0x7b0 | `0x08000007` | 可加载段 = 松散 `a630_zap.b02` |

逐字节实测（本报告新结论，**修正** `work/ios-download/firmware/README.md` 与 `pending-report.md:384` 里「段1 ≠ 松散 b01」的说法）：

- `mdt[0:148]` == `a630_zap.b00`（`b2975f6a…4282`，148 B）✅
- **`mdt[148:6684]` == `a630_zap.b01` 逐字节相同**（`a6d10b93…8aacb`，6536 B，`diff count = 0`）✅ → `148 + 6536 = 6684` 恰好等于文件长度。
- 旧 README 用「phdr1 的 p_offset=0x1000 去切 mdt」得到 `147c104a…` 的结论是**切错位置**：在 split（.mdt 头文件）形态里哈希段被紧凑放在 phdrs 之后（0x94），p_offset=0x1000 是**合并 `.elf` 布局**里的位置（`a630_zap.elf[0x1000:0x2988]` == `b01`）。
- 同一条尺寸恒等式也是本树自己的判据：`redwood_wifi.c:1372`
  `52 + 32 * count + (uint64_t)hashes != size` → 对本机 mdt：`52 + 32*3 + 6536 = 6684` = 文件长度 ✅（即「布局合法、无截断」）。
- 顺带：`rom/.../a630_zap.elf`（14256 B）= `hdr/phdrs(148) + 0 + b01(6536) + pad + b02(1968)`，`elf[0x1000:0x2988]==b01`、`elf[0x3000:0x37b0]==b02`、`elf[0:148]==b00` —— 四件是同一份镜像的不同打包形态，**互相自洽**。

`mdt[0x94:0xbc]` 处的 40 B MBN 头（little-endian，与 `image_size` 完全对齐）：

| 字段 | 值 |
| --- | --- |
| image_id | 0 |
| header_vsn | 5 |
| image_src / image_dest_ptr | 0 / 0 |
| image_size | 0x1960 (6496) — `0xbc + 0x1960 = 0x1a1c = 6684` = EOF ✅ |
| code_size | 0x60 (96) = 3 × 32 B 摘要 |
| signature_ptr / size | 0xffffffff / 0x100 (256 B @ 0x11c) |
| cert_chain_ptr / size | 0xffffffff / 0x1800 (6144 B @ 0x21c) |
| 校验 | `96 + 256 + 6144 = 6496 = image_size` ✅ |

哈希表 3 项（`mdt[0xbc+i*32]`）：

| # | 值 | 含义 |
| --- | --- | --- |
| 0 | `b2975f6a4c28a98197c1d694f6e275e71b23ec7e31e32ff5d1f83fdb80a94282` | = `sha256(mdt[0:148])` = `sha256(b00)` |
| 1 | 全 0 | 哈希段自身（不校验） |
| 2 | `519b5538809f54ee566246b0520746a8ea82ca9384ea6bddb0b0e0d3c2de520c` | = **`sha256(本机 a630_zap.b02)`**，且与 dipper 文档声明值相同 |

`0x21c` 起为 DER 证书链（`30 82 04 f3 30 82 03 ab …`，X.509），`0x1000` 以后到 EOF 为 `0xFF` 填充（始终在 `image_size` 之内）。

### 2.2 与 dipper 那份的对比

**dipper 实体不可得，只能凭文档 SHA 与结构推断。** 已搜索但**没有**任何 dipper mdt 的字节/大小记录：

- `tmp/pi-github-repos/runtime-tUh3Gc/a1a619b3…` 全仓 `grep -i zap` → 只有 `DEVICE_PREPARATION.md:119,120`（纯 SHA256，**无大小**）、`:158-159`、`USERLAND.md:55`、`STARTUP.md:63`、`REPRODUCTION.md:68`；`grep "6684"` 无命中。
- `work/images`、`work/runs`、`work/8ud-baseline/*.md` 中均无 dipper mdt 副本或大小；`work/hackios/fw-gpu/{a630_zap.mdt,a630_zap.b02}` 与我方副本**同 sha**（`e1e11d7f…` / `519b5538…`），即构建树里也**没有** dipper 版本。

可比与不可比：

| 项 | 两机 | 证据 |
| --- | --- | --- |
| `a630_zap.b02`（1968 B） | **逐字节相同** | 本机 `519b5538…` == 文档 `:120` |
| `a630_zap.mdt`（大小） | UNKNOWN（文档未给大小；本机 6684 是 XNU 硬编码值，dipper 版在真机上能过同一段 `:4972` 判断 → 其大小**必为 6684**，属推断但很强） | `REPRODUCTION.md:68` 的「authenticated A630 ZAP」来自同一 kernel |
| mdt 内哈希段签名/证书链 | UNKNOWN | 无实体 |
| mdt 结构（ELF32/QDSP6/3 phdr/MBN 哈希段） | **推断相同**：`mdt = 头段 + 哈希段` 且大小同为 6684，且 XNU 硬编码 6684 对 dipper 生效 | 同上 |

推断：两机 mdt 的差异**只可能落在哈希段内部**（第 0 项摘要、签名、证书链），因为 `b02` 摘要两机相同、`mdt = 148 B 头 + 6536 B 哈希段`，而头段 148 B == 设备 `b00`（`b00` 无 dipper 声明值可比）。即：**「同一结构、不同打包（版本）」，不是残片或错配**。

---

## Q3. `a630_zap.b02` 的角色（与 mdt、b01 的关系）

- **XNU 读两个：`.mdt` + `.b02`，不读 `.b00`/`.b01`。** `mi8_adreno.c:4963-4964` 只有这两次 `redwood_wifi_file()`；全文件 `grep -n "a630_zap"` 仅命中这两行（另有 `a630_gmu.bin:619`、`a630_sqe.fw:1227`）。
- 分工（`mi8_adreno.c:4917-4925` 注释 + `:4990-5021` 代码）：
  - `.mdt` = **metadata**：整份 6684 B 物理连续页 → `PAS_INIT_IMAGE(13)`。它承载 ELF 头/phdrs + MBN 哈希段（3 个 SHA-256 + 256 B 签名 + 6144 B 证书链）。
  - `.b02` = **内容**：1968 B 直接写进预留区 `0x8c415000`（`ZAP_REGION_PHYS`）→ `PAS_MEM_SETUP` → `PAS_AUTH_AND_RESET`，由 TZ 用 metadata 里的哈希表比对这段内存。
  - `.b00`（148 B）只是 mdt 头段的松散副本；`.b01`（6536 B）只是哈希段的松散副本（`mdt[148:] == b01`）。二者在 ZAP 路径里**完全不被读**（`.b01` 只被本树 `wpss` 那条 mdt 路径按 `wpss.bNN` 命名习惯涉及，与本 ZAP 无关）。
- 因此：**mdt 不是「只作元数据」，而是认证的一半**——哈希表/证书/签名都在里面；但它与 `b02` 是同一批产物，只要哈希表第 2 项等于实际 `b02` 摘要，TZ 侧的一致性就成立（本机成立，见 Q2.1）。反过来说，**`.b01` 的差异对 ZAP 认证毫无影响**。

---

## Q4. 可执行结论

**判定：`mdt 差异无害`（用一个补充条件表述：只要不在本机同一 ROM 内混搭文件）。依据如下，按证据强度排序：**

1. **XNU 侧无摘要闸**：`mi8_adreno.c:4972` 只比 `6684`/`0x7b0`；本机 mdt 大小 == 6684 ✅、b02 == 0x7b0 ✅ → 不会被 XNU 拒绝。（hash/signature 在 TZ，XNU 无从校验。）
2. **本机 mdt 与 b02 自洽**：mdt 哈希表第 2 项 == `sha256(b02)`（`519b5538…`），且该项**与 dipper 声明值相同** → 即使换成 dipper 的 mdt，能提供的也正是同一个 b02 摘要；**差异不落在被校验的那一项上**。
3. **本机 mdt 结构合法完整**：`52 + 32*3 + 6536 == 6684 == 文件长度`（`redwood_wifi.c:1372` 同一判据），`0xbc + image_size == EOF`，`code+sig+cert == image_size`；不是残片，也不是缺段。
4. **同一对文件就是本设备 Android 侧在用的那一对**（`/vendor/firmware/a630_zap.mdt` + `.b02`，本任务前已实测设备侧与主机侧 sha 逐项相同，`work/ios-download/firmware/README.md`；设备运行 MIUI 且 GPU 正常）→ 强烈指向本机 TZ 接受该 mdt。**此为推断，未在本次（禁 adb）验证。**
5. **构建/打包侧也无摘要闸**：`tools/build/build-userland.sh:34-39` 只查存在；`tools/build/build-payload.py:104-109` 比对的是「`root.apfs:/fw/<name>` vs `fw-gpu/<name>` 的一致性」，不是文档钉死值（唯一硬钉死的是 `firmware-5.bin`，`:116`）。→ 差异不会让 G5 构建失败。
6. **反证「必须 dipper 那份」不成立**：`b02` 已逐字节相同；若本机 mdt 的证书/签名被 TZ 拒绝，换 dipper mdt（同一厂商证书体系、另一 ROM 打包）**同样不是本机原配**，几乎不会更好；且 dipper 那份**只能从 dipper 真机 dump**，本机拿不到 → 把它当硬阻塞没有可执行路径。

**残余风险（不改变判定，但需在首次引导时确认）**：
- 无法离线验证 6144 B 证书链/256 B 签名在**本机 fuse 策略**下是否被接受（缺 TZ 公钥与 fusion 状态）。
- 无法确认 dipper mdt 与 b00/b02 之外是否还有别的差异（实体不可得）。

**最快的实机验证方式（一次引导即可判定，无需额外准备）**：

1. 用本机四件（当前 `work/hackios/fw-gpu/` 已是本机版，sha `e1e11d7f…`）出 payload；引导 bootargs 加 `mi8gpu_zap=1`（`mi8_adreno.c:5075-5080` 的独立探测，与 GMU 无关，最先跑）。
2. 在 XNU 串口日志里盯这两行（`mi8_adreno.c:4996-4997`、`:5021-5023`）：
   - 通过：`mi8gpu: PAS_INIT_IMAGE: rc 0 result 0x0 …` → `mi8gpu: PAS_AUTH_AND_RESET: rc 0 result 0x0 … -- ZAP AUTHENTICATED`
   - 失败：`mi8gpu: zap files missing or not the expected size (mdt 6684, b02 1968)`（文件级，**本机不会**）或 `PAS_INIT_IMAGE: rc <非0>` / `… authentication refused`（TZ 拒绝 → 才需要再讨论 mdt 证书，而它也无解，只能退到 `gpu=0` 或换 ROM 基线）。
3. 若要顺便验证「mdt 差异与 b02 无关」，可在同一引导里确认 `mi8gpu_zap_keep=1`（`pexpert/arm/pe_bootargs.c:21` 默认就是 `1`）下 step 22 是否仍出现 `mi8gpu: CP_SET_SECURE_MODE(0) submitted`（`mi8_adreno.c:2511`）与 `SECVID_TRUST_CNTL after: 0x0 (NON-SECURE MODE)`（`:2514-2515`）。

---

## 复现本报告用的只读命令

```bash
cd <WORKSPACE>
sha256sum work/ios-download/firmware/a630_zap.* rom/evolution-17/vendor/xiaomi/sdm845-common/proprietary/vendor/firmware/a630_zap.* \
          work/hackios/fw-gpu/a630_zap.* work/hackios/userland/root/fw/a630_zap.*
readelf -h -l work/ios-download/firmware/a630_zap.mdt
xxd -l 128 work/ios-download/firmware/a630_zap.mdt
python3 -   # 解析 phdrs/MBN 头/哈希表，比对 mdt[148:] == b01（见 Q2 表）
awk 'NR>=4959 && NR<=5034 {printf "%d\t%s\n",NR,$0}' work/hackios/xnu-src/xnu-8796.121.2/bsd/dev/mi8_adreno.c
sed -n '1300,1380p' work/hackios/xnu-src/xnu-8796.121.2/bsd/dev/redwood_wifi.c
```

未发现/未使用的项（UNKNOWN）：dipper `a630_zap.mdt` 的实体字节与大小；本机 TZ 的证书信任策略；dipper mdt 哈希表是否同样只含 3 项。