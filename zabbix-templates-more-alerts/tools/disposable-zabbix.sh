#!/usr/bin/env bash
# Disposable Zabbix server for the live tests. Its containers share a network that only has a
# loopback interface: nothing is reachable from outside and nothing can be sent outside.
#   disposable-zabbix.sh up               start PostgreSQL, the server and the web interface
#   disposable-zabbix.sh run COMMAND ...  run a host command inside that network (API: http://127.0.0.1:8080)
#   disposable-zabbix.sh down             stop them; they are created with --rm and keep nothing
# Requires rootless podman. Environment: ZBX_TAG (default alpine-8.0-latest).
# SPDX-License-Identifier: MIT
set -euo pipefail
ZBX_TAG="${ZBX_TAG:-alpine-8.0-latest}"
POD=zbx-live
DB=(-e POSTGRES_USER=zabbix -e POSTGRES_PASSWORD=disposable -e POSTGRES_DB=zabbix)
inside() {
  local pid
  pid=$(podman inspect -f '{{.State.Pid}}' "$POD-db")
  podman unshare nsenter -t "$pid" -n "$@"
}
case "${1:-}" in
  up)
    podman pod create --name "$POD" --network none --exit-policy stop >/dev/null
    podman run -d --rm --pod "$POD" --name "$POD-db" --memory 1g "${DB[@]}" docker.io/library/postgres:17-alpine >/dev/null
    podman run -d --rm --pod "$POD" --name "$POD-server" --memory 1g "${DB[@]}" -e DB_SERVER_HOST=127.0.0.1 \
      -e ZBX_CACHEUPDATEFREQUENCY=5 -e ZBX_VALUECACHESIZE=64M -e ZBX_CACHESIZE=64M "docker.io/zabbix/zabbix-server-pgsql:$ZBX_TAG" >/dev/null
    podman run -d --rm --pod "$POD" --name "$POD-web" --memory 512m "${DB[@]}" -e DB_SERVER_HOST=127.0.0.1 \
      -e ZBX_SERVER_HOST=127.0.0.1 -e PHP_TZ=UTC "docker.io/zabbix/zabbix-web-nginx-pgsql:$ZBX_TAG" >/dev/null
    for _ in $(seq 60); do
      if inside curl -fsS -m 5 -H 'Content-Type: application/json-rpc' http://127.0.0.1:8080/api_jsonrpc.php \
        -d '{"jsonrpc":"2.0","method":"apiinfo.version","params":{},"id":1}' 2>/dev/null | grep '"result"'; then exit 0; fi
      sleep 3
    done
    echo "Zabbix did not answer within 3 minutes" >&2; exit 1 ;;
  run) shift; inside "$@" ;;
  down) podman pod stop -t 5 "$POD" >/dev/null && podman pod rm "$POD" >/dev/null ;;
  *) echo "usage: $0 up | run COMMAND ... | down" >&2; exit 2 ;;
esac
