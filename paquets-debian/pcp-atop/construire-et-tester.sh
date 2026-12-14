#!/usr/bin/env bash
# Construit le paquet pcp-atop dans un conteneur Debian 13 jetable (rien n'est installé sur l'hôte),
# le vérifie avec lintian, puis l'installe dans un second conteneur propre et teste atop/atopsar.
# Résultat : ../pcp-atop_<version>_all.deb à côté de ce dossier.
set -euo pipefail
ICI="$(cd "$(dirname "$0")" && pwd)"
SORTIE="$(dirname "$ICI")"
MOTEUR="${MOTEUR:-$(command -v podman || command -v docker)}"
IMAGE="${IMAGE:-docker.io/library/debian:trixie}"
# Conteneur rootless dans un LXC sans /dev/net/tun : réseau de l'hôte (RESEAU="" pour le réseau par défaut)
RESEAU="${RESEAU---network=host}"

"$MOTEUR" run --rm $RESEAU -v "$ICI":/src:ro -v "$SORTIE":/out "$IMAGE" bash -euc '
  export DEBIAN_FRONTEND=noninteractive
  # Paquet « all » sans rien à compiler : debhelper suffit, pas de build-essential (dpkg-buildpackage -d)
  apt-get update -qq && apt-get install -y -qq --no-install-recommends debhelper lintian >/dev/null
  cp -r /src /tmp/pcp-atop && cd /tmp/pcp-atop
  dpkg-buildpackage -b -us -uc -d >/dev/null
  cd /tmp && lintian --fail-on error,warning ./pcp-atop_*_all.deb
  echo "LINTIAN OK"
  cp /tmp/pcp-atop_*_all.deb /out/'

DEB="$(ls -t "$SORTIE"/pcp-atop_*_all.deb | head -1)"
echo "Paquet : $DEB"
"$MOTEUR" run --rm $RESEAU -v "$DEB":/p.deb:ro "$IMAGE" bash -euc '
  export DEBIAN_FRONTEND=noninteractive
  apt-get update -qq && apt-get install -y -qq /p.deb >/dev/null
  for c in atop atopsar pcp-atop pcp-atopsar; do printf "%-12s -> %s\n" "$c" "$(readlink -f "$(command -v $c)")"; done
  for m in atop atopsar pcp-atop pcp-atopsar; do test -e "$(readlink -f /usr/share/man/man1/$m.1.gz)" && echo "man $m : OK"; done
  # pmcd ne démarre pas seul dans un conteneur sans systemd : on le lance à la main pour le test
  /etc/init.d/pmcd start >/dev/null 2>&1 || /usr/lib/pcp/bin/pmcd
  sleep 3
  atopsar 1 2 | tail -5
  echo "TEST atopsar OK"
  script -qec "atop 1 2" /dev/null </dev/null | tail -3 >/dev/null && echo "TEST atop OK"'
