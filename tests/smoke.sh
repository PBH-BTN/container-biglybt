#!/bin/bash
set -euo pipefail
image=${1:?pass the image name}
cd "$(dirname "$0")/.."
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
        --security-opt no-new-privileges --security-opt seccomp=flatpak-seccomp.json \
        -e KILL_SWITCH=true "$@" -v "$volume:/config" "$image"
}
inside() { docker exec "$name" "$@"; }
desktop() {
    inside s6-setuidgid abc env XDG_RUNTIME_DIR=/config/.XDG \
        DBUS_SYSTEM_BUS_ADDRESS=unix:path=/config/.XDG/dbus-system-bus \
        DBUS_SESSION_BUS_ADDRESS=unix:path=/config/.XDG/bus "$@"
}
check_login() {
    local endpoint
    for endpoint in http://127.0.0.1:3000/ https://127.0.0.1:3001/; do
        test "$(inside curl -ksS --max-time 5 -o /dev/null -w '%{http_code}' "$endpoint")" = 401
        test "$(inside curl -ksS --max-time 5 -o /dev/null -w '%{http_code}' \
            -u "$2" "$endpoint")" = 401
        test "$(inside curl -ksS --max-time 5 -o /dev/null -w '%{http_code}' \
            -u "$1" "$endpoint")" = 200
    done
}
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
rc=0
message=$(timeout 30 docker run --rm --name "$name" "$image" 2>&1) || rc=$?
test "$rc" = 64
grep -F 'Set SELKIES_BASIC_AUTH_PASSWORD' <<< "$message"
start -e CUSTOM_USER=first -e PASSWORD=smoke-check
wait_ready
check_login first:smoke-check first:wrong
desktop bash -ec 'test -s /config/biglybt/plugins/qbtwebui/qbtwebui_*.jar'
inside curl -fsS --noproxy '*' --retry 15 --retry-connrefused --retry-delay 1 \
    --max-time 5 http://127.0.0.1:18080/ -o /dev/null
desktop bash -ec '
    test "$HOME" = /config
    test "$(getent passwd abc | cut -d: -f6)" = "$HOME"
    test -w "$HOME/.cache"
    flatpak list --columns=application
    flatpak remotes --user --columns=name | grep -Fx flathub
    command -v plasma-discover || command -v gnome-software
    mkdir -p "$HOME"/{Documents,.var/app/org.example.BiglyStoreTest,proot-apps/ghcr.io_linuxserver_proot-apps_smoke}
    echo retained > "$HOME/Documents/persist"
    touch "$HOME/.var/app/org.example.BiglyStoreTest/settings"
    touch "$HOME/proot-apps/ghcr.io_linuxserver_proot-apps_smoke/SHALAYER"
    touch "$HOME/.local/share/applications/smoke.desktop"'
docker cp tests/store.sh "$name:/tmp/store.sh"
desktop bash /tmp/store.sh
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
start -e SELKIES_BASIC_AUTH_USER=second -e SELKIES_BASIC_AUTH_PASSWORD=changed-check
wait_ready
check_login second:changed-check first:smoke-check
desktop bash -ec '
    test "$(cat "$HOME/Documents/persist")" = retained
    test -f "$HOME/.local/share/applications/smoke.desktop"
    test -f "$HOME/proot-apps/ghcr.io_linuxserver_proot-apps_smoke/SHALAYER"
    test -f "$HOME/.var/app/org.example.BiglyStoreTest/settings"
    flatpak list --app --columns=application | grep -Fx org.example.BiglyStoreTest
    test -s "$HOME/.local/share/flatpak/exports/share/applications/org.example.BiglyStoreTest.desktop"
    if "$FLATPAK_BWRAP" --unshare-user --disable-userns --ro-bind / / /bin/true; then
        flatpak run --user org.example.BiglyStoreTest --version | grep "^jq-"
    else
        echo "::warning::Runner policy blocks nested user namespaces. Verified installation and persistence only."
    fi'
inside test -f /config/biglybt/plugins/persistence-check
inside test -f /config/.biglybt/persistence-check
echo "Smoke tests passed"
