# AA-1 Docker 安装与 Ubuntu 20.04 构建环境就绪报告

- 日期：2026-12-01
- 主机：Manjaro Linux（Arch 系），kernel `7.3.4-3-MANJARO`，`x86_64`
- 会话：KDE Plasma / Wayland，polkit 认证代理 `polkit-kde-authentication-agent-1` 在跑
- 结论：**环境就绪**。docker 已装、服务已启用开机自启、当前用户已免 sudo、`ubuntu:20.04` 已拉取、容器内冒烟测试通过。
- 本轮**未**构建 UEFI。

---

## AA-1 现状检查（安装前）

```
$ command -v docker docker-compose podman   → 无输出，exit=1（三者都不存在）
$ systemctl is-active docker                → inactive
$ groups | grep -x docker                   → not in docker group
$ pacman -Q docker                          → 错误：软件包 'docker' 未找到
$ pacman -Ss '^docker$'                     → extra/docker 1:29.9.3-1（另有 extra/podman-docker 6.2.0-1，未选）
```
与预期一致。免费空间：`/` 513G 可用。

---

## AA-2 安装（提权方式：pkexec，两次 Polkit 弹窗，均由用户在弹窗输入密码）

提权策略：`pkexec`（`DISPLAY=:1` + `WAYLAND_DISPLAY=wayland-1`，GUI 会话可用）。
**未**要求用户在对话中提供密码，**未**使用裸 `sudo`。

安装命令（把安装/启服务/加组合成一次弹窗，减少输密码次数）：

```
$ timeout 600 pkexec /bin/sh -c '
    pacman -S --needed --noconfirm docker
    systemctl enable --now docker
    usermod -aG docker <USER>'
→ exit 0
```

输出要点：
```
全部安装大小：221.67 MiB
正在安装 libpathrs / runc / containerd / docker …
(1/3) Creating system user accounts...
Creating group 'docker' with GID 952.
PACMAN_EXIT=0 / ENABLE_EXIT=0 / USERMOD_EXIT=0
```

已安装版本：
```
$ docker --version
Docker version 29.9.3, build 5457199aa5
$ pacman -Q docker containerd runc
docker 1:29.9.3-1
containerd 2.4.2-1
runc 1.5.3-1
（依赖 libpathrs 0.2.6-1 随之装入）
```

---

## AA-3 服务状态

```
$ systemctl is-active docker    → active
$ systemctl is-enabled docker   → enabled
Created symlink '/etc/systemd/system/multi-user.target.wants/docker.service' → '/usr/lib/systemd/system/docker.service'
```
守护进程信息：`ServerVersion=29.9.3  Driver=overlayfs  Root=/var/lib/docker  Cgroup=2`

---

## AA-4 免 sudo 使用 docker

```
$ pkexec usermod -aG docker <USER>     → exit 0
$ getent group docker
docker:x:952:<USER>
```

**`sg` 在本机不存在**（Arch 侧 `sg` 属 shadow，本系统 util-linux 只提供 `newgrp`）：

```
$ sg docker -c 'docker version'  → timeout: 无法运行命令 "sg": 没有那个文件或目录 (127)
```

改用 `newgrp`，实测可用：

```
$ echo 'docker version --format "{{.Server.Version}}"' | newgrp docker
29.9.3                                      → exit 0
$ echo 'id -G' | newgrp docker
952 3 90 98 989 998 1000                    → 首组 952 = docker，确认拿到新组
```

### ★ 后续所有 docker 命令统一用此前缀

```
printf '%s\n' '<DOCKER 命令>' | newgrp docker
```
或包成函数：`dockng() { printf '%s\n' "$*" | newgrp docker; }`

说明：当前 shell（pi 的会话）组列表是 `<USER> sys network power lp wheel`，**没有** docker，
故裸 `docker ps` 会 `permission denied … /var/run/docker.sock`。
重新登录一次后裸 `docker` 即可直接用，届时可去掉 `newgrp` 前缀。

---

## AA-5 拉取 ubuntu:20.04

### 首次拉取失败与根因（重要）

```
$ … | newgrp docker   # docker pull ubuntu:20.04
Error response from daemon: failed to resolve reference "docker.io/library/ubuntu:20.04":
  Head "https://registry-1.docker.io/v2/library/ubuntu/manifests/20.04":
  dial tcp 199.59.149.205:443: i/o timeout
```

根因：宿主机走 HTTP 代理 `127.0.0.1:7897`（`HTTP_PROXY`/`HTTPS_PROXY` 在 shell 环境里），
`curl https://registry-1.docker.io/v2/` → `http=401 ip=127.0.0.1`（经代理，正常）；
但 **dockerd 以 root 运行，环境里没有代理变量**，直连外网；
而 `/etc/resolv.conf` 由 tailscale 生成（`nameserver 100.100.100.100`），
对 `registry-1.docker.io` 返回了伪 A 记录 `199.59.149.205` → 直连超时。

修复（第 2 次 pkexec 弹窗，write drop-in + 重启）：

