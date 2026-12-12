#!/bin/bash
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive
# The disposable compiler stage does not use KDE's optional AppStream indexes.
rm -f /etc/apt/apt.conf.d/{50appstream,60icons}
apt-get update --error-on=any
apt-get install -y --no-install-recommends gcc libc6-dev linux-libc-dev make xz-utils gnupg
cd /tmp/build
fetch() { curl -fsSL --retry 5 --retry-all-errors --connect-timeout 20 "$1" -o "$2"; }
repo=https://git.zx2c4.com/wireguard-tools
fetch "$repo/" index.html
release=$(grep -Eo 'wireguard-tools-[0-9]+[.][0-9]+[.][0-9]+\.tar\.xz' index.html | sort -Vu | tail -1)
fetch "$repo/snapshot/$release" wg.tar.xz
fetch "$repo/snapshot/${release%.xz}.asc" wg.tar.asc
fingerprint=AB9942E6D4A4CFC3412620A749FC7012A5DE03AE
fetch "https://keys.openpgp.org/vks/v1/by-fingerprint/$fingerprint" signing.asc
gpg --batch --import signing.asc
gpg --export "$fingerprint" > keyring.gpg
xz -d wg.tar.xz
gpgv --keyring ./keyring.gpg wg.tar.asc wg.tar
tar -xf wg.tar
make -C wireguard-tools-*/src -j2
mkdir /out
install wireguard-tools-*/src/wg /out/wg
install wireguard-tools-*/src/wg-quick/linux.bash /out/wg-quick
/out/wg --version
