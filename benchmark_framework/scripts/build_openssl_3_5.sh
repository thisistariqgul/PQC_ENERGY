#!/usr/bin/env bash
# Build OpenSSL 3.5.x from source (needed on Jetson Nano / older Pi images).
set -euo pipefail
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
