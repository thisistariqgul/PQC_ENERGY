#!/usr/bin/env bash
# Run the full PQC benchmark on Jetson Nano after OpenSSL 3.5 is installed.
# Usage:
#   chmod +x run_on_jetson.sh
#   ./run_on_jetson.sh smoke
#   ./run_on_jetson.sh full

set -euo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT"

if [[ -f "${HOME}/openssl35_env.sh" ]]; then
  # shellcheck disable=SC1090
  . "${HOME}/openssl35_env.sh"
fi

if [[ -x /usr/local/ssl/bin/openssl ]]; then
  export PATH="/usr/local/ssl/bin:${PATH}"
  export LD_LIBRARY_PATH="/usr/local/ssl/lib:/usr/local/ssl/lib64:${LD_LIBRARY_PATH:-}"
fi

echo "openssl binary: $(command -v openssl)"
openssl version

if ! openssl version | grep -Eq 'OpenSSL (3\.[5-9]|[4-9]\.)'; then
  echo "ERROR: OpenSSL 3.5+ is required. Run ./install_openssl_35_jetson.sh first."
  exit 1
fi

if ! openssl list -public-key-algorithms 2>/dev/null | grep -q 'ML-KEM'; then
  echo "ERROR: OpenSSL has no ML-KEM support. Rebuild with ./install_openssl_35_jetson.sh"
  exit 1
fi

MODE="${1:-full}"
case "$MODE" in
  smoke)
    python3 pqc_full_benchmark.py --smoke --out pqc_smoke_jetson.csv
    ;;
  full)
    python3 pqc_full_benchmark.py --out pqc_results_jetson.csv
    ;;
  *)
    echo "Usage: $0 smoke|full"
    exit 1
    ;;
esac
