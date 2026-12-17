# Jetson Nano — run the benchmark

Keep the existing JetPack / system OpenSSL. PQC uses a **side-by-side** OpenSSL 3.5 in `/usr/local/ssl`. Nothing is uninstalled.

## One-time: install OpenSSL 3.5 (only if not already installed)

```bash
cd ~/pqc_energy
chmod +x install_openssl_35_jetson.sh
./install_openssl_35_jetson.sh
```

If it is already installed (`/usr/local/ssl/bin/openssl version` shows 3.5+), skip this.

## Then only run the benchmark file

```bash
cd ~/pqc_energy
python3 pqc_full_benchmark.py --out pqc_results_jetson.csv
```

`pqc_full_benchmark.py` automatically uses `/usr/local/ssl/bin/openssl` if `openssl` on PATH is still the old JetPack version.

Optional quick check first:

```bash
python3 pqc_full_benchmark.py --smoke --out pqc_smoke_jetson.csv
```

Results: `pqc_results_jetson.csv` and `pqc_results_jetson_inventory.json`.
