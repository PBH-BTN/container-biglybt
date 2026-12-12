"""Exercise real Linux tunnels against disposable local peers. No cloud VPN needed."""
from contextlib import contextmanager
import subprocess
import sys
import time
import uuid

image = sys.argv[1]
prefix = "bt-tunnel-" + uuid.uuid4().hex[:9]
server, client = prefix + "-server", prefix + "-client"
volume = prefix + "-vpn"


def docker(*args, check=True):
    ret = subprocess.run(["docker", *args], capture_output=True, text=True, errors="replace", timeout=70)
    if check and ret.returncode:
        raise RuntimeError(ret.stderr or ret.stdout)
    return ret.stdout.strip()


def sh(name, cmd):
    return docker("exec", name, "bash", "-ec", cmd)


def address(name):
    return docker("inspect", "-f", "{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}", name)


@contextmanager
def pair():
    flags = ["--cap-add", "NET_ADMIN", "--device", "/dev/net/tun", "--network", prefix]
    docker("network", "create", prefix)
    docker("volume", "create", volume)
    try:
        docker("run", "-d", "--name", server, *flags, "-v", volume + ":/profiles",
               "--entrypoint", "sleep", image, "infinity")
        yield flags
    except Exception:
        for n in (client, server):
            print(docker("logs", "--tail", "25", n, check=False))
        raise
    finally:
        docker("rm", "-fv", client, server, check=False)
        docker("volume", "rm", volume, check=False)
        docker("network", "rm", prefix, check=False)


def configure(kind, ip):
    if kind == "wireguard":
        sh(server, f"""umask 077
mkdir /profiles/wireguard
wg genkey > /tmp/server.key
wg genkey > /tmp/client.key
ip link add wgs type wireguard
ip addr add 10.77.0.1/24 dev wgs
wg set wgs listen-port 51900 private-key /tmp/server.key peer "$(wg pubkey < /tmp/client.key)" allowed-ips 10.77.0.2/32
ip link set wgs up
cat >/profiles/wireguard/wg0.conf <<EOF
[Interface]
Address = 10.77.0.2/24
PrivateKey = $(cat /tmp/client.key)
DNS = 10.77.0.1
[Peer]
PublicKey = $(wg pubkey < /tmp/server.key)
Endpoint = {ip}:51900
AllowedIPs = 0.0.0.0/0
PersistentKeepalive = 5
EOF""")
    elif kind == "openvpn":
        sh(server, f"""umask 077
mkdir /profiles/openvpn
cd /profiles/openvpn
for name in /tmp/server client; do
    openssl req -x509 -newkey rsa:2048 -nodes -subj /CN=test -days 1 -keyout "$name.key" -out "$name.crt" 2>/dev/null
done
fingerprint() {{ openssl x509 -in "$1" -noout -sha256 -fingerprint | cut -d= -f2; }}
openvpn --daemon --log /tmp/server.log --dev tun --proto udp --port 1194 --tls-server --dh none \
    --cert /tmp/server.crt --key /tmp/server.key --peer-fingerprint "$(fingerprint client.crt)" \
    --ifconfig 10.77.0.1 10.77.0.2 --disable-dco
cat >client.ovpn <<EOF
dev tun
proto udp
remote {ip} 1194
tls-client
nobind
ifconfig 10.77.0.2 10.77.0.1
cert client.crt
key client.key
peer-fingerprint $(fingerprint /tmp/server.crt)
redirect-gateway def1
EOF""")
    else:
        sh(server, f"""echo '{{"remote":"{ip}","address":"10.77.0.2/30"}}' > /profiles/{kind}.json
echo ": PSK \\"$(openssl rand -hex 32)\\"" > /profiles/ipsec.secrets""")


def exercise(kind):
    with pair() as flags:
        peer = address(server)
        configure(kind, peer)
        docker("run", "-d", "--name", client, *flags, "--shm-size", "1g",
               "-e", "KILL_SWITCH=true", "-e", "PASSWORD=loop-test",
               "-v", volume + ":/vpn:ro", image)
        if kind.startswith("gre"):
            local = address(client)
            sh(server, f"""ip tunnel add gs mode gre local {peer} remote {local} ttl 64
ip addr add 10.77.0.1/30 dev gs
ip link set gs up""")
            if kind == "gre-ipsec":
                sh(server, f"""cp /profiles/ipsec.secrets /etc/ipsec.secrets
cat >/etc/ipsec.conf <<EOF
conn test
    auto=start
    type=transport
    keyexchange=ikev2
    authby=psk
    left={peer}
    right={local}
    leftprotoport=47
    rightprotoport=47
EOF
ipsec start""")
        sh(client, "for i in {1..20}; do ping -W 1 -c 1 10.77.0.1 >/dev/null 2>&1 && exit 0; sleep 1; done; exit 1")
        dev = {"wireguard": "wg0", "openvpn": "tun0"}.get(kind, "btgre")
        sh(client, f"ip route get 1.1.1.1 | grep -w {dev}")
        if kind == "gre-ipsec":
            sh(client, "ip xfrm state | grep 'proto esp'")
        # The outer address remains directly connected. Verify a packet hits
        # the filter when the tunnel drops instead of just relying on timeout.
        sh(client, f"""ip link set {dev} down
ip route get {peer} oif eth0 | grep -w eth0
iptables -Z OUTPUT
if ping -I eth0 -c 1 -W 1 {peer}; then echo 'Direct traffic escaped' >&2; exit 1; fi
iptables -nvxL OUTPUT | grep -E 'policy DROP [1-9][0-9]* packets'""")
        print(f"{kind}: tunnel traffic and link-down protection passed", flush=True)


for profile in sys.argv[2:] or ["wireguard", "openvpn", "gre", "gre-ipsec"]:
    exercise(profile)
