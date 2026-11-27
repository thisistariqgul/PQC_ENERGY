"""Main experiment runner: multi-batch timing + power + CPU + sizes."""

from __future__ import annotations

import argparse
import csv
import json
import logging
import os
import shutil
import sys
import traceback
from datetime import datetime, timezone
from typing import Any, Dict, Iterable, List, Optional

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from benchmark_framework.algorithms import REGISTRY, family_for
from benchmark_framework.algorithms.common import OpContext, ensure_workdir, make_message
from benchmark_framework.config.loader import load_config
from benchmark_framework.measurement.cpu import CpuSampler
from benchmark_framework.measurement.inventory import collect_inventory
from benchmark_framework.measurement.memory import process_rss_mb
from benchmark_framework.measurement.openssl_util import OpenSSL, OpenSSLError
from benchmark_framework.measurement.power import PowerSession
from benchmark_framework.measurement.timing import timed_batch
from benchmark_framework.statistics.analysis import summarise

RESULTS_ROOT = os.path.join(ROOT, "results_v2")
RAW_DIR = os.path.join(RESULTS_ROOT, "raw")
PROCESSED_DIR = os.path.join(RESULTS_ROOT, "processed")
LOG_DIR = os.path.join(RESULTS_ROOT, "logs")

RAW_FIELDS = [
    "platform", "processor", "architecture", "algorithm", "parameter_set", "operation",
    "trial_number", "batch_number", "execution_time_seconds", "cpu_utilisation_percent",
    "peak_cpu_utilisation_percent", "average_power_watts", "idle_power_watts",
    "incremental_power_watts", "energy_joules", "energy_per_operation_joules",
    "memory_usage_mb", "public_key_size_bytes", "private_key_size_bytes",
    "signature_size_bytes", "ciphertext_size_bytes", "openssl_version", "timestamp",
    "measurement_method", "power_source", "ops_per_batch", "is_warmup", "ok", "error",
]


def setup_logging(run_id: str) -> logging.Logger:
    os.makedirs(LOG_DIR, exist_ok=True)
    logger = logging.getLogger("pqc_bench_v2")
    logger.setLevel(logging.INFO)
    logger.handlers.clear()
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(message)s")
    fh = logging.FileHandler(os.path.join(LOG_DIR, f"{run_id}.log"), encoding="utf-8")
    fh.setFormatter(fmt)
    sh = logging.StreamHandler(sys.stdout)
    sh.setFormatter(fmt)
    logger.addHandler(fh)
    logger.addHandler(sh)
    return logger


