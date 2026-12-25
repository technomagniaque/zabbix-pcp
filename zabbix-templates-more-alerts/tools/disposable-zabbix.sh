#!/usr/bin/env bash
# Disposable Zabbix server for the live tests. Its containers share a network that only has a
# loopback interface: nothing is reachable from outside and nothing can be sent outside.
#   disposable-zabbix.sh up               start PostgreSQL, the server and the web interface
#   disposable-zabbix.sh run COMMAND ...  run a host command inside that network (API: http://127.0.0.1:8080)
#   disposable-zabbix.sh down             stop them; they are created with --rm and keep nothing
# Environment:
#   ENGINE     podman (default, rootless) or docker. The docker daemon runs as root, so an ordinary user cannot enter the network
#              of a container: with docker, "run" starts COMMAND in a container of RUN_IMAGE, which sees this repository only.
#   RUN_IMAGE  docker only: image with python3, PyYAML and curl (default zbx-live-tools), made once with:
#                printf 'FROM debian:13\nRUN apt-get update && apt-get install -y python3-yaml curl git nodejs php-cli php-xml php-mbstring\n' | docker build -t zbx-live-tools -
#   ZBX_TAG    tag of the Zabbix images (default alpine-8.0-latest)
#   ZBX_POD    name of the server (default zbx-live); another name starts a second one
# SPDX-License-Identifier: MIT
set -euo pipefail
ZBX_TAG="${ZBX_TAG:-alpine-8.0-latest}"
ENGINE="${ENGINE:-podman}"
RUN_IMAGE="${RUN_IMAGE:-zbx-live-tools}"
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
POD="${ZBX_POD:-zbx-live}"  # another name starts a second server
case "$ENGINE" in podman | docker) ;; *) echo "ENGINE must be podman or docker" >&2; exit 2 ;; esac
DB=(-e POSTGRES_USER=zabbix -e POSTGRES_PASSWORD=disposable -e POSTGRES_DB=zabbix)
inside() {
  if [ "$ENGINE" = docker ]; then
    docker run --rm --network "container:$POD-db" --user "$(id -u):$(id -g)" -e HOME=/tmp -v "$REPO:$REPO" -w "$PWD" "$RUN_IMAGE" "$@"
    return
  fi
  local pid
  pid=$(podman inspect -f '{{.State.Pid}}' "$POD-db")
  podman unshare nsenter -t "$pid" -n "$@"
}
case "${1:-}" in
  up)
    if [ "$ENGINE" = docker ]; then
      net_db=(--network none) net=(--network "container:$POD-db")
    else
      podman pod create --name "$POD" --network none --exit-policy stop >/dev/null
      net_db=(--pod "$POD") net=(--pod "$POD")
    fi
    "$ENGINE" run -d --rm "${net_db[@]}" --name "$POD-db" --memory 1g "${DB[@]}" docker.io/library/postgres:17-alpine >/dev/null
    "$ENGINE" run -d --rm "${net[@]}" --name "$POD-server" --memory 1g "${DB[@]}" -e DB_SERVER_HOST=127.0.0.1 \
      -e ZBX_CACHEUPDATEFREQUENCY=5 -e ZBX_VALUECACHESIZE=64M -e ZBX_CACHESIZE=64M -e ZBX_TRENDCACHESIZE=32M "docker.io/zabbix/zabbix-server-pgsql:$ZBX_TAG" >/dev/null
    "$ENGINE" run -d --rm "${net[@]}" --name "$POD-web" --memory 512m "${DB[@]}" -e DB_SERVER_HOST=127.0.0.1 \
      -e ZBX_SERVER_HOST=127.0.0.1 -e PHP_TZ=UTC "docker.io/zabbix/zabbix-web-nginx-pgsql:$ZBX_TAG" >/dev/null
    for _ in $(seq 60); do
      if inside curl -fsS -m 5 -H 'Content-Type: application/json-rpc' http://127.0.0.1:8080/api_jsonrpc.php \
        -d '{"jsonrpc":"2.0","method":"apiinfo.version","params":{},"id":1}' 2>/dev/null | grep '"result"'; then exit 0; fi
      sleep 3
    done
    echo "Zabbix did not answer within 3 minutes" >&2; exit 1 ;;
  run) shift; inside "$@" ;;
  down)
    if [ "$ENGINE" = docker ]; then docker stop -t 5 "$POD-web" "$POD-server" "$POD-db" >/dev/null; exit; fi
    podman pod stop -t 5 "$POD" >/dev/null && podman pod rm "$POD" >/dev/null ;;
  *) echo "usage: $0 up | run COMMAND ... | down" >&2; exit 2 ;;
esac
