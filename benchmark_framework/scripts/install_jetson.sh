#!/usr/bin/env bash
# Install / verify environment on NVIDIA Jetson Nano
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
echo "=== Jetson Nano setup ==="
echo "CRITICAL: JetPack system OpenSSL is often 1.1.1 — PQC requires OpenSSL 3.5+."

chmod +x "$ROOT/install_openssl_35_jetson.sh" "$ROOT/run_on_jetson.sh" || true

if [[ -f "${HOME}/openssl35_env.sh" ]]; then
  # shellcheck disable=SC1090
  . "${HOME}/openssl35_env.sh"
fi
if [[ -x /usr/local/ssl/bin/openssl ]]; then
  export PATH="/usr/local/ssl/bin:${PATH}"
  export LD_LIBRARY_PATH="/usr/local/ssl/lib:/usr/local/ssl/lib64:${LD_LIBRARY_PATH:-}"
fi

if openssl version | grep -Eq 'OpenSSL (3\.[5-9]|[4-9]\.)'; then
  echo "OpenSSL OK: $(openssl version)"
else
  echo "OpenSSL too old: $(openssl version)"
  echo "Run:  $ROOT/install_openssl_35_jetson.sh"
  exit 1
fi

python3 "$ROOT/benchmark_framework/scripts/check_environment.py"
echo "Run: $ROOT/run_on_jetson.sh smoke"
echo "Then: $ROOT/run_on_jetson.sh full"
