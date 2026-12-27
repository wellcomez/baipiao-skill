#!/usr/bin/env bash
# Foreground supervisor for one private NATS and HTTP instance.
set -euo pipefail
cd "$(dirname "$0")"
umask 077
host="${AC_BIND:-127.0.0.1}"
server="${NATS_BIN:-./nats-server}"
py="${PYTHON:-.venv/bin/python}"
"$py" -c 'import nats'
"$server" -t -c nats.conf
broker=''
http=''
web=''
cleanup() {
  if [[ -n "$web" ]]; then kill "$web" 2>/dev/null || true; fi
  if [[ -n "$http" ]]; then kill "$http" 2>/dev/null || true; fi
  if [[ -n "$broker" ]]; then kill "$broker" 2>/dev/null || true; fi
  wait || true
}
trap cleanup EXIT
trap 'exit 130' INT TERM
"$server" -c nats.conf -a "$host" &
broker=$!
"$py" fileserver.py --bind "$host" --root files &
http=$!
sleep 1
kill -0 "$broker" "$http"
AC_NATS="nats://$host:4222" "$py" comm.py init
if [[ "${AC_WEB:-1}" != 0 ]]; then
  AC_NATS="nats://$host:4222" AC_FILES="http://$host:8787" "$py" webserver.py &
  web=$!
fi
echo "Agent Comm v3.1 ready on $host (4222, 8787)"
while kill -0 "$broker" 2>/dev/null && kill -0 "$http" 2>/dev/null; do
  if [[ -n "$web" ]] && ! kill -0 "$web" 2>/dev/null; then
    echo "Web console stopped. Check AC_WEB_PORT and webserver.py logs. Messaging services remain available." >&2
    web=""
  fi
  sleep 2
done
exit 1
