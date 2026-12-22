#!/bin/bash
set -eu
chmod 1777 /tmp
mkdir -p /tmp/.X11-unix /vpn /downloads
chmod 1777 /tmp/.X11-unix
chmod 755 /usr/local/bin/{boot,healthcheck} /usr/local/lib/bigly/{start,seed-webui.py} /opt/biglybt/biglybt

cd /etc/s6-overlay/s6-rc.d
if [[ $DESKTOP == headless ]]; then
    rm -rf init-user-apps /usr/local/lib/bigly/flatpak-bwrap /usr/local/lib/bigly/user-apps \
        /usr/share/applications/container-biglybt.desktop
    services=(svc-xvfb svc-wm svc-biglybt svc-tailscale svc-vpn)
else
    rm -rf svc-xvfb svc-wm
    # Create a first-run template without contacting Flathub or exporting user secrets.
    mkdir -p /opt/store
    XDG_DATA_HOME=/opt/store flatpak remote-add --user --from flathub /usr/share/flathub.flatpakrepo
    grep -qx 'gpg-verify=true' /opt/store/flatpak/repo/config
    # Flatpak creates its own 0700 directories. This image template contains public keys only.
    chmod -R a+rX /opt/store
    chmod 755 /usr/local/lib/bigly/flatpak-bwrap
    s6-setuidgid abc test -r /opt/store/flatpak/repo/flathub.trustedkeys.gpg
    if [[ $DESKTOP == xfce ]]; then
        cd /usr/share/glib-2.0/schemas
        printf '[org.gnome.software]\ninstall-bundles-system-wide=false\n' > 99-bigly.gschema.override
        glib-compile-schemas .
    else
        # Selkies has a private desktop bus with no privileged PackageKit daemon.
        # Loading that backend makes Discover display an update error on every start.
        for plugin in /usr/lib/*/qt6/plugins/discover/packagekit-backend.so; do
            [[ -f "$plugin" ]] || continue
            dpkg-divert --local --rename --add --divert /opt/store/packagekit-backend.so "$plugin"
        done
        test -f /usr/lib/*/qt6/plugins/discover/flatpak-backend.so
    fi
    cd /etc/s6-overlay/s6-rc.d
    mkdir -p init-user-apps/dependencies.d
    touch init-user-apps/dependencies.d/init-config-end init-services/dependencies.d/init-user-apps
    echo oneshot > init-user-apps/type
    echo /etc/s6-overlay/s6-rc.d/init-user-apps/run > init-user-apps/up
    chmod 755 init-user-apps/run /usr/local/lib/bigly/user-apps
    services=(svc-biglybt svc-tailscale svc-vpn)
fi

for service in "${services[@]}"; do
    mkdir -p "$service/dependencies.d"
    touch "$service/dependencies.d/init-services" "user/contents.d/$service"
    echo longrun > "$service/type"
    chmod 755 "$service/run"
done
echo 25000 > svc-biglybt/timeout-kill

{
    echo "BiglyBT $(cat /opt/biglybt/.image-version)"
    basename /opt/biglybt/plugins/qbtwebui/qbtwebui_*.jar .jar
    if [[ $DESKTOP == headless ]]; then
        dpkg-query -W xvfb openbox
    else
        selkies --version
    fi
    wg --version
    if [[ $DESKTOP == headless ]]; then
        dpkg-query -W openjdk-25-jre tailscale openvpn strongswan-charon
    else
        dpkg-query -W openjdk-25-jre tailscale openvpn strongswan-charon flatpak
    fi
} > /etc/bigly-versions
cat /etc/bigly-versions
