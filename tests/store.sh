#!/bin/bash
# Fully offline Flatpak fixture. Exercise a real app, runtime and exported launcher.
set -euo pipefail
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
cd "$tmp"
arch=$(flatpak --default-arch)
app=org.example.BiglyStoreTest
runtime=org.example.BiglyRuntime
mkdir -p app/{files/bin,export/share/applications} runtime/files/{bin,lib,etc}
printf '[Runtime]\nname=%s\nruntime=%s/%s/stable\nsdk=%s/%s/stable\n' \
    "$runtime" "$runtime" "$arch" "$runtime" "$arch" > runtime/metadata
printf '[Application]\nname=%s\nruntime=%s/%s/stable\nsdk=%s/%s/stable\ncommand=check\n' \
    "$app" "$runtime" "$arch" "$runtime" "$arch" > app/metadata
cp /proot-apps/jq app/files/bin/check
printf '[Desktop Entry]\nType=Application\nName=Bigly Store Test\nExec=check\n' > "app/export/share/applications/$app.desktop"
flatpak build-export --runtime --files=files repo runtime stable
flatpak build-export repo app stable
flatpak build-bundle --runtime repo runtime.flatpak "$runtime" stable
flatpak build-bundle repo app.flatpak "$app" stable
flatpak install --user -y --bundle --no-deps --no-related runtime.flatpak
flatpak install --user -y --bundle --no-deps --no-related app.flatpak
flatpak list --user --app --columns=application | grep -Fx "$app"
test -s "$HOME/.local/share/flatpak/exports/share/applications/$app.desktop"
