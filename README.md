# container-biglybt

Ubuntu LTS 上的 BiglyBT 图形客户端，使用 OpenJDK 25 和 Selkies 远程桌面。基于 [LinuxServer Webtop](https://docs.linuxserver.io/images/docker-webtop/)，提供 XFCE 和 KDE Plasma 两个 X11 桌面。使用 [BiglyBT 官方 Unix 发行包](https://github.com/BiglySoftware/BiglyBT/releases/latest)和原版启动器，保留自升级、重启和插件安装流程。

| 桌面 | GHCR | Docker Hub |
| --- | --- | --- |
| XFCE | `ghcr.io/ghost-chu/container-biglybt:xfce` | `ghostchu/container-biglybt:xfce` |
| KDE | `ghcr.io/ghost-chu/container-biglybt:kde` | `ghostchu/container-biglybt:kde` |

`latest` 指向 XFCE。每个桌面标签包含 `linux/amd64` 和 `linux/arm64`。以 [Actions](https://github.com/Ghost-chu/container-biglybt/actions) 和注册表实际发布状态为准。

## 运行

```sh
git clone https://github.com/Ghost-chu/container-biglybt.git
cd container-biglybt
cp .env.example .env
mkdir -p vpn downloads
```

先编辑 `.env`，设置强密码 `PASSWORD`，用 `DESKTOP=xfce` 或 `DESKTOP=kde` 选择桌面。默认 Compose 配置开启断网保护。**如果没有挂载隧道配置，桌面可以登录，应用不能访问外网。** 需要直接联网时显式设置 `KILL_SWITCH=false`。

```sh
docker compose pull
docker compose up -d --no-build
docker compose logs -f --tail 80
```

浏览器访问 [https://localhost:3001](https://localhost:3001)，用户名默认 `biglybt`。初次启动使用自签名证书。需要从其他机器访问时建议用 SSH 端口转发。不要向公网直接暴露桌面。单独用 `docker run` 时务必配置 `PASSWORD`，基础镜像默认不要求认证。Compose 只发布宿主机回环端口。

需要从本地构建时执行 `docker compose build && docker compose up -d --no-build`。每个桌面使用独立的 Compose 项目名即可并行运行，例如 `docker compose -p bt-kde up -d`，记得区分 `WEB_PORT` 和下载目录。不要让两个运行中的实例共享同一份配置。

## 数据与更新

| 挂载点 | 内容 |
| --- | --- |
| `/config` | 用户主目录、桌面、证书、BiglyBT 安装和配置、I2P 数据 |
| `/config/biglybt` | 首次启动从镜像复制的可写安装目录，包括程序、SWT 和共享插件 |
| `/config/.biglybt` | BiglyBT 配置、用户插件及其设置、任务状态和 JVM 参数 |
| `/downloads` | 对应项目中的 `downloads/`。请在 BiglyBT 中将下载目录设为此处 |
| `/var/lib/tailscale` | 独立命名卷，保存设备身份 |
| `/vpn` | 宿主机 `vpn/`，只读。切勿提交真实密钥或配置 |

s6 在启动器结束后等待 5 秒再拉起 BiglyBT，包括异常退出和手动关闭。停机用 `docker compose stop`。首次生成的 `java.vmoptions` 采用 `BIGLYBT_HEAP`，默认 `1024m`，后续直接修改文件。可通过 `PUID` 和 `PGID` 设置普通用户身份，Compose 默认 1000。挂载目录应允许该用户写入。

镜像更新会刷新系统组件和初始安装包。已有 `/config/biglybt` 始终优先，避免覆盖用户通过内置更新器安装的版本。需要重新采用镜像中的程序时，先停机备份整个 `/config`，再重命名 `/config/biglybt`，重启后迁移所需的共享插件。保留 `.biglybt`。不要执行 `docker compose down -v`，该操作会删除命名卷。

## 隧道和断网保护

将一种可信客户端配置放入 `vpn/`，再执行 `docker compose up -d --force-recreate`。启动时自动识别，匹配多份配置会报错停止。可参考 [examples](examples/)。示例中的文档地址、凭据和对端参数必须替换。

| 类型 | 文件 | 要求 |
| --- | --- | --- |
| OpenVPN | `vpn/openvpn/*.ovpn` 或 `*.conf` | TUN 客户端，证书、私钥、认证文件可用相对此目录的路径。全隧道用 `redirect-gateway def1` 或服务端下发的路由。禁止 daemon、插件、嵌套配置和管理端口 |
| WireGuard | `vpn/wireguard/*.conf` | 自动配置 wg0，按 AllowedIPs 添加路由。支持多 Peer，支持 Address、MTU、DNS。不要使用 Table、FwMark、SaveConfig 或脚本钩子 |
| GRE | `vpn/gre.json` | IPv4 外层。remote 为对端 IP，address 为本端隧道 CIDR。可选 local、key、mtu、routes、dns。默认路由为 `0.0.0.0/0`。**GRE 本身没有加密或身份校验** |
| GRE + IPsec | `vpn/gre-ipsec.json` 和 `vpn/ipsec.secrets` | strongSwan IKEv2 PSK 传输模式，双方保护协议 47。即使关闭全局断网保护，也拒绝这个对端的明文 GRE |

宿主机需提供对应内核功能，包含 netfilter、TUN、WireGuard、GRE 或 XFRM。Compose 使用独立网络命名空间和 `NET_ADMIN`，没有使用 privileged。只有 OpenVPN 必须映射 `/dev/net/tun`，其他模式在没有该设备的主机上可以移除 Compose 的 devices 段。GRE 需要外部网络能转发 IP 协议 47，IPsec 还涉及 UDP 500/4500 和 ESP，普通 Docker 端口映射无法转发裸 GRE。跨 NAT 部署前检查对端的寻址和转发能力。禁止搭配 host 网络或共享其他容器的网络命名空间，以免改变宿主或其他容器的路由和防火墙。

- `KILL_SWITCH=true` 在 s6 和桌面启动前对 IPv4、IPv6 的 OUTPUT 和 FORWARD 设默认丢弃。规则安装失败即停止启动。只放行回环、浏览器连接的回复、隧道传输报文和经指定隧道接口路由的流量。不会因一次握手成功放开物理网卡。隧道消失、路由回退、仅分流部分地址或只有 IPv4 隧道时，其他直连流量继续被丢弃。
- [Docker 内置 DNS](https://docs.docker.com/engine/network/) 的 `127.0.0.11` 也会被拦截。开启保护时请给隧道端点填写 IP，避免启动依赖外部 DNS。用 `VPN_DNS` 指定经隧道可达的 DNS 服务器，多个地址用逗号分隔。其次采用 WireGuard 或 GRE 配置中的 DNS。保护开启且配置中未指定时使用 `1.1.1.1`，只允许从隧道访问。OpenVPN 不执行外部 DNS 更新脚本。
- `KILL_SWITCH=false` 允许直接联网和分流。裸镜像默认关闭，Compose 默认开启。防火墙用于阻止路由回退泄漏，不能判断 GRE 对端是否可信，也无法抵御掌握容器 root 或宿主机权限的操作者。VPN 配置由管理员提供，按敏感文件保护。
- `ENABLE_TAILSCALE=true` 以用户态网络运行 tailscaled，启动后执行 `docker compose exec biglybt tailscale up --accept-dns=false` 认证。SOCKS5 监听 `127.0.0.1:1055`。它不接管默认路由。开启断网保护时需要先有可用隧道。
- `ENABLE_I2P=true` 启动 Java I2P 路由器，在容器内浏览器访问 `http://127.0.0.1:7657/`。是否在 BiglyBT 插件中使用它由用户配置。Tailscale 和 I2P 均已预装，默认不运行，也不会自动解除断网保护。

## 构建与发布

```sh
docker build --pull --no-cache --build-arg DESKTOP=xfce -t bigly:xfce .
docker build --pull --no-cache --build-arg DESKTOP=kde -t bigly:kde .
bash tests/smoke.sh bigly:xfce
docker run --rm --entrypoint cat bigly:xfce /etc/bigly-versions
```

[工作流](.github/workflows/images.yml) 在 master 推送、手动触发和每周一 04:23 UTC 运行。PR 仅构建和测试。CI 与 Compose 构建都强制拉取新 Webtop 并禁用构建缓存。APT 更新 Ubuntu 软件包、OpenJDK 25 和 strongSwan，另用 [Tailscale 稳定源](https://pkgs.tailscale.com/stable/)及 [OpenVPN stable](https://community.openvpn.net/Pages/OpenVPN%20software%20repos)。[WireGuard 工具](https://git.zx2c4.com/wireguard-tools/)取最新发行源码验证签名后编译，内核由宿主提供。[I2P](https://i2p.net/en/downloads/) 和 BiglyBT 在构建时解析官方稳定版并核对 SHA-256。Selkies 跟随上游 Webtop 的集成版本。软件源密钥指纹或文件格式变化导致校验失败时需要人工核对。

两个桌面分别使用 GitHub 的 x64 和 ARM64 原生运行器。测试通过后合并 GHCR 多架构清单，再同步到 Docker Hub。GHCR 使用内置 `GITHUB_TOKEN`，首次发布请检查包的可见性。Docker Hub 使用账户 `ghostchu`，在仓库的 Actions Secrets 中配置具有目标仓库写权限的 `DOCKERHUB_TOKEN`。缺少时仅发布 GHCR。

[Webtop 镜像清单](https://docs.linuxserver.io/images/docker-webtop/)和 [Selkies 二进制发行包](https://github.com/selkies-project/selkies/releases/latest)的共同原生平台是 x86_64 和 aarch64。未提供 32 位 x86、armhf/armv7、s390x、powerpc、ppc64el、mips、mipsel、mips64、mips64el、riscv64 或 loongarch64 原生标签。这些平台还需要可用的桌面基础镜像、JVM、SWT、本地编码库及 VPN 软件包。
