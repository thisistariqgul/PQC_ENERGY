# Methodology (v2 framework)

Draft section for the paper. Replace placeholders with Pi 5 / Jetson numbers only after validated device runs.

## Platforms (primary)

- Raspberry Pi 5
- NVIDIA Jetson Nano

Historical Pi 1–4 / Zero / laptop rows in `results_files/` and software estimates from Windows lab PCs (e.g. CSE-MTECHLAB-06) are **supplementary only** and are not merged into primary energy figures.

## Cryptographic library

- OpenSSL ≥ 3.5 with native ML-KEM (FIPS 203), ML-DSA (FIPS 204), SLH-DSA (FIPS 205)
- Fail-fast on non-zero OpenSSL exit codes (invalidates prior Jetson PQC timings that ignored failures)
- Algorithms exercised via `openssl genpkey` / `pkeyutl` (`-encap`, `-decap`, `-derive`, `-sign`, `-verify`)

## Operations

| Family | Operations |
|---|---|
| ML-KEM-{512,768,1024} | key generation, encapsulation, decapsulation (+ shared-secret equality check) |
| ML-DSA-{44,65,87} | key generation, signing, verification |
| SLH-DSA (9 parameter sets) | key generation, signing, verification |
| RSA-2048 / RSA-3072 | key generation, RSA-PSS + SHA-256 sign/verify (`-rawin -digest sha256`) |
| ECDSA P-256 | key generation, sign/verify (SHA-256 rawin) |
| ECDH P-256 / X25519 | key generation, unidirectional derive (+ mutual secret check once) |

Message payload for signatures: 1024 bytes (configurable).

## Measurement protocol

1. Capture hardware/software inventory (CPU, governor, OpenSSL, kernel, model)
2. Measure idle baseline power (~5 s, configurable)
3. Warm-up batches (discarded from primary stats)
4. ≥30 independent batches per (platform × algorithm × operation), each with N ops
5. Per batch: wall time, on-load power samples (~0.1 s), CPU %, RSS, object sizes
6. Energy: `E = (P_load − P_idle) × t`; also report per-operation energy

## Power instrumentation (software telemetry)

Priority order (via `power_monitor.py`):

1. Pi 5 PMIC (`vcgencmd pmic_read_adc`)
2. Jetson INA3221 / tegrastats board input
3. Linux hwmon
4. Intel/AMD RAPL package
5. Fallback: CPU TDP × utilisation (estimates only)

CSV schema lives under `results_v2/raw/`; statistical summaries under `results_v2/processed/`.

## Statistics

Per cell: mean, median, sample stdev, min, max, IQR, 95% CI (t-approx), outlier flags via |z| > 3 **without silent deletion**.
