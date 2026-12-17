#!/usr/bin/env bash
# Install OpenSSL 3.5 side-by-side. Does NOT remove or replace the system OpenSSL
# (Pi 5 often has 3.0.x; Jetson Nano often has 1.1.1).
#
# Usage:
#   chmod +x install_openssl_35.sh
#   ./install_openssl_35.sh
#
# Then just run:
#   python3 pqc_full_benchmark.py --out results.csv

set -euo pipefail

VERSION="${OPENSSL_VERSION:-3.5.0}"
PREFIX="${OPENSSL_PREFIX:-/usr/local/ssl}"
WORKDIR="${TMPDIR:-/tmp}/openssl-build"
JOBS="${MAKE_JOBS:-}"

if [[ -z "$JOBS" ]]; then
  if [[ -r /proc/meminfo ]]; then
    mem_kb=$(awk '/MemTotal/ {print $2}' /proc/meminfo)
    if [[ "${mem_kb:-0}" -lt 2500000 ]]; then
      JOBS=1
    else
      JOBS=2
    fi
  else
    JOBS=2
  fi
fi

echo "=== Install OpenSSL ${VERSION} to ${PREFIX} (system OpenSSL is left installed) ==="
echo "Current PATH openssl: $(openssl version 2>/dev/null || echo 'not found')"
echo "make -j${JOBS}"

if [[ -x "${PREFIX}/bin/openssl" ]]; then
  existing="$("${PREFIX}/bin/openssl" version 2>/dev/null || true)"
  if echo "$existing" | grep -Eq 'OpenSSL (3\.[5-9]|[4-9]\.)'; then
    echo "Already installed: $existing"
    echo "Run: python3 pqc_full_benchmark.py --out results.csv"
    exit 0
  fi
fi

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

./config --prefix="$PREFIX" --openssldir="$PREFIX" shared zlib
make -j"$JOBS"
sudo make install

# Help the dynamic linker find the new libssl without replacing system libs
echo "${PREFIX}/lib" | sudo tee /etc/ld.so.conf.d/openssl-3.5.conf >/dev/null
if [[ -d "${PREFIX}/lib64" ]]; then
  echo "${PREFIX}/lib64" | sudo tee -a /etc/ld.so.conf.d/openssl-3.5.conf >/dev/null
fi
sudo ldconfig || true

ENV_FILE="${HOME}/openssl35_env.sh"
cat > "$ENV_FILE" <<EOF
export PATH=${PREFIX}/bin:\$PATH
export LD_LIBRARY_PATH=${PREFIX}/lib:${PREFIX}/lib64:\$LD_LIBRARY_PATH
EOF

if ! grep -q "openssl35_env.sh" "${HOME}/.bashrc" 2>/dev/null; then
  echo "" >> "${HOME}/.bashrc"
  echo "[ -f \"\$HOME/openssl35_env.sh\" ] && . \"\$HOME/openssl35_env.sh\"" >> "${HOME}/.bashrc"
fi

export PATH="${PREFIX}/bin:${PATH}"
export LD_LIBRARY_PATH="${PREFIX}/lib:${PREFIX}/lib64:${LD_LIBRARY_PATH:-}"

echo
echo "Side-by-side openssl: ${PREFIX}/bin/openssl"
"${PREFIX}/bin/openssl" version
"${PREFIX}/bin/openssl" list -public-key-algorithms | grep -E 'ML-KEM|ML-DSA|SLH-DSA' || true

echo
echo "System openssl is unchanged: $(/usr/bin/openssl version 2>/dev/null || true)"
echo
echo "Now run:"
echo "  python3 pqc_full_benchmark.py --out results.csv"
