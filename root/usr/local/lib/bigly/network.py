"""Run once before s6. Only allow the chosen tunnel to carry payload traffic."""
from ipaddress import ip_address, ip_interface, ip_network, IPv4Address, IPv4Interface
import json
import os
from pathlib import Path
import re
import shutil
import subprocess

VPN = Path("/vpn")
RUN = Path("/run/bigly-net")
LOCK = os.environ.get("KILL_SWITCH") == "true"
MARK = "51821"
TABLE = "51822"
DESKTOP = os.environ.get("DESKTOP", "")
if DESKTOP == "headless":
    PORTS = [str(int(os.getenv("WEBUI_PORT") or 18080))]
else:
    PORTS = [str(int(os.getenv(k) or v)) for k, v in
             (("CUSTOM_PORT", 3000), ("CUSTOM_HTTPS_PORT", 3001))]


def run(*args, **kw):
    return subprocess.run(list(map(str, args)), check=True, text=True, **kw)


def read(*args):
    return run(*args, stdout=subprocess.PIPE).stdout


def firewall(family, *args):
    run("iptables" if family == 4 else "ip6tables", "-w", *args)


def lockdown():
    for family in (4, 6):
        firewall(family, "-P", "OUTPUT", "DROP")
        firewall(family, "-P", "FORWARD", "DROP")
        if family == 4:
            # Block Docker's DNS proxy even before its port-remapping DNAT.
            firewall(4, "-t", "raw", "-A", "OUTPUT", "-d", "127.0.0.11", "-j", "DROP")
        firewall(family, "-A", "OUTPUT", "-o", "lo", "-j", "ACCEPT")
        for port in PORTS:
            firewall(family, "-A", "OUTPUT", "-p", "tcp", "--sport", port,
                     "-m", "conntrack", "--ctdir", "REPLY", "--ctstate", "ESTABLISHED",
                     "-j", "ACCEPT")


def select_profile():
    candidates = []
    for folder, pattern, kind in [("openvpn", "*.ovpn", "openvpn"),
                                  ("openvpn", "*.conf", "openvpn"),
                                  ("wireguard", "*.conf", "wireguard"),
                                  ("", "gre.json", "gre"),
                                  ("", "gre-ipsec.json", "gre-ipsec")]:
        candidates.extend((kind, p) for p in (VPN / folder).glob(pattern) if p.is_file())
    if len(candidates) > 1:
        raise ValueError("Mount only one VPN profile, refusing ambiguous routing")
    return candidates[0] if candidates else ("none", None)


def set_dns(addresses):
    values = os.environ.get("VPN_DNS") or addresses
    if not values and not LOCK:
        return
    servers = [ip_address(s) for s in re.split(r"[\s,]+", (values or "1.1.1.1").strip()) if s]
    if not servers or any(x.is_loopback or x.is_unspecified for x in servers):
        raise ValueError("Use non-loopback DNS addresses reachable through the tunnel")
    # resolv.conf is a Docker bind mount, so write in place.
    Path("/etc/resolv.conf").write_text("".join(f"nameserver {s}\n" for s in servers))


def route_bypass():
    # Keep browser replies and outer tunnel packets on the original gateway.
    for family in (4, 6):
        ip = ("ip", f"-{family}")
        defaults = json.loads(read(*ip, "-j", "route", "show", "default"))
        if not defaults:
            continue
        route = defaults[0]
        for entry in json.loads(read(*ip, "-j", "route", "show", "dev", route["dev"])):
            if entry["dst"] != "default" and "gateway" not in entry:
                run(*ip, "route", "replace", "table", TABLE, entry["dst"], "dev", route["dev"])
        via = ["via", route["gateway"]] if "gateway" in route else []
        run(*ip, "route", "replace", "table", TABLE, "default", *via, "dev", route["dev"])
        for port in PORTS:
            run(*ip, "rule", "add", "pref", 90, "ipproto", "tcp", "sport", port,
                "lookup", TABLE)
        run(*ip, "rule", "add", "pref", 91, "fwmark", MARK, "lookup", TABLE)


def allow_tunnel(name, protocol=None):
    if LOCK:
        for family in (4, 6):
            firewall(family, "-A", "OUTPUT", "-o", name, "-j", "ACCEPT")
            if protocol:
                for proto in protocol:
                    firewall(family, "-A", "OUTPUT", "-p", proto, "-m", "mark",
                             "--mark", MARK, "-j", "ACCEPT")


def route_inner(network, device):
    net = ip_network(network, strict=False)
    ip = ("ip", f"-{net.version}")
    run(*ip, "route", "replace", net, "dev", device, "table", MARK)
    run(*ip, "rule", "add", "pref", 110, "to", net, "lookup", MARK)


