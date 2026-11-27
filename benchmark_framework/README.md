# Benchmark framework v2

Parallel replacement for the flat legacy scripts. Does **not** overwrite `pqc_benchmark.py`, `full_results_all.csv`, or `charts/`.

```
benchmark_framework/
  config/default.yaml     # batches, algorithms, smoke/device profiles
  measurement/            # OpenSSL wrapper, power, CPU, inventory, timing
  algorithms/             # ML-KEM, ML-DSA, SLH-DSA, RSA-PSS, ECDSA, ECDH, X25519
  experiments/runner.py   # multi-batch experiment entry point
  statistics/analysis.py  # mean/median/stdev/IQR/CI/outlier flags
  scripts/                # install, env check, figures, stats validation
```

Quick start from repo root:

```bash
python -m benchmark_framework.experiments.runner --profile smoke --family ml_kem
python benchmark_framework/scripts/generate_figures_v2.py
```

See `experiments_v2/README.md` and `docs/methodology_v2.md`.
