# Limitations (v2)

Must remain in the paper regardless of device re-runs.

## Instrumentation

- Software board telemetry (Pi 5 PMIC rail sum, Jetson INA / tegrastats) is **not** a calibrated inline USB / wall wattmeter.
- RAPL measures package domains, not whole-machine wall power.
- TDP × utilisation (Windows / generic fallback) is an **estimate** and must not appear in primary Pi 5–Jetson energy comparisons.
- Short cryptographic bursts may under-resolve on-load averages at ~0.1 s sampling.
- Net power can be negative if on-load average falls below the idle baseline (idle drift, thermal, background tasks).

## Cryptographic scope

- OpenSSL CLI overhead is included in every timed operation (process spawn + I/O).
- RSA-PSS and ECDSA use SHA-256 digests with `-rawin`; results are not directly comparable to PKCS#1 v1.5 legacy rows.
- TLS handshake evaluation is deferred until a separately validated harness exists.
- Object sizes are PEM / file sizes as written by OpenSSL, not necessarily wire encodings.

## Statistics and protocol

- Warm-up batches are discarded; remaining ≥30 batches assume approximately independent trials under stable thermal conditions (governor / clocks should be logged).
- 95% CIs use a normal / Student-t approximation; they are not bootstrap intervals.
- Outliers are flagged but retained; aggressive filtering is left to the analyst.

## Data integrity blockers (from Phase 1 audit)

1. Legacy Jetson Nano PQC timings in `full_results_all.csv` are not credible (likely failed OpenSSL calls timed with ignored exit codes).
2. Primary publication comparison requires **identical** OpenSSL 3.5+, code, and procedure on Pi 5 and Jetson Nano with exit-code validation.
3. Do not claim “experiments complete” until encaps/decaps, key-agreement, verification, and multi-batch stats have been executed on both target boards.
