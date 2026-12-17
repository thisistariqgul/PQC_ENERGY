#!/usr/bin/env bash
# Keep existing software. If OpenSSL 3.5 is missing, install it side-by-side,
# then run pqc_full_benchmark.py.
#
#   chmod +x run_pqc_benchmark.sh
#   ./run_pqc_benchmark.sh --smoke --out smoke.csv
#   ./run_pqc_benchmark.sh --out results.csv

set -euo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT"

PREFIX="${OPENSSL_PREFIX:-/usr/local/ssl}"
if [[ -x "${PREFIX}/bin/openssl" ]]; then
  export PATH="${PREFIX}/bin:${PATH}"
  export LD_LIBRARY_PATH="${PREFIX}/lib:${PREFIX}/lib64:${LD_LIBRARY_PATH:-}"
fi
if [[ -f "${HOME}/openssl35_env.sh" ]]; then
  # shellcheck disable=SC1090
  . "${HOME}/openssl35_env.sh"
fi

need_install=1
for bin in "${PREFIX}/bin/openssl" "$(command -v openssl || true)"; do
  [[ -n "$bin" && -x "$bin" ]] || continue
  if "$bin" version 2>/dev/null | grep -Eq 'OpenSSL (3\.[5-9]|[4-9]\.)'; then
    need_install=0
    break
  fi
done

if [[ "$need_install" -eq 1 ]]; then
  echo "OpenSSL 3.5+ not found. Installing side-by-side (system OpenSSL stays)."
  chmod +x "$ROOT/install_openssl_35.sh"
  "$ROOT/install_openssl_35.sh"
  export PATH="${PREFIX}/bin:${PATH}"
  export LD_LIBRARY_PATH="${PREFIX}/lib:${PREFIX}/lib64:${LD_LIBRARY_PATH:-}"
fi

exec python3 "$ROOT/pqc_full_benchmark.py" "$@"
