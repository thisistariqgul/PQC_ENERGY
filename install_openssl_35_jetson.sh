#!/usr/bin/env bash
# Wrapper: same side-by-side OpenSSL 3.5 install used on Pi 5 and Jetson Nano.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"
exec "$ROOT/install_openssl_35.sh"