def append_raw(path: str, row: Dict[str, Any]) -> None:
    exists = os.path.exists(path)
    with open(path, "a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=RAW_FIELDS, extrasaction="ignore")
        if not exists:
            writer.writeheader()
        writer.writerow({k: row.get(k, "") for k in RAW_FIELDS})


def select_targets(
    cfg: Dict[str, Any],
    family: Optional[str],
    parameter_set: Optional[str],
    operation: Optional[str],
) -> List[tuple]:
    targets = []
    algos = cfg["algorithms"]
    ops_map = cfg["operations"]
    families = [family] if family else list(algos.keys())
    for fam in families:
        for ps in algos[fam]:
            if parameter_set and ps != parameter_set:
                continue
            for op in ops_map[fam]:
                if operation and op != operation:
                    continue
                targets.append((fam, ps, op))
    return targets


def run_one(
    *,
    openssl: OpenSSL,
    power: PowerSession,
    inventory: Dict[str, Any],
    cfg: Dict[str, Any],
    family: str,
    parameter_set: str,
    operation: str,
    raw_path: str,
    work_root: str,
    logger: logging.Logger,
) -> None:
    workdir = ensure_workdir(work_root)
    msg = os.path.join(workdir, "message.bin")
    make_message(msg, int(cfg["message_bytes"]))
    ctx = OpContext(openssl=openssl, workdir=workdir, message_path=msg)
    mod = REGISTRY[family]
    try:
        ops = mod.prepare(ctx, parameter_set)
        if operation not in ops:
            raise KeyError(f"{parameter_set} has no operation {operation}")
        fn = ops[operation]
    except Exception as exc:
        logger.error("Prepare failed %s/%s: %s", parameter_set, operation, exc)
        append_raw(raw_path, {
            **inventory,
            "algorithm": family,
            "parameter_set": parameter_set,
            "operation": operation,
            "trial_number": 0,
            "batch_number": 0,
            "ok": False,
            "error": str(exc),
            "openssl_version": openssl.version_string,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "measurement_method": power.measurement_method,
            "power_source": power.source,
        })
        shutil.rmtree(workdir, ignore_errors=True)
        return

    warmup = int(cfg["warmup_batches"])
    batches = int(cfg["batches"])
    ops_n = int(cfg["ops_per_batch"])

    # Warm-up (not written as primary trials, but logged)
    for w in range(warmup):
        timed_batch(fn, ops_n)
        logger.info("warmup %s %s batch %s", parameter_set, operation, w + 1)

    for b in range(1, batches + 1):
        cpu = CpuSampler(interval=float(cfg["power_sample_interval"]))
        cpu.start()
        power.start_load()
        mem_before = process_rss_mb()
        try:
            timing = timed_batch(fn, ops_n)
            ok = True
            err = ""
        except Exception as exc:
            timing = {"execution_time_seconds": None, "ops": ops_n}
            ok = False
            err = str(exc)
            logger.exception("batch failed %s %s #%s", parameter_set, operation, b)
        energy = power.stop_load(
            timing.get("execution_time_seconds") or 0.0,
            ops_n,
        )
        cpu_stats = cpu.stop()
        mem_after = process_rss_mb()
        row = {
            **inventory,
            "algorithm": family,
            "parameter_set": parameter_set,
            "operation": operation,
            "trial_number": b,
            "batch_number": b,
            "execution_time_seconds": timing.get("execution_time_seconds"),
            **cpu_stats,
            **energy,
            "memory_usage_mb": mem_after if mem_after is not None else mem_before,
            "public_key_size_bytes": ctx.sizes.get("public_key_size_bytes"),
            "private_key_size_bytes": ctx.sizes.get("private_key_size_bytes"),
            "signature_size_bytes": ctx.sizes.get("signature_size_bytes"),
            "ciphertext_size_bytes": ctx.sizes.get("ciphertext_size_bytes"),
            "openssl_version": openssl.version_string,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "ops_per_batch": ops_n,
            "is_warmup": False,
            "ok": ok,
            "error": err,
        }
        append_raw(raw_path, row)
        logger.info(
            "done %s %s batch %s/%s time=%s energy=%s",
            parameter_set, operation, b, batches,
            row.get("execution_time_seconds"), row.get("energy_joules"),
        )

    shutil.rmtree(workdir, ignore_errors=True)


def write_processed(raw_path: str, processed_path: str, z_threshold: float) -> None:
    if not os.path.exists(raw_path):
        return
    groups: Dict[tuple, List[Dict[str, Any]]] = {}
    with open(raw_path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if str(row.get("ok", "True")).lower() in ("false", "0"):
                continue
            if str(row.get("is_warmup", "False")).lower() in ("true", "1"):
                continue
            key = (
                row.get("platform"), row.get("parameter_set"), row.get("operation"),
            )
            groups.setdefault(key, []).append(row)

    fields = [
        "platform", "parameter_set", "operation", "n", "mean_time_s", "median_time_s",
        "stdev_time_s", "min_time_s", "max_time_s", "iqr_time_s", "ci95_low_time_s",
        "ci95_high_time_s", "outlier_count_time", "mean_energy_j", "median_energy_j",
        "stdev_energy_j", "ci95_low_energy_j", "ci95_high_energy_j", "outlier_method",
        "mean_energy_per_op_j", "mean_cpu_percent", "measurement_method",
    ]
    os.makedirs(os.path.dirname(processed_path), exist_ok=True)
    with open(processed_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        for (platform, ps, op), rows in sorted(groups.items()):
            times = [float(r["execution_time_seconds"]) for r in rows if r.get("execution_time_seconds")]
            energies = [float(r["energy_joules"]) for r in rows if r.get("energy_joules") not in ("", None)]
            eops = [float(r["energy_per_operation_joules"]) for r in rows if r.get("energy_per_operation_joules") not in ("", None)]
            cpus = [float(r["cpu_utilisation_percent"]) for r in rows if r.get("cpu_utilisation_percent") not in ("", None)]
            st = summarise(times, z_threshold)
            se = summarise(energies, z_threshold)
            writer.writerow({
                "platform": platform,
                "parameter_set": ps,
                "operation": op,
                "n": st["n"],
                "mean_time_s": st["mean"],
                "median_time_s": st["median"],
                "stdev_time_s": st["stdev"],
                "min_time_s": st["min"],
                "max_time_s": st["max"],
                "iqr_time_s": st["iqr"],
                "ci95_low_time_s": st["ci95_low"],
                "ci95_high_time_s": st["ci95_high"],
                "outlier_count_time": st["outlier_count"],
                "mean_energy_j": se["mean"],
                "median_energy_j": se["median"],
                "stdev_energy_j": se["stdev"],
                "ci95_low_energy_j": se["ci95_low"],
                "ci95_high_energy_j": se["ci95_high"],
                "outlier_method": st["outlier_method"],
                "mean_energy_per_op_j": summarise(eops, z_threshold)["mean"],
                "mean_cpu_percent": summarise(cpus, z_threshold)["mean"],
                "measurement_method": rows[0].get("measurement_method"),
            })


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="PQC energy benchmark framework v2")
    parser.add_argument("--profile", default="smoke", help="smoke | device_full")
    parser.add_argument("--family", default=None, help="ml_kem|ml_dsa|slh_dsa|rsa|ecdsa|ecdh|x25519")
    parser.add_argument("--algorithm", dest="parameter_set", default=None)
    parser.add_argument("--operation", default=None)
    parser.add_argument("--list", action="store_true")
    args = parser.parse_args(argv)

    cfg = load_config(profile=args.profile)
    if args.list:
        for fam, ps, op in select_targets(cfg, None, None, None):
            print(f"{fam}\t{ps}\t{op}")
        return 0

    run_id = datetime.now().strftime("%Y%m%d_%H%M%S") + "_" + (args.profile or "run")
    os.makedirs(RAW_DIR, exist_ok=True)
    os.makedirs(PROCESSED_DIR, exist_ok=True)
    logger = setup_logging(run_id)

    try:
        openssl = OpenSSL(min_version=cfg["openssl_min_version"])
    except OpenSSLError as exc:
        logger.error("%s", exc)
        return 2

    inventory = collect_inventory(openssl.version_string)
    inv_path = os.path.join(LOG_DIR, f"{run_id}_inventory.json")
    with open(inv_path, "w", encoding="utf-8") as f:
        json.dump(inventory, f, indent=2)
    logger.info("Inventory saved %s", inv_path)
    logger.info("OpenSSL: %s", openssl.version_string)

    power = PowerSession(
        baseline_seconds=float(cfg["baseline_seconds"]),
        sample_interval=float(cfg["power_sample_interval"]),
    )
    logger.info("Measuring idle baseline for %.1fs ...", float(cfg["baseline_seconds"]))
    power.initialise()
    logger.info("Power source: %s method=%s idle=%s", power.source, power.measurement_method, power.idle_power)

    raw_path = os.path.join(RAW_DIR, f"{inventory['platform']}_{run_id}.csv")
    work_root = os.path.join(RESULTS_ROOT, "work")
    os.makedirs(work_root, exist_ok=True)

    targets = select_targets(cfg, args.family, args.parameter_set, args.operation)
    logger.info("Targets: %s", len(targets))
    for fam, ps, op in targets:
        run_one(
            openssl=openssl,
            power=power,
            inventory=inventory,
            cfg=cfg,
            family=fam,
            parameter_set=ps,
            operation=op,
            raw_path=raw_path,
            work_root=work_root,
            logger=logger,
        )

    processed = os.path.join(PROCESSED_DIR, f"{inventory['platform']}_{run_id}_summary.csv")
    write_processed(raw_path, processed, float(cfg["outlier_z_threshold"]))
    logger.info("Raw: %s", raw_path)
    logger.info("Processed: %s", processed)
    # Convenience copies
    shutil.copyfile(raw_path, os.path.join(RAW_DIR, "latest_raw.csv"))
    shutil.copyfile(processed, os.path.join(PROCESSED_DIR, "latest_summary.csv"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
