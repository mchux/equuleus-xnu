# CC-1 修正代理配置 / 重建 Docker 镜像 — 结果

日期：2026-12-01 21:0x
镜像：`edk2-sdm845-build:local`

## 1. 代理方案诊断（已放弃）

宿主代理 Clash Verge（verge-mihomo，PID 2165）监听 `127.0.0.1:7897`。

| 检查点 | 结果 |
|---|---|
| 宿主 `curl -x http://127.0.0.1:7897 http://archive.ubuntu.com/ubuntu/dists/focal/Release` | **HTTP 200**（宿主端代理可用） |
| 容器内 `echo > /dev/tcp/127.0.0.1/7897`（`--network=host`） | **PROXY_PORT_OK**（TCP 可达） |
| 容器内 `apt-get -o Acquire::http::Proxy=... -o Acquire::ForceIPv4=true update` | 部分成功 + 3 条 `Connection failed [IP: 127.0.0.1 7897]`（focal-updates / focal-backports / focal-security） |
| 容器内 `getent hosts archive.ubuntu.com` | 仅返回 **IPv6 AAAA**（`2a06:bc80:0:1000::18` 等），**无 IPv4 A 记录** |

结论：容器内 DNS 只拿到 IPv6 记录，apt 即使走代理也会先本地解析再连接，IPv6 不可达 + 解析结果异常导致稳定失败。修代理链路性价比低，改为**国内镜像源直连**。

## 2. 最终 Dockerfile（`work/8ud-baseline/docker/Dockerfile.edk2`）

```dockerfile
FROM ubuntu:20.04
ENV DEBIAN_FRONTEND=noninteractive
RUN rm -f /etc/apt/apt.conf.d/99proxy \
 && sed -i 's|http://archive.ubuntu.com/ubuntu|http://mirrors.tuna.tsinghua.edu.cn/ubuntu|g; s|http://security.ubuntu.com/ubuntu|http://mirrors.tuna.tsinghua.edu.cn/ubuntu|g' /etc/apt/sources.list \
 && apt-get update \
 && apt-get install -y --no-install-recommends \
      build-essential uuid-dev iasl git nasm \
      gcc-aarch64-linux-gnu binutils-aarch64-linux-gnu \
      python3 python3-distutils python3-pil python3-git \
      gettext ca-certificates file xxd cpio \
 && rm -rf /var/lib/apt/lists/*
RUN ln -sf /usr/bin/python3 /usr/bin/python
WORKDIR /workspace
```

- 代理相关的 `ARG/ENV http_proxy` 与 `/etc/apt/apt.conf.d/99proxy` 已全部移除（`rm -f` 双保险）。
- 用 `http://`（非 https）镜像源，避免基础镜像 ca-certificates 时序问题。
- 源实测：`mirrors.tuna.tsinghua.edu.cn`，18/18 索引全部 `Get:`，速率 **15.4 MB/s**。

## 3. 预检（CC-2'，直连镜像源）

```
apt-get update  →  Fetched 35.3 MB in 2s (15.4 MB/s)
Get:1..Get:18  全部成功，无 Err:
```

## 4. 构建结果（CC-3'，后台 setsid，日志 `/tmp/build3.log`）

```
Step 1/5 FROM ubuntu:20.04            → 8feb4d8ca535
Step 2/5 ENV DEBIAN_FRONTEND          → Using cache
Step 3/5 RUN 换源 + apt update/install → 完成，无 Err
Step 4/5 RUN ln -sf python3 python
Step 5/5 WORKDIR /workspace
Successfully built ad323b4b47ad
Successfully tagged edk2-sdm845-build:local
```

- Image ID：`ad323b4b47ad`（`sha256:ad323b4b47ad50a61d235f63cb17a4690884db964aae98b40528fd566dac30ad`）
- 大小：**812 MB**（811,975,902 bytes）
- 构建耗时：约 60 秒（此前代理方案 16 分钟失败）

## 5. 容器内工具链全表（CC-4'）

| 组件 | 版本 |
|---|---|
| OS | Ubuntu 20.04.6 LTS |
| gcc（本机） | gcc (Ubuntu 9.4.0-1ubuntu1~20.04.2) 9.4.0 |
| **cross_gcc** | **aarch64-linux-gnu-gcc (Ubuntu 9.4.0-1ubuntu1~20.04.2) 9.4.0** |
| **cross_ld** | **GNU ld (GNU Binutils for Ubuntu) 2.34 — GNU_LD ✅** |
| objcopy | GNU objcopy (GNU Binutils for Ubuntu) 2.34 |
| iasl | 20190509（ASL+ Optimizing Compiler/Disassembler） |
| nasm | NASM version 2.14.02 |
| python | Python 3.8.10（`/usr/bin/python` 已指向 python3） |
| apt 源（镜像内） | `deb http://mirrors.tuna.tsinghua.edu.cn/ubuntu/ focal main restricted` |

**硬指标确认：`aarch64-linux-gnu-ld` 是 GNU ld 2.34，不是 lld。** EDK2 AArch64 链接方案前提成立。

## 6. 未做 / 禁止项遵守

- 未编译 UEFI（本轮只建镜像）
- 未改 `work/edk2`、`work/hackios`
- 未操作设备（adb/fastboot）
- 全程 `newgrp docker`，无提权、无密码输入
- 单次工具调用均 < 2 分钟