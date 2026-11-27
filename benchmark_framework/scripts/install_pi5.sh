#!/usr/bin/env bash
# Install / verify environment on Raspberry Pi 5
set -euo pipefail
echo "=== Raspberry Pi 5 setup ==="
sudo apt-get update
sudo apt-get install -y python3 python3-pip build-essential
python3 -m pip install --user pyyaml matplotlib numpy || true

# Prefer system OpenSSL 3.5+ if available; otherwise build (slow).
if openssl version | grep -Eq 'OpenSSL (3\.[5-9]|[4-9]\.)'; then
  echo "OpenSSL OK: $(openssl version)"
else
  echo "OpenSSL < 3.5 detected. Build OpenSSL 3.5+ before running PQC benchmarks."
  echo "See repository README or scripts/build_openssl_3_5.sh"
  exit 1
fi

# Pi5 PMIC often needs video group for vcgencmd
if ! groups | grep -q '\bvideo\b'; then
  echo "Hint: sudo usermod -aG video \$USER  (then re-login) for vcgencmd PMIC access"
fi

python3 "$(dirname "$0")/check_environment.py"
echo "Copy the whole repo (including power_monitor.py and benchmark_framework/) to this device."
echo "Run: python3 -m benchmark_framework.experiments.runner --profile device_full"
