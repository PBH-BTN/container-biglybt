#!/bin/bash
set -euo pipefail
image=${1:?pass the image name}
name="bigly-smoke-$$"
volume="$name-config"
cleanup() {
    if [[ $? -ne 0 ]]; then docker logs --tail 150 "$name" || true; fi
    docker rm -fv "$name" >/dev/null 2>&1 || true
    docker volume rm "$volume" >/dev/null 2>&1 || true
}
trap cleanup EXIT
start() {
    docker run -d --name "$name" --shm-size 1g --cap-add NET_ADMIN \
        --security-opt no-new-privileges -e KILL_SWITCH=true \
        -e PASSWORD=smoke-check -v "$volume:/config" "$image"
}
inside() { docker exec "$name" "$@"; }
wait_ready() {
    for _ in {1..75}; do
        if inside /usr/local/bin/healthcheck >/dev/null 2>&1 &&
           inside s6-setuidgid abc env DISPLAY=:1 XAUTHORITY=/config/.XDG/Xauthority \
             xwininfo -root -tree 2>/dev/null | grep '"BiglyBT" "BiglyBT"' >/dev/null; then
            return
        fi
        sleep 2
    done
    echo "Desktop or BiglyBT failed to start" >&2
    return 1
}
start
wait_ready
inside cat /etc/bigly-versions
inside bash -ec 'java -version 2>&1 | grep -F "version \"25"
    iptables -S OUTPUT | grep "^-P OUTPUT DROP"
    ip6tables -S OUTPUT | grep "^-P OUTPUT DROP"
    iptables -t raw -C OUTPUT -d 127.0.0.11 -j DROP
    test -x /config/biglybt/biglybt
    test -d /config/biglybt/plugins/azupdater
    test -d /config/.biglybt
    s6-setuidgid abc touch /config/biglybt/plugins/persistence-check /config/.biglybt/persistence-check'
if inside curl --noproxy '*' -ksS --connect-timeout 3 https://1.1.1.1/ -o /dev/null; then
    echo "Direct network leak" >&2
    exit 1
fi
old=$(inside pgrep -of '[c]om.biglybt.ui.Main')
inside kill -KILL "$old"
sleep 3
wait_ready
test "$(inside pgrep -of '[c]om.biglybt.ui.Main')" != "$old"
docker stop -t 35 "$name"
docker rm -v "$name"
start
wait_ready
inside test -f /config/biglybt/plugins/persistence-check
inside test -f /config/.biglybt/persistence-check
echo "Smoke tests passed"
