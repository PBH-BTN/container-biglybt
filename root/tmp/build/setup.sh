#!/bin/bash
set -eu
mkdir -p /vpn /downloads
chmod 755 /usr/local/bin/{boot,healthcheck} /usr/local/lib/bigly/start /opt/biglybt/biglybt
cd /etc/s6-overlay/s6-rc.d
for service in svc-biglybt svc-i2p svc-tailscale svc-vpn; do
    mkdir -p "$service/dependencies.d"
    touch "$service/dependencies.d/init-services" "user/contents.d/$service"
    echo longrun > "$service/type"
    chmod 755 "$service/run"
done
echo 25000 > svc-biglybt/timeout-kill
{
    echo "BiglyBT $(cat /opt/biglybt/.image-version)"
    echo "I2P $(cat /opt/i2p/.image-version)"
    selkies --version
    wg --version
    dpkg-query -W openjdk-25-jre tailscale openvpn strongswan-charon
} > /etc/bigly-versions
cat /etc/bigly-versions
