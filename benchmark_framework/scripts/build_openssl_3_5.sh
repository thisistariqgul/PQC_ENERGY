#!/usr/bin/env bash
# Build OpenSSL 3.5.x from source (needed on Jetson Nano / older Pi images).
# Jetson Nano users should prefer: ../../install_openssl_35_jetson.sh
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
if [[ -x "$ROOT/install_openssl_35_jetson.sh" ]]; then
  exec "$ROOT/install_openssl_35_jetson.sh"
fi

VERSION="${OPENSSL_VERSION:-3.5.0}"
PREFIX="${OPENSSL_PREFIX:-/usr/local/ssl}"
WORKDIR="${TMPDIR:-/tmp}/openssl-build"
mkdir -p "$WORKDIR"
cd "$WORKDIR"
if [[ ! -f "openssl-${VERSION}.tar.gz" ]]; then
  wget -O "openssl-${VERSION}.tar.gz" "https://www.openssl.org/source/openssl-${VERSION}.tar.gz"
fi
tar -xzf "openssl-${VERSION}.tar.gz"
cd "openssl-${VERSION}"
./config --prefix="$PREFIX" --openssldir="$PREFIX" shared zlib
make -j"$(nproc)"
sudo make install
echo "Installed to $PREFIX"
echo "export PATH=$PREFIX/bin:\$PATH"
echo "export LD_LIBRARY_PATH=$PREFIX/lib:\$LD_LIBRARY_PATH"
"$PREFIX/bin/openssl" version
