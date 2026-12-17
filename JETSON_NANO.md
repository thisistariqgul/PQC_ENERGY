# Pi 5 / Jetson Nano — run the benchmark

System OpenSSL can stay (Pi often has **3.0.13**, Jetson often has **1.1.1**).
PQC needs **3.5+**, installed beside it in `/usr/local/ssl`.

## On the device, one-time if 3.5 is not installed yet

```bash
cd ~/pqc_energy
chmod +x install_openssl_35.sh run_pqc_benchmark.sh
./install_openssl_35.sh
```

If RAM is tight: `MAKE_JOBS=1 ./install_openssl_35.sh`

## Then only run the benchmark

```bash
python3 pqc_full_benchmark.py --out results.csv
```

Or, if you want install-if-missing then benchmark in one step:

```bash
./run_pqc_benchmark.sh --out results.csv
```
