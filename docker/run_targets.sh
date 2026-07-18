#!/usr/bin/env bash
# Minimal, compose-free alternative to docker-compose.yml: start the paper's TLS
# server containers with plain `docker run`, one per image in a server list.
#
# This is the "just a script" version of the fleet runner - handy for a quick
# subset or when you don't want docker compose. It reproduces the exact
# brand-specific launch commands used in the experiments (see gen_compose.py for
# the authoritative mapping and provenance).
#
# Usage:
#   ./run_targets.sh up   [server_list] [base_port]   # start containers (default: servers_30.conf 44300)
#   ./run_targets.sh down [server_list]               # stop & remove the ones this script started
#   ./run_targets.sh ps                               # list running repro containers + host ports
#
# Containers are named repro_tls_<port> and are the ONLY ones this script ever
# removes, so it will not disturb any other Docker workload on the host.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CERTS="${HERE}/certificates"
CONTAINER_PORT=4433
NAME_PREFIX="repro_tls_"

brand_of() { sed -nE 's/.*_b_([a-z0-9]+)_c_.*/\1/p' <<<"$1"; }

# Brand -> launch command (must match gen_compose.py BRAND_COMMANDS).
launch_cmd() {
  case "$1" in
    openssl)   echo "openssl s_server -cert /certs/test_cert_C1-A.pem -key /certs/test_key_C1-A.pem -WWW" ;;
    gnutls)    echo "gnutls-serv --port=${CONTAINER_PORT} --x509certfile=/certs/test_cert_C1-A.pem --x509keyfile=/certs/test_key_C1-A.pem" ;;
    mbedtls)   echo "ssl_server2 crt_file=/certs/test_cert_C1-A.pem key_file=/certs/test_key_C1-A.pem ca_file=/certs/test_cert_CA0-A.pem" ;;
    nss)       printf 'selfserv -n %s -p %s -d /certs/my_certdb' "'127.0.0.1 - Trust Group A'" "${CONTAINER_PORT}" ;;
    botan)     echo "botan tls_server /certs/test_cert_C1-A.pem /certs/test_pks8_key_C1-A.pem --port=${CONTAINER_PORT}" ;;
    matrixssl) echo "./server -P ${CONTAINER_PORT} -c /certs/test_cert_C1-A.pem -k /certs/test_key_C1-A.pem -a /certs/test_cert_CA0-A.pem" ;;
    *) echo "UNKNOWN_BRAND" ;;
  esac
}

cmd_up() {
  local list="${1:-${HERE}/servers_30.conf}" base="${2:-44300}" i=0
  [[ -f "$list" ]] || { echo "server list not found: $list" >&2; exit 1; }
  while IFS= read -r image; do
    [[ -z "$image" || "$image" == \#* ]] && continue
    local brand cmd port name
    brand="$(brand_of "$image")"
    cmd="$(launch_cmd "$brand")"
    [[ "$cmd" == "UNKNOWN_BRAND" ]] && { echo "no command for brand '$brand' ($image)" >&2; exit 1; }
    port=$((base + i)); name="${NAME_PREFIX}${port}"; i=$((i + 1))
    docker rm -f "$name" >/dev/null 2>&1 || true
    # shellcheck disable=SC2086  # cmd is an intentional word-split argument list
    eval docker run -d --name "$name" \
      -p "${port}:${CONTAINER_PORT}" \
      -v "\"${CERTS}:/certs:ro\"" \
      --dns-opt timeout:1 --dns-opt attempts:1 \
      "$image" $cmd >/dev/null
    echo "  ${port} -> ${image##*/}"
  done < "$list"
  echo "started $i servers (host ports ${base}..$((base + i - 1)) -> ${CONTAINER_PORT})"
}

cmd_down() {
  local ids
  ids="$(docker ps -aq --filter "name=^${NAME_PREFIX}")"
  [[ -n "$ids" ]] && docker rm -f $ids >/dev/null && echo "removed $(wc -w <<<"$ids") repro containers" || echo "no repro containers running"
}

cmd_ps() { docker ps --filter "name=^${NAME_PREFIX}" --format '{{.Names}}\t{{.Ports}}\t{{.Image}}'; }

case "${1:-}" in
  up)   shift; cmd_up "$@" ;;
  down) shift; cmd_down "$@" ;;
  ps)   cmd_ps ;;
  *) grep -E '^#( |$)' "$0" | sed -E 's/^# ?//'; exit 1 ;;
esac
