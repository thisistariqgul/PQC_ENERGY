#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT"
PROFILE="${1:-device_full}"
python3 "$(dirname "$0")/check_environment.py"
python3 -m benchmark_framework.experiments.runner --profile "$PROFILE"
echo "Results under $ROOT/results_v2/"
