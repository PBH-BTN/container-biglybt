#!/bin/bash
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive
# The disposable compiler stage does not use KDE's optional AppStream indexes.
rm -f /etc/apt/apt.conf.d/{50appstream,60icons}
apt-get update --error-on=any
apt-get install -y --no-install-recommends gcc libc6-dev linux-libc-dev make git gnupg
cd /tmp/build
fetch() { curl -fsSL --retry 5 --retry-all-errors --connect-timeout 20 "$1" -o "$2"; }
repo=https://github.com/WireGuard/wireguard-tools.git
for attempt in 1 2 3; do
    if git clone --quiet --no-checkout "$repo" source; then break; fi
    sleep "$attempt"
done
cd source
release=$(git tag --list | grep -E '^v[0-9]+[.][0-9]+[.][0-9]+$' | sort -V | tail -1)
fingerprint=AB9942E6D4A4CFC3412620A749FC7012A5DE03AE
fetch "https://keys.openpgp.org/vks/v1/by-fingerprint/$fingerprint" ../signing.asc ||
    fetch "https://keyserver.ubuntu.com/pks/lookup?op=get&search=0x$fingerprint" ../signing.asc
gpg --batch --import ../signing.asc
git verify-tag --raw "$release" 2> ../verification
grep -F "[GNUPG:] VALIDSIG $fingerprint " ../verification
git checkout --quiet --detach "$release"
make -C src -j2
mkdir /out
install src/wg /out/wg
install src/wg-quick/linux.bash /out/wg-quick
/out/wg --version
