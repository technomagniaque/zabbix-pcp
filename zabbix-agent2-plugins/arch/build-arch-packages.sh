#!/usr/bin/env bash
# Build Arch Linux .pkg.tar.zst packages for Zabbix Agent 2 plugins inside a
# dedicated Arch container (never on the host system).
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$HERE/../.." && pwd)"
DIST_DIR="$HERE/dist"
IMAGE_NAME="${ARCH_BUILDER_IMAGE:-apart-lab-arch-makepkg:latest}"

if command -v podman >/dev/null 2>&1; then
  RUNTIME="podman"
elif command -v docker >/dev/null 2>&1; then
  RUNTIME="docker"
else
  echo "ERROR: neither podman nor docker found." >&2
  exit 1
fi

mkdir -p "$DIST_DIR"
# Copie Git nue temporaire du dépôt : apart-lab est souvent un sous-module de pve (son .git renvoie vers
# pve/.git/modules/apart-lab, avec un core.worktree relatif inutilisable dans le conteneur).
CLONE_TMP="$(mktemp -d)"
trap 'rm -rf "$CLONE_TMP"' EXIT
git clone --quiet --bare "$REPO_ROOT" "$CLONE_TMP/apart-lab.git"
GIT_DIR_REEL="$CLONE_TMP/apart-lab.git"

echo "=== [1/2] Building Arch builder image ($IMAGE_NAME) via $RUNTIME ==="
"$RUNTIME" build -t "$IMAGE_NAME" -f "$HERE/Containerfile" "$HERE"

for pkg in zabbix-agent2-plugin-linux-telemetry zabbix-agent2-plugin-pcp; do
  echo "=== [2/2] Building $pkg inside container ==="
  "$RUNTIME" run --rm \
    -e APART_LAB_GIT_URL=file:///src.git \
    -v "$GIT_DIR_REEL:/src.git:ro" \
    -v "$REPO_ROOT:/src:ro" \
    -v "$DIST_DIR:/out:rw" \
    "$IMAGE_NAME" \
    bash -ceu "
      git config --global --add safe.directory /src
      git config --global --add safe.directory /src.git
      work=\$(mktemp -d)
      trap 'rm -rf \"\$work\"' EXIT
      cp -a /src/zabbix-agent2-plugins/arch/$pkg/. \"\$work/\"
      cd \"\$work\"
      PKGDEST=/out makepkg -f -s --noconfirm
    "
done

echo "=== Built packages in $DIST_DIR ==="
ls -lh "$DIST_DIR"/*.pkg.tar.zst
sha256sum "$DIST_DIR"/*.pkg.tar.zst
