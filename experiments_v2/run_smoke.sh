#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
python3 benchmark_framework/scripts/check_environment.py
python3 -m benchmark_framework.experiments.runner --profile smoke "$@"
echo "Smoke raw/summary under results_v2/"
