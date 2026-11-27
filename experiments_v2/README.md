# Experiments v2

Parallel experiment tree for the Pi 5 / Jetson Nano PQC energy study.
Legacy scripts (`pqc_benchmark.py`, `full_results_all.csv`, `charts/`) are **not** modified.

## Prerequisites

1. OpenSSL **≥ 3.5** with working ML-KEM / ML-DSA / SLH-DSA
2. Python 3.9+ (PyYAML optional but recommended; matplotlib for figures)
3. Repo root on `PYTHONPATH` (run from repo root)

## Environment check (mandatory on Jetson)

```bash
python3 benchmark_framework/scripts/check_environment.py
# or
./benchmark_framework/scripts/install_jetson.sh
./benchmark_framework/scripts/install_pi5.sh
```

If OpenSSL is too old:

```bash
./benchmark_framework/scripts/build_openssl_3_5.sh
export PATH=/usr/local/ssl/bin:$PATH
export LD_LIBRARY_PATH=/usr/local/ssl/lib:$LD_LIBRARY_PATH
```

## Local smoke (does not claim device results)

```bash
# Windows
python -m benchmark_framework.experiments.runner --profile smoke --family ml_kem --algorithm ML-KEM-768
python -m benchmark_framework.experiments.runner --profile smoke --family rsa --algorithm RSA-2048

# Full smoke across all families (slow for SLH-DSA-s variants)
python -m benchmark_framework.experiments.runner --profile smoke
```

## Device full run (Pi 5 or Jetson after OpenSSL verified)

```bash
./benchmark_framework/scripts/run_all.sh device_full
# or
python3 -m benchmark_framework.experiments.runner --profile device_full
```

Outputs land in `results_v2/{raw,processed,logs}/`. Merge Pi5 + Jetson CSVs only after **both** complete with exit-code-validated OpenSSL 3.5+.

## Figures

```bash
python benchmark_framework/scripts/generate_figures_v2.py
```

Figures go to `results_v2/figures/`. Primary plots use only platforms present in `results_v2` summaries (never mix CSE Windows TDP estimates into Pi5–Jetson energy bars).
