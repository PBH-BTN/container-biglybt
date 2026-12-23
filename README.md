# container-biglybt

Ubuntu LTS 上的 BiglyBT 图形客户端，使用 OpenJDK 25 和 Selkies 远程桌面。基于 [LinuxServer Webtop](https://docs.linuxserver.io/images/docker-webtop/)，提供 XFCE 和 KDE Plasma 两个 X11 桌面。使用 [BiglyBT 官方 Unix 发行包](https://github.com/BiglySoftware/BiglyBT/releases/latest)和原版启动器，保留自升级、重启和插件安装流程。

| 桌面 | GHCR | Docker Hub |
| --- | --- | --- |
| XFCE | `ghcr.io/ghost-chu/container-biglybt:xfce` | `ghostchu/container-biglybt:xfce` |
| KDE | `ghcr.io/ghost-chu/container-biglybt:kde` | `ghostchu/container-biglybt:kde` |

`latest` 指向 XFCE。每个桌面标签包含 `linux/amd64` 和 `linux/arm64`。以 [Actions](https://github.com/Ghost-chu/container-biglybt/actions) 和注册表实际发布状态为准。

## 最简部署

```yaml
services:
  peerbanhelper:
    image: ghostchu/peerbanhelper-snapshot:sha-9d47ce9
    restart: unless-stopped
    container_name: "peerbanhelper"
    volumes:
      - /opt/docker-pbh-demo/peerbanhelper:/app/data
    network_mode: host
    # ports:
    #   - 9898:9898
    environment:
      - TZ=Etc/UTC
      - PBH_DEMOMODE=true
      - PBH_WEB_REQUIRELOGIN=false
    stop_grace_period: 30s
    extra_hosts:
      - "host.docker.internal:host-gateway"
  biglybt:
    image: ${REGISTRY:-ghcr.io/ghost-chu}/container-biglybt:xfce
    restart: unless-stopped
    container_name: "biglybt"
    stop_grace_period: 40s
    shm_size: 1gb
    cap_add:
      - NET_ADMIN
    security_opt:
      - no-new-privileges:true
    # 使用 OpenVPN 时取消以下两行的注释。硬件编码可另加 /dev/dri:/dev/dri。
    # devices:
    #   - /dev/net/tun:/dev/net/tun
    network_mode: host
    # ports:
    #   - 28080:28080
    #   - 4000:4000
    #   - 4001:4001
    #   - 51000:51000
    #   - 51000:51000/udp
    #   - 51001:51001
    #   - 51001:51001/udp
    volumes:
      - /opt/docker-pbh-demo/biglybt/config:/config             # 整个家目录，包括桌面、应用、Flatpak 运行时和 BiglyBT
      #- tailscale:/var/lib/tailscale
      - /opt/docker-pbh-demo/biglybt/downloads:/downloads
      #- ${VPN_DIR:-./vpn}:/vpn:ro
      # - ./desktop-password:/run/secrets/desktop-password:ro
    environment:
      SELKIES_BASIC_AUTH_USER: "admin"
      SELKIES_BASIC_AUTH_PASSWORD: "BmWy5vAtMR7dXp3HdHGc"
      KILL_SWITCH: "false"
      # ENABLE_TAILSCALE: "${ENABLE_TAILSCALE:-false}"
      PUID: "${PUID:-1000}"
      PGID: "${PGID:-1000}"
      TZ: "${TZ:-Asia/Shanghai}"
      LC_ALL: "${LC_ALL:-zh_CN.UTF-8}"
      LANGUAGE: "${LANGUAGE:-zh_CN:zh}"
      BIGLYBT_HEAP: "${BIGLYBT_HEAP:-1024m}"   # 仅首次生成 java.vmoptions
      JDK_JAVA_OPTIONS: "${JDK_JAVA_OPTIONS:--Duser.language=zh -Duser.country=CN}"
```

## 运行

```sh
git clone https://github.com/Ghost-chu/container-biglybt.git
cd container-biglybt
cp .env.example .env
mkdir -p vpn downloads
```

在 `.env` 设置强密码 `PASSWORD`。密码含 `$`、空格或 `#` 时建议用单引号。Compose 默认开启断网保护。**没有挂载隧道配置时可以登录桌面，应用和软件中心不能联网。** 需要直接联网时显式设置 `KILL_SWITCH=false`。

### 选择桌面

| 桌面 | 完整 Compose 文件 | 默认 HTTPS 地址 | 默认下载挂载 |
| --- | --- | --- | --- |
| XFCE | [docker-compose.xfce.yml](docker-compose.xfce.yml) | [localhost:3001](https://localhost:3001) | `./downloads-xfce` |
| KDE Plasma | [docker-compose.kde.yml](docker-compose.kde.yml) | [localhost:3002](https://localhost:3002) | `./downloads-kde` |

选择一条命令即可。两个文件各自定义项目名、命名卷和端口，也可以同时运行。单独下载时，把 [flatpak-seccomp.json](flatpak-seccomp.json) 放在 YAML 同目录。使用 OpenVPN 时取消 `devices` 和 TUN 映射的注释。

```sh
docker compose -f docker-compose.xfce.yml up -d --pull always
docker compose -f docker-compose.kde.yml up -d --pull always
```

两份文件按用途列出镜像参数与 Selkies 2.3 的环境选项。可选行默认注释。取消注释后，可直接填写值或将空值键交给同名的 shell 变量或 `.env`。例如启用 `# ENABLE_TAILSCALE: ...` 后在 `.env` 中写 `ENABLE_TAILSCALE=true`。通过 `docker compose -f docker-compose.kde.yml config --quiet` 检查配置，避免在日志中打印展开的凭据。

Webtop 通过启动参数控制监听方式、端口和证书。端口用 `CUSTOM_PORT` 和 `CUSTOM_HTTPS_PORT`，证书位于 `/config/ssl/cert.pem` 和 `cert.key`。登录固定开启。桌面以 X11 为准，Wayland、其他会话类型和主令牌模式未纳入测试。命令 `docker run --rm --entrypoint selkies ghcr.io/ghost-chu/container-biglybt:xfce --help` 可查看当前版本参数说明。

### 已有部署和本地构建

已有部署可以继续使用 [compose.yaml](compose.yaml)，在 `.env` 用 `DESKTOP=xfce` 或 `DESKTOP=kde` 选择桌面。默认端口为 3001，下载目录为 `./downloads`。

```sh
docker compose pull
docker compose up -d --no-build
docker compose logs -f --tail 80
```

迁移到独立 Compose 文件前先用原配置执行 `docker compose stop`。用 `docker inspect "$(docker compose ps -aq biglybt)" --format '{{json .Mounts}}'` 核对原有挂载，将原命名卷名填入 `CONFIG_VOLUME`、`TAILSCALE_VOLUME`，另设 `DOWNLOADS_DIR=./downloads`。原来用宿主目录挂载的，保持原来的目录路径。默认项目名不同，未指定原卷时会创建空家目录。两个运行中的实例不能共用同一份家目录。保留原来的 PUID 和 PGID。

本地构建用 `docker compose build && docker compose up -d --no-build`。

### Selkies 鉴权

使用 Selkies 内置 HTTP Basic 登录，默认用户名为 `biglybt`。没有设置密码时容器会退出。使用 HTTPS，自签名证书可替换。只发布宿主机回环端口，需要从其他机器访问时建议用 SSH 端口转发。按 [Webtop 的安全建议](https://docs.linuxserver.io/images/docker-webtop/)，公网访问应另加带强鉴权的反向代理。

| 变量 | 用法 |
| --- | --- |
| `SELKIES_BASIC_AUTH_USER` | 用户名，兼容 `CUSTOM_USER` |
| `SELKIES_BASIC_AUTH_PASSWORD` | 登录密码，兼容 `PASSWORD`。同时设置时优先使用 Selkies 变量 |
| `SELKIES_BASIC_AUTH_VIEWONLY_PASSWORD` | 可选的只读密码。与主密码不同，使用同一个用户名 |
| `SELKIES_BASIC_AUTH_PASSWORD_FILE` | 可选的容器内密码文件。注释主密码行，启用对应的只读挂载和文件变量，保证桌面用户可读 |

环境变量可以被有 Docker 管理权限的用户读取。不要提交 `.env` 和密码文件。改密后执行原来的 `up -d --force-recreate` 命令，不会清空家目录。

## 应用中心与家目录

两个桌面的 Linux 用户均为 `abc`，家目录为 **`/config`**。只要复用同一个 Linux 命名卷即可保留文档、隐藏文件、桌面布局、应用和个人配置。请勿给子目录另挂空卷。Windows 和 macOS 上推荐使用 Docker 命名卷以支持符号链接和 Unix 权限。

| 应用来源 | 安装方式 | 持久化位置 |
| --- | --- | --- |
| Selkies 侧栏的应用中心 | 直接安装，使用 [proot-apps](https://github.com/linuxserver/proot-apps) | `~/proot-apps`、`~/.local/bin`、`~/.local/share/applications` 和桌面快捷方式 |
| KDE 自带的 [Discover](https://apps.kde.org/discover/) | 选择用户级 Flathub 来源 | `~/.local/share/flatpak` 保存程序和运行时，`~/.var/app` 保存应用数据 |
| XFCE 的 GNOME Software | 同样选择用户级 Flathub，默认按用户安装 | 与 Discover 相同 |

镜像为新家目录离线预置 Flathub 的签名校验密钥和源，首次联网后才能加载目录。设 `ENABLE_FLATHUB=false` 可跳过首次初始化。已有的 Flatpak 仓库保持原样，手动删除的来源不会在重启时加回。可用 `flatpak remotes --user`、`flatpak list --user` 和 `selkies-proot list` 核对。如需手工添加来源，请在桌面终端执行 [Flatpak 用户级安装](https://docs.flatpak.org/en/latest/using-flatpak.html)命令。

```sh
flatpak remote-add --user --if-not-exists flathub https://dl.flathub.org/repo/flathub.flatpakrepo
```

持久化适用于上述用户级安装。Discover 使用 Flatpak 和 KDE 桌面扩展来源。Selkies 的会话总线不提供特权 PackageKit 服务，因此镜像禁用了 Discover 中不可用的系统包后端。系统 APT、Snap 或系统范围的 Flatpak 会修改容器系统层，重建时不能保留。不要挂载整个 `/usr` 或单独携带 dpkg 数据库。

Flatpak 运行沙箱需要用户命名空间。Compose 使用随仓库提供的 seccomp 文件，基于 [Moby 默认规则](https://github.com/moby/profiles/blob/a0fa70805f742f7da15b367770d802ea2a86c68b/seccomp/default.json) 修改，见 [原许可证](LICENSE.moby)。为 Bubblewrap 额外允许带 `CLONE_NEWUSER` 的 clone 和 unshare，以及 mount、umount2 和 pivot_root。这些放宽的规则适用于整个容器。容器不授予 SYS_ADMIN，保留 no-new-privileges。镜像通过 `FLATPAK_BWRAP` 在私有进程和挂载命名空间里运行原版 Bubblewrap，让它在独立的 procfs 里禁用沙箱内的嵌套用户命名空间。

宿主机的 AppArmor、内核或运行时仍可能禁止嵌套沙箱。在桌面终端执行 `"$FLATPAK_BWRAP" --unshare-user --disable-userns --ro-bind / / /bin/true` 可检查兼容性。只用 Selkies 应用中心时可以移除 Compose 的 seccomp 行使用 Docker 默认规则。

## qBittorrent WebUI

构建镜像时自动下载 [qBittorrent WebUI 最新稳定版](https://github.com/PBH-BTN/biglybt-qbittorrentwebui/releases/latest)，核对 GitHub 发布附件的 SHA-256 后随 BiglyBT 安装到 `/config/biglybt/plugins/qbtwebui/`。启动时无需联网。已有 `/config/biglybt` 的部署沿用原安装，不自动补装或替换插件。

在容器桌面的浏览器中打开 [WebUI](http://127.0.0.1:18080/)，默认用户名为 `admin`。在 BiglyBT 的 **工具 → 选项 → 插件 → qBittorrent WebUI** 查看临时密码并设置长期密码。Compose 默认不向宿主机映射此端口。

## 数据与更新

| 挂载点 | 内容 |
| --- | --- |
| `/config` | 用户主目录、桌面、证书、BiglyBT 安装和配置 |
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

宿主机需提供对应内核功能，包含 netfilter、TUN、WireGuard、GRE 或 XFRM。Compose 使用独立网络命名空间和 `NET_ADMIN`，没有使用 privileged。只有 OpenVPN 必须映射 `/dev/net/tun`，在独立配置里请启用 devices 段。GRE 需要外部网络能转发 IP 协议 47，IPsec 还涉及 UDP 500/4500 和 ESP，普通 Docker 端口映射无法转发裸 GRE。跨 NAT 部署前检查对端的寻址和转发能力。禁止搭配 host 网络或共享其他容器的网络命名空间，以免改变宿主或其他容器的路由和防火墙。

- `KILL_SWITCH=true` 在 s6 和桌面启动前对 IPv4、IPv6 的 OUTPUT 和 FORWARD 设默认丢弃。规则安装失败即停止启动。只放行回环、浏览器连接的回复、隧道传输报文和经指定隧道接口路由的流量。不会因一次握手成功放开物理网卡。隧道消失、路由回退、仅分流部分地址或只有 IPv4 隧道时，其他直连流量继续被丢弃。
- [Docker 内置 DNS](https://docs.docker.com/engine/network/) 的 `127.0.0.11` 也会被拦截。开启保护时请给隧道端点填写 IP，避免启动依赖外部 DNS。用 `VPN_DNS` 指定经隧道可达的 DNS 服务器，多个地址用逗号分隔。其次采用 WireGuard 或 GRE 配置中的 DNS。保护开启且配置中未指定时使用 `1.1.1.1`，只允许从隧道访问。OpenVPN 不执行外部 DNS 更新脚本。
- `KILL_SWITCH=false` 允许直接联网和分流。裸镜像默认关闭，Compose 默认开启。防火墙用于阻止路由回退泄漏，不能判断 GRE 对端是否可信，也无法抵御掌握容器 root 或宿主机权限的操作者。VPN 配置由管理员提供，按敏感文件保护。
- `ENABLE_TAILSCALE=true` 以用户态网络运行 tailscaled，启动后执行 `docker compose exec biglybt tailscale up --accept-dns=false` 认证。SOCKS5 监听 `127.0.0.1:1055`。它不接管默认路由。开启断网保护时需要先有可用隧道。
- I2P 由 BiglyBT 自身的插件管理，镜像不额外安装或启动独立路由器。

## 构建与发布

```sh
docker build --pull --no-cache --build-arg DESKTOP=xfce -t bigly:xfce .
docker build --pull --no-cache --build-arg DESKTOP=kde -t bigly:kde .
bash tests/smoke.sh bigly:xfce
python3 tests/tunnels.py bigly:xfce
docker run --rm --entrypoint cat bigly:xfce /etc/bigly-versions
```

`tests/tunnels.py` 用临时容器配对测试四种隧道，检查隧道连通性、默认路由和接口关闭后的防火墙丢包。需要支持上述协议的 Linux 内核及 TUN 设备。

[工作流](.github/workflows/images.yml) 在 master 推送、手动触发和每周一 04:23 UTC 运行。PR 仅构建和测试。CI 与 Compose 构建都强制拉取新 Webtop 并禁用构建缓存。APT 更新 Ubuntu 软件包、OpenJDK 25 和 strongSwan，另用 [Tailscale 稳定源](https://pkgs.tailscale.com/stable/)及 [OpenVPN stable](https://community.openvpn.net/Pages/OpenVPN%20software%20repos)。[WireGuard 工具](https://github.com/WireGuard/wireguard-tools)取最新稳定标签，核对签名及发布者指纹后编译，内核由宿主提供。BiglyBT 在构建时解析官方稳定版并核对 SHA-256。Selkies 跟随上游 Webtop 的集成版本。软件源密钥指纹或文件格式变化导致校验失败时需要人工核对。

两个桌面分别使用 GitHub 的 x64 和 ARM64 原生运行器。测试通过后合并 GHCR 多架构清单，再同步到 Docker Hub。GHCR 使用内置 `GITHUB_TOKEN`，首次发布请检查包的可见性。Docker Hub 使用账户 `ghostchu`，在仓库的 Actions Secrets 中配置具有目标仓库写权限的 `DOCKERHUB_TOKEN`。缺少时仅发布 GHCR。

[Webtop 镜像清单](https://docs.linuxserver.io/images/docker-webtop/)和 [Selkies 二进制发行包](https://github.com/selkies-project/selkies/releases/latest)的共同原生平台是 x86_64 和 aarch64。未提供 32 位 x86、armhf/armv7、s390x、powerpc、ppc64el、mips、mipsel、mips64、mips64el、riscv64 或 loongarch64 原生标签。这些平台还需要可用的桌面基础镜像、JVM、SWT、本地编码库及 VPN 软件包。
