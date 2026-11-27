# Evaluation (v2)

**Status:** Framework and local smoke validation only. Primary Pi 5 vs Jetson Nano numbers are filled after Phase 6 device runs with OpenSSL 3.5 verified on both boards.

## What is validated locally

- OpenSSL ≥ 3.5 gate + algorithm probes (`check_environment.py`) — passed on lab host with OpenSSL 4.0.2
- ML-KEM encaps/decaps shared-secret match
- ECDH / X25519 mutual derive match
- RSA-PSS and ECDSA sign/verify with `-rawin -digest sha256`
- Multi-batch runner writes raw + processed CSVs with CI / IQR / outlier flags (`validate_stats.py` passed)
- Smoke batches recorded under `results_v2/raw/` for ML-KEM-768, RSA-2048/3072, ECDSA-P-256, ECDH-P-256, X25519, ML-DSA-44, SLH-DSA-SHA2-128f (lab TDP×util only)
- Figure generator emits CI error-bar plots; primary tree waits for Pi5/Jetson; pipeline check in `figures/smoke_validation/`

## Intended primary comparisons (after device data)

1. ML-KEM keygen / encaps / decaps time and energy: Pi 5 vs Jetson Nano
2. Classical key agreement (X25519, ECDH-P-256) vs ML-KEM
3. Signing energy (log scale) with 95% CI: RSA-PSS, ECDSA, ML-DSA, SLH-DSA
4. Verification cost on both platforms (absent from legacy pi5/jetson automated CSV)
5. Energy vs time scatter; CPU utilisation during batches
6. Object sizes (public/private key, signature, ciphertext)

## Explicit exclusions from primary figures

- Jetson PQC rows from legacy `full_results_all.csv` (invalid pending re-run)
- CSE-MTECHLAB-06 / Windows TDP×util energy estimates mixed with board telemetry
- TLS handshake timings (legacy path marked non-functional; deferred)

## Result locations

| Artifact | Path |
|---|---|
| Raw batches | `results_v2/raw/` |
| Summaries | `results_v2/processed/` |
| Figures | `results_v2/figures/` |
| Tables | `results_v2/tables/` |
| Inventories / logs | `results_v2/logs/` |

Legacy `charts/` and `full_results_all.csv` remain for historical reference only.
