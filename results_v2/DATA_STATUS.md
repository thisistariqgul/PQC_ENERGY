# results_v2 data status

| Corpus | Status | Notes |
|---|---|---|
| Local lab smoke (CSE-MTECHLAB-06) | Present under `raw/` / `processed/` | OpenSSL 4.x validated; power = TDP×util **estimate**. Not publication-primary. |
| Raspberry Pi 5 `device_full` | **Pending** | Run `install_pi5.sh` then `run_all.sh device_full` on the board. |
| Jetson Nano `device_full` | **Pending** | **Mandatory** OpenSSL ≥ 3.5 check first (`install_jetson.sh`). Legacy Jetson PQC rows in `full_results_all.csv` are invalid. |
| Merged Pi5 + Jetson | **Blocked** | Merge only after both device runs complete (`merge_results_v2.py`). |
| Primary figures | Placeholder `figures/00_awaiting_device_data.png` until device CSVs exist | Smoke pipeline figures in `figures/smoke_validation/` only. |

Legacy `full_results_all.csv` and `charts/` are untouched historical artefacts.
