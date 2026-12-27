#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")"
umask 077
"${PYTHON:-python3}" -m venv .venv
.venv/bin/python -m pip install --no-index --find-links vendor -r requirements.txt
chmod +x nats-server start.sh
