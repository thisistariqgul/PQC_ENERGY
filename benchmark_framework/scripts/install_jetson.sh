#!/usr/bin/env bash
# Install / verify environment on NVIDIA Jetson Nano
set -euo pipefail
echo "=== Jetson Nano setup ==="
echo "CRITICAL: JetPack system OpenSSL is often 1.1.1 — PQC requires OpenSSL 3.5+."
sudo apt-get update
sudo apt-get install -y python3 python3-pip build-essential
python3 -m pip install --user pyyaml matplotlib numpy || true

if ! openssl version | grep -Eq 'OpenSSL (3\.[5-9]|[4-9]\.)'; then
  echo "FAIL: $(openssl version)"
  echo "Build and install OpenSSL 3.5+ and put it first on PATH before benchmarking."
  echo "Example:"
  echo "  ./benchmark_framework/scripts/build_openssl_3_5.sh"
  echo "  export PATH=/usr/local/ssl/bin:\$PATH"
  echo "  export LD_LIBRARY_PATH=/usr/local/ssl/lib:\$LD_LIBRARY_PATH"
  exit 1
fi

python3 "$(dirname "$0")/check_environment.py"
echo "Run: python3 -m benchmark_framework.experiments.runner --profile device_full"
