#!/bin/bash
set -euo pipefail
source /etc/os-release
[[ $ID == ubuntu && $PRETTY_NAME == *LTS* ]]
export DEBIAN_FRONTEND=noninteractive
echo 'Acquire::Retries "5";' > /etc/apt/apt.conf.d/80retry
# Skip optional AppStream catalogues while installing packages.
for index in 50appstream 60icons; do
    if [[ -f /etc/apt/apt.conf.d/$index ]]; then mv /etc/apt/apt.conf.d/$index /tmp/build/; fi
done
if ! command -v curl >/dev/null 2>&1; then
    apt-get update --error-on=any
    apt-get install -y --no-install-recommends ca-certificates curl
fi
key() {
    curl --retry 5 --retry-all-errors -fsSL "$1" -o "/etc/apt/keyrings/$2"
    echo "$3  /etc/apt/keyrings/$2" | sha256sum -c -
}
mkdir -p /etc/apt/keyrings
key https://swupdate.openvpn.net/repos/repo-public.gpg openvpn.asc 1937b44fbdf4cbe0e187d25fda81dff000bfc9a614975cfb8db83e8945ce710d
key "https://pkgs.tailscale.com/stable/ubuntu/$VERSION_CODENAME.noarmor.gpg" tailscale.gpg 3e03dacf222698c60b8e2f990b809ca1b3e104de127767864284e6c228f1fb39
echo "deb [signed-by=/etc/apt/keyrings/openvpn.asc] https://build.openvpn.net/debian/openvpn/stable $VERSION_CODENAME main" > /etc/apt/sources.list.d/openvpn.list
echo "deb [signed-by=/etc/apt/keyrings/tailscale.gpg] https://pkgs.tailscale.com/stable/ubuntu $VERSION_CODENAME main" > /etc/apt/sources.list.d/tailscale.list
apt-get update --error-on=any
apt-get upgrade -y --no-install-recommends -o Dpkg::Options::=--force-confold
case "$DESKTOP" in
    xfce)     extra=(flatpak dbus-x11 gnome-software gnome-software-plugin-flatpak) ;;
    kde)      extra=(flatpak dbus-x11 plasma-discover plasma-discover-backend-flatpak) ;;
    headless) extra=(xvfb openbox dbus-x11 fonts-dejavu-core fonts-noto-cjk) ;;
    *) exit 64 ;;
esac
apt-get install -y --no-install-recommends \
    "${extra[@]}" \
    ca-certificates curl python3 iproute2 iptables openvpn tailscale \
    strongswan-starter strongswan-charon libstrongswan-extra-plugins libcharon-extra-plugins \
    openjdk-25-jre libjna-java libwebkit2gtk-4.1-0 libgtk-3-0t64 \
    x11-utils procps zip unzip
update-alternatives --set java "/usr/lib/jvm/java-25-openjdk-$(dpkg --print-architecture)/bin/java"
java -version 2>&1 | grep 'version "25'
if [[ $DESKTOP != headless ]]; then
    # Seed a signed, user-scoped remote even when the first boot is offline.
    curl -fsSL --retry 5 --retry-all-errors https://dl.flathub.org/repo/flathub.flatpakrepo \
        -o /usr/share/flathub.flatpakrepo
    echo "3371dd250e61d9e1633630073fefda153cd4426f72f4afa0c3373ae2e8fea03a  /usr/share/flathub.flatpakrepo" | sha256sum -c -
fi
for index in 50appstream 60icons; do
    if [[ -f /tmp/build/$index ]]; then mv /tmp/build/$index /etc/apt/apt.conf.d/; fi
done
apt-get clean
rm -rf /var/lib/apt/lists/*