```
/etc/systemd/system/docker.service.d/http-proxy.conf
[Service]
Environment="HTTP_PROXY=http://127.0.0.1:7897" "HTTPS_PROXY=http://127.0.0.1:7897" \
            "NO_PROXY=localhost,127.0.0.1,::1,100.100.100.100"
```
```
systemctl daemon-reload && systemctl restart docker
→ is-active = active；Environment 已生效（systemctl show 校验通过）
```

修复后重拉一次即成功（拉取总共尝试 2 次，未超限）：

```
20.04: Pulling from library/ubuntu
13b7e930469f: Pull complete
Digest: sha256:8feb4d8ca5354def3d8fce243717141ce31e2c428701f6682bd2fafe15388214
Status: Downloaded newer image for ubuntu:20.04
```

镜像信息：

| 项 | 值 |
|---|---|
| 镜像 | `ubuntu:20.04`（`docker.io/library/ubuntu:20.04`） |
| 镜像 ID | `sha256:8feb4d8ca5354def3d8fce243717141ce31e2c428701f6682bd2fafe15388214` |
| Digest | `sha256:8feb4d8ca5354def3d8fce243717141ce31e2c428701f6682bd2fafe15388214` |
| 磁盘占用 | 109 MB（`SIZE=107520283` 字节） |
| 内容大小 | 29.3 MB |
| 构建时间 | 2025-04-08T10:42:48Z（20.04.6 LTS 刷新版） |

---

## AA-6 冒烟测试

```
$ printf '%s\n' 'docker run --rm ubuntu:20.04 bash -c "head -3 /etc/os-release; uname -m; ldd --version | head -1"' | newgrp docker
NAME="Ubuntu"
VERSION="20.04.6 LTS (Focal Fossa)"
ID=ubuntu
x86_64
ldd (Ubuntu GLIBC 2.31-0ubuntu9.17) 2.31
→ exit 0
```

符合期望：Ubuntu 20.04 + x86_64；另确认 glibc 2.31（EDK2 / 交叉工具链构建够用）。

### 构建器可用性预检（供下一步参考）

```
docker buildx version   → docker: unknown command: docker buildx   (buildx 插件未装)
docker compose version  → docker: unknown command: docker compose  (compose 插件未装)
```
但 **`docker build` 本身可用**（走 classic builder，非 buildx），实测：

```
/tmp/aa1-buildtest/Dockerfile: FROM ubuntu:20.04 + RUN true
$ docker build -t aa1-true-test .
Successfully built ed1471a0a7a6
→ exit 0        （随后已 docker rmi 清理，/tmp/aa1-buildtest 已删除）
```
故下一步 UEFI 构建**不需要**额外装 `docker-buildx`/`docker-compose`。

---

## 后续构建命令草案（下一步用，未执行）

```
# 0) 统一前缀（当前 shell 未重登前必须）
D() { printf '%s\n' "$*" | newgrp docker; }

# 1) 准备构建上下文（build context 建议独立目录，勿污染 work/edk2）
mkdir -p work/docker-uefi-build
# Dockerfile 草案：FROM ubuntu:20.04；装 apt 依赖均在**容器内**，不动宿主
#   ENV DEBIAN_FRONTEND=noninteractive
#   RUN apt-get update && apt-get install -y --no-install-recommends \
#         build-essential uuid-dev nasm acpica-tools python3 python3-pip \
#         git ca-certificates gcc-aarch64-linux-gnu gcc-arm-linux-gnueabi \
#         bison flex
#   注意：容器内 apt 同样要能走代理 → build 时加 --build-arg 或在 Dockerfile 内设
#         HTTP_PROXY/HTTPS_PROXY（dockerd 已配代理，但 apt 需自己的变量）

# 2) 构建镜像
D 'docker build -t uefi-build:focal work/docker-uefi-build'

# 3) 源码以 bind mount 挂入，产物写回宿主（不写进镜像层）
D 'docker run --rm -v <WORKSPACE>/work/edk2:/src -w /src \
     uefi-build:focal bash -c "<edk2 build 命令>"'
```

注意：**下一步**若容器内 apt 需联网，要把 `HTTP_PROXY=http://127.0.0.1:7897` 传进容器；
`127.0.0.1` 在容器内指向容器自身，需改用宿主在 docker 网桥上的地址（`172.17.0.1`）
或加 `--network host`。

---

## 附：本机提权方式备忘

- 用 `pkexec <cmd>`（GUI 会话可用，弹 KDE Polkit 密码框）。
- **不要**用裸 `sudo`：无 tty 会卡在密码提示。
- pkexec 会等用户输入，务必给足超时（本次用 `timeout 600`）；超过约 3 分钟未输入，
  polkit 侧会 `FAILED to authenticate`，pkexec 退出非 0。
- 备用：`SUDO_ASKPASS=/usr/bin/ksshaskpass sudo -A <cmd>`。
- 每次 pkexec 前可先 `notify-send -u critical -t 0 "…"` 提醒用户看弹窗。

## 绝对未做的事（合规声明）

- 未在对话中索要密码；未使用裸 `sudo`。
- 未构建 UEFI（仅到环境就绪）。
- 未修改 `work/edk2`、`work/hackios`。
- 未操作任何设备（无 adb / fastboot）。
- 除 docker（及其必需依赖 containerd/runc/libpathrs）外未装系统包。