def wireguard(profile):
    conf = profile.read_text()
    fields = {}
    for line in conf.splitlines():
        key, sep, value = line.split("#", 1)[0].partition("=")
        if not sep:
            continue
        key = key.strip().lower()
        if key in ("preup", "postup", "predown", "postdown", "table", "saveconfig", "fwmark"):
            raise ValueError(f"Unsupported WireGuard directive: {key}")
        fields.setdefault(key, []).extend(v.strip() for v in value.split(","))
    if not fields.get("address") or not fields.get("allowedips"):
        raise ValueError("Missing WireGuard Address or AllowedIPs")
    # wg-quick strip only parses, never runs user hooks or changes DNS/sysctls.
    source = RUN / "wg0.conf"
    source.write_text(conf)
    stripped = read("wg-quick", "strip", source)
    run("ip", "link", "add", "wg0", "type", "wireguard")
    run("wg", "setconf", "wg0", "/dev/stdin", input=stripped)
    run("wg", "set", "wg0", "fwmark", MARK)
    for addr in fields["address"]:
        run("ip", "addr", "add", ip_interface(addr), "dev", "wg0")
    run("ip", "link", "set", "wg0", "mtu", int(fields.get("mtu", [1420])[0]), "up")
    for net in dict.fromkeys(fields["allowedips"]):
        route_inner(net, "wg0")
    set_dns(",".join(fields.get("dns", [])))
    allow_tunnel("wg0", ["udp"])


def openvpn(profile):
    if not Path("/dev/net/tun").exists():
        raise ValueError("OpenVPN needs --device /dev/net/tun")
    conf = profile.read_text()
    if re.search(r"(?im)^\s*(?:--)?(?:daemon|management|plugin|config|dev-type\s+tap|dev\s+tap\S*)\b", conf):
        raise ValueError("Use a foreground TUN client profile without management or plugins")
    (RUN / "profile").unlink(missing_ok=True)
    (RUN / "profile").symlink_to(profile)
    set_dns("")
    allow_tunnel("tun0", ["udp", "tcp"])


def gre(profile, secure):
    data = json.loads(profile.read_text())
    remote = IPv4Address(data["remote"])
    address = IPv4Interface(data["address"])
    route = json.loads(read("ip", "-j", "route", "get", remote))[0]
    local = IPv4Address(data.get("local", route["prefsrc"]))
    via = ["via", route["gateway"]] if "gateway" in route else []
    run("ip", "route", "replace", remote, *via, "dev", route["dev"], "table", TABLE)
    run("ip", "rule", "add", "pref", 92, "to", remote, "lookup", TABLE)
    if secure:
        # Enforce XFRM in both directions, even when the global kill switch is disabled.
        for chain, flag, direction in [("OUTPUT", "-d", "out"), ("INPUT", "-s", "in")]:
            args = ("-A", chain, "-p", "gre", flag, remote)
            firewall(4, *args, "-m", "policy", "--dir", direction, "--pol", "ipsec", "-j", "ACCEPT")
            firewall(4, *args, "-j", "DROP")
        if LOCK:
            for port in ("500", "4500"):
                firewall(4, "-A", "OUTPUT", "-p", "udp", "-d", remote, "--dport", port,
                         "-m", "owner", "--uid-owner", "0", "-j", "ACCEPT")
            firewall(4, "-A", "OUTPUT", "-p", "esp", "-d", remote, "-j", "ACCEPT")
        shutil.copyfile(VPN / "ipsec.secrets", "/etc/ipsec.secrets")
        os.chmod("/etc/ipsec.secrets", 0o600)
        Path("/etc/ipsec.conf").write_text(f"""conn gre-tunnel
    auto=start
    type=transport
    keyexchange=ikev2
    authby=psk
    left={local}
    right={remote}
    leftprotoport=47
    rightprotoport=47
    keyingtries=%forever
    dpdaction=restart
    dpddelay=20s
""")
    elif LOCK:
        firewall(4, "-A", "OUTPUT", "-p", "gre", "-d", remote, "-j", "ACCEPT")
    key = ["key", int(data["key"])] if "key" in data else []
    run("ip", "tunnel", "add", "btgre", "mode", "gre", "remote", remote, "local", local,
        "ttl", 64, *key)
    run("ip", "address", "add", address, "dev", "btgre")
    run("ip", "link", "set", "btgre", "mtu", int(data.get("mtu", 1380)), "up")
    for net in data.get("routes", ["0.0.0.0/0"]):
        route_inner(net, "btgre")
    set_dns(data.get("dns", ""))
    allow_tunnel("btgre")


def main():
    os.umask(0o077)
    if LOCK:
        lockdown()
    RUN.mkdir(mode=0o700, exist_ok=True)
    (RUN / "locked").unlink(missing_ok=True)
    if LOCK:
        (RUN / "locked").touch()
    kind, profile = select_profile()
    if profile:
        route_bypass()
        if kind == "wireguard":
            wireguard(profile)
        elif kind == "openvpn":
            openvpn(profile)
        else:
            gre(profile, kind == "gre-ipsec")
    (RUN / "kind").write_text(kind)
    print(f"[network] profile={kind} kill-switch={LOCK}", flush=True)


if __name__ == "__main__":
    main()
