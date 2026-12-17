#!/usr/bin/env bash
# Install OpenSSL 3.5+ on NVIDIA Jetson Nano WITHOUT replacing system OpenSSL.
# JetPack usually ships OpenSSL 1.1.1, which cannot run ML-KEM / ML-DSA / SLH-DSA.
#
# Usage (on the Jetson):
#   chmod +x install_openssl_35_jetson.sh
#   ./install_openssl_35_jetson.sh
#
# After install, open a NEW terminal, or run:
#   source ~/openssl35_env.sh
#   openssl version

set -euo pipefail

VERSION="${OPENSSL_VERSION:-3.5.0}"
PREFIX="${OPENSSL_PREFIX:-/usr/local/ssl}"
WORKDIR="${TMPDIR:-/tmp}/openssl-build"
JOBS="${MAKE_JOBS:-2}"   # Nano RAM is small; raise only if the board has free memory

echo "=== Jetson Nano: install OpenSSL ${VERSION} to ${PREFIX} ==="
echo "System openssl: $(openssl version 2>/dev/null || echo 'not found')"
echo "Using make -j${JOBS} (override with MAKE_JOBS=1 if the Nano runs out of RAM)"

sudo apt-get update
sudo apt-get install -y build-essential wget curl perl zlib1g-dev ca-certificates

mkdir -p "$WORKDIR"
cd "$WORKDIR"

TARBALL="openssl-${VERSION}.tar.gz"
URL="https://www.openssl.org/source/${TARBALL}"

if [[ ! -f "$TARBALL" ]]; then
  if command -v wget >/dev/null 2>&1; then
    wget -O "$TARBALL" "$URL"
  else
    curl -L -o "$TARBALL" "$URL"
  fi
fi

rm -rf "openssl-${VERSION}"
tar -xzf "$TARBALL"
cd "openssl-${VERSION}"

# shared libs so python/other tools can load this OpenSSL if needed
./config --prefix="$PREFIX" --openssldir="$PREFIX" shared zlib
make -j"$JOBS"
sudo make install
sudo ldconfig || true

ENV_FILE="${HOME}/openssl35_env.sh"
cat > "$ENV_FILE" <<EOF
# Sourced by Jetson PQC benchmark. Do not replace /usr/bin/openssl.
export PATH=${PREFIX}/bin:\$PATH
export LD_LIBRARY_PATH=${PREFIX}/lib:${PREFIX}/lib64:\$LD_LIBRARY_PATH
EOF

# Persist for future logins
if ! grep -q "openssl35_env.sh" "${HOME}/.bashrc" 2>/dev/null; then
  echo "" >> "${HOME}/.bashrc"
  echo "# OpenSSL 3.5 for PQC benchmarks" >> "${HOME}/.bashrc"
  echo "[ -f \"\$HOME/openssl35_env.sh\" ] && . \"\$HOME/openssl35_env.sh\"" >> "${HOME}/.bashrc"
fi

# Activate in this session
# shellcheck disable=SC1090
. "$ENV_FILE"
hash -r

echo
echo "Installed openssl: $(command -v openssl)"
openssl version

echo
echo "=== PQC algorithm check ==="
if openssl list -public-key-algorithms 2>/dev/null | grep -Eq 'ML-KEM|ML-DSA|SLH-DSA'; then
  openssl list -public-key-algorithms | grep -E 'ML-KEM|ML-DSA|SLH-DSA' || true
  echo "PQC algorithms: OK"
else
  echo "FAIL: this OpenSSL build does not list ML-KEM / ML-DSA / SLH-DSA"
  exit 1
fi

echo
echo "Open a new terminal, or run:  source ~/openssl35_env.sh"
echo "Then from the repo folder:"
echo "  python3 pqc_full_benchmark.py --smoke --out pqc_smoke_jetson.csv"
echo "  python3 pqc_full_benchmark.py --out pqc_results_jetson.csv"
