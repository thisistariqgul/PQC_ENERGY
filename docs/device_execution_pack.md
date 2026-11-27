# Phase 6 — Pi 5 and Jetson execution packs

Run these **independently** on each board. Do not claim publication results from the Windows lab smoke host.

## Shared checklist

1. Copy the full repo (including `power_monitor.py` and `benchmark_framework/`)
2. Install / verify OpenSSL ≥ 3.5 with working PQC
3. Pass `python3 benchmark_framework/scripts/check_environment.py`
4. Run `python3 -m benchmark_framework.experiments.runner --profile device_full`
5. Copy `results_v2/raw/*.csv`, `processed/*_summary.csv`, and `logs/*` off the device

## Raspberry Pi 5

```bash
chmod +x benchmark_framework/scripts/*.sh experiments_v2/*.sh
./benchmark_framework/scripts/install_pi5.sh
./benchmark_framework/scripts/run_all.sh device_full
```

PMIC access: ensure the user is in the `video` group for `vcgencmd pmic_read_adc`.

## Jetson Nano (critical)

JetPack often ships OpenSSL 1.1.1. **Do not run PQC timings until:**

```bash
./benchmark_framework/scripts/build_openssl_3_5.sh   # if needed
export PATH=/usr/local/ssl/bin:$PATH
export LD_LIBRARY_PATH=/usr/local/ssl/lib:$LD_LIBRARY_PATH
./benchmark_framework/scripts/install_jetson.sh      # must PASS
./benchmark_framework/scripts/run_all.sh device_full
```

If `check_environment.py` fails any ML-KEM / ML-DSA / SLH-DSA probe, stop. Timing failed calls with ignored exit codes is what invalidated the legacy Jetson dataset.

## After both boards finish

On the analysis machine:

```bash
python benchmark_framework/scripts/merge_results_v2.py
python benchmark_framework/scripts/generate_figures_v2.py
```

Primary figures exclude lab/Windows TDP-estimate hosts automatically.
