ARG DESKTOP=xfce
FROM lscr.io/linuxserver/webtop:ubuntu-xfce AS base-xfce
FROM lscr.io/linuxserver/webtop:ubuntu-kde AS base-kde
FROM lscr.io/linuxserver/baseimage-ubuntu:noble AS base-headless

FROM base-${DESKTOP} AS desktop
ARG DESKTOP
ENV DESKTOP="${DESKTOP}" \
    TITLE="BiglyBT • Ubuntu ${DESKTOP}" \
    SELKIES_WAYLAND=false PIXELFLUX_WAYLAND=false \
    START_DOCKER=false DISABLE_SUDO=true \
    KILL_SWITCH=false ENABLE_TAILSCALE=false
COPY build/packages.sh /tmp/build/
RUN bash /tmp/build/packages.sh

FROM desktop AS wireguard
COPY build/wireguard.sh /tmp/build/
RUN bash /tmp/build/wireguard.sh

FROM desktop AS apps
COPY build/download.py /tmp/build/
RUN cd /tmp/build && /usr/bin/python3 download.py

FROM desktop AS final
ENV HOME=/config FLATPAK_BWRAP=/usr/local/lib/bigly/flatpak-bwrap
LABEL org.opencontainers.image.source="https://github.com/Ghost-chu/container-biglybt"
LABEL org.opencontainers.image.title="BiglyBT" \
      org.opencontainers.image.description="BiglyBT with Java 25, Ubuntu LTS, Selkies desktop or headless Xvfb, and optional VPN lockdown"
COPY --from=wireguard /out/ /usr/local/bin/
COPY --from=apps /opt/biglybt/ /opt/biglybt/
COPY root/ /
RUN --network=none bash /tmp/build/setup.sh && rm -rf /tmp/build
EXPOSE 3001 18080
VOLUME ["/config", "/downloads"]
ENTRYPOINT ["/usr/local/bin/boot"]
HEALTHCHECK --start-period=100s --interval=30s --timeout=8s --retries=3 CMD ["/usr/local/bin/healthcheck"]
