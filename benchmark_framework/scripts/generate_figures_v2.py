#!/usr/bin/env python3
"""Publication figures from results_v2 processed summaries (with error bars).

Legacy charts/ and full_results_all.csv are left untouched.
Primary energy plots exclude Windows TDP-estimate platforms.
"""

from __future__ import annotations

import argparse
import csv
import glob
import os
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
FIG_DIR = os.path.join(ROOT, "results_v2", "figures")
TABLE_DIR = os.path.join(ROOT, "results_v2", "tables")
PROCESSED = os.path.join(ROOT, "results_v2", "processed")

# Do not put CSE / Windows TDP estimates in primary Pi5–Jetson energy figures.
EXCLUDE_PLATFORM_SUBSTR = (
    "CSE-MTECH",
    "LAB",
    "DESKTOP",
    "LAPTOP",
)


def load_summaries(path: str | None = None) -> list[dict]:
    rows: list[dict] = []
    paths = []
    if path and os.path.isfile(path):
        paths = [path]
    else:
        latest = os.path.join(PROCESSED, "latest_summary.csv")
        if os.path.isfile(latest):
            paths = [latest]
        paths.extend(sorted(glob.glob(os.path.join(PROCESSED, "*_summary.csv"))))
    seen = set()
    for p in paths:
        if p in seen or not os.path.isfile(p):
            continue
        seen.add(p)
        with open(p, newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                rows.append(row)
    return rows


def _f(row: dict, key: str) -> float | None:
    v = row.get(key, "")
    if v in ("", None):
        return None
    try:
        return float(v)
    except ValueError:
        return None


def is_primary_platform(name: str) -> bool:
    n = (name or "").upper()
    if any(x in n for x in EXCLUDE_PLATFORM_SUBSTR):
        return False
    return True


def save(fig, name: str, directory: str | None = None) -> None:
    out_dir = directory or FIG_DIR
    os.makedirs(out_dir, exist_ok=True)
    out = os.path.join(out_dir, name)
    fig.savefig(out, dpi=150, bbox_inches="tight")
    plt.close(fig)
    print("wrote", out)


def grouped_bar(
    rows: list[dict],
    *,
    operations: set[str],
    parameter_sets: list[str] | None,
    value_key: str,
    err_low_key: str,
    err_high_key: str,
    title: str,
    ylabel: str,
    filename: str,
    logy: bool = False,
    platform_filter=None,
    out_dir: str | None = None,
) -> None:
    filt = platform_filter or is_primary_platform
    data = [
        r for r in rows
        if r.get("operation") in operations
        and filt(r.get("platform", ""))
        and _f(r, value_key) is not None
    ]
    if parameter_sets:
        want = set(parameter_sets)
        data = [r for r in data if r.get("parameter_set") in want]
    if not data:
        print(f"skip {filename}: no data")
        return

    platforms = sorted({r["platform"] for r in data})
    algs = parameter_sets or sorted({r["parameter_set"] for r in data})
    x = np.arange(len(algs))
    width = 0.8 / max(len(platforms), 1)
    fig, ax = plt.subplots(figsize=(max(8, len(algs) * 0.7), 5))
    for i, plat in enumerate(platforms):
        means, yerr = [], [[], []]
        for alg in algs:
            match = [
                r for r in data
                if r["platform"] == plat and r["parameter_set"] == alg
            ]
            if not match:
                means.append(0.0)
                yerr[0].append(0.0)
                yerr[1].append(0.0)
                continue
            r = match[0]
            m = _f(r, value_key) or 0.0
            lo = _f(r, err_low_key)
            hi = _f(r, err_high_key)
            means.append(m)
            yerr[0].append(max(0.0, m - lo) if lo is not None else 0.0)
            yerr[1].append(max(0.0, hi - m) if hi is not None else 0.0)
        ax.bar(
            x + i * width - 0.4 + width / 2,
            means,
            width,
            yerr=yerr,
            label=plat,
            capsize=3,
        )
    ax.set_xticks(x)
    ax.set_xticklabels(algs, rotation=35, ha="right")
    ax.set_ylabel(ylabel)
    ax.set_title(title)
    ax.legend()
    if logy:
        ax.set_yscale("log")
    ax.grid(True, axis="y", alpha=0.3)
    save(fig, filename, out_dir)


def scatter_energy_time(
    rows: list[dict],
    filename: str = "06_energy_vs_time.png",
    platform_filter=None,
    out_dir: str | None = None,
) -> None:
    filt = platform_filter or is_primary_platform
    data = [
        r for r in rows
        if filt(r.get("platform", ""))
        and _f(r, "mean_time_s") is not None
        and _f(r, "mean_energy_j") is not None
    ]
    if not data:
        print(f"skip {filename}: no data")
        return
    fig, ax = plt.subplots(figsize=(7, 5))
    platforms = sorted({r["platform"] for r in data})
    for plat in platforms:
        subset = [r for r in data if r["platform"] == plat]
        ax.scatter(
            [_f(r, "mean_time_s") for r in subset],
            [_f(r, "mean_energy_j") for r in subset],
            label=plat,
            alpha=0.8,
        )
    ax.set_xlabel("Mean batch time (s)")
    ax.set_ylabel("Mean batch energy (J)")
    ax.set_title("Energy vs time (software telemetry)")
    ax.legend()
    ax.grid(True, alpha=0.3)
    save(fig, filename, out_dir)


def write_table(rows: list[dict], name: str, platform_filter) -> None:
    os.makedirs(TABLE_DIR, exist_ok=True)
    out = os.path.join(TABLE_DIR, name)
    fields = [
        "platform", "parameter_set", "operation", "n",
        "mean_time_s", "ci95_low_time_s", "ci95_high_time_s",
        "mean_energy_j", "ci95_low_energy_j", "ci95_high_energy_j",
        "mean_cpu_percent", "measurement_method",
    ]
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            if platform_filter(r.get("platform", "")):
                w.writerow(r)
    print("wrote", out)


def emit_figure_set(rows: list[dict], out_dir: str, platform_filter, title_prefix: str = "") -> None:
    def t(s: str) -> str:
        return f"{title_prefix}{s}" if title_prefix else s

    kwargs = {"platform_filter": platform_filter, "out_dir": out_dir}
    grouped_bar(
        rows,
        operations={"signing"},
        parameter_sets=None,
        value_key="mean_energy_j",
        err_low_key="ci95_low_energy_j",
        err_high_key="ci95_high_energy_j",
        title=t("Signing energy (mean ± 95% CI)"),
        ylabel="Energy per batch (J)",
        filename="01_signing_energy_ci.png",
        logy=True,
        **kwargs,
    )
    grouped_bar(
        rows,
        operations={"key_generation"},
        parameter_sets=["ML-KEM-512", "ML-KEM-768", "ML-KEM-1024", "X25519", "ECDH-P-256"],
        value_key="mean_time_s",
        err_low_key="ci95_low_time_s",
        err_high_key="ci95_high_time_s",
        title=t("KEM / key-agreement keygen time"),
        ylabel="Time per batch (s)",
        filename="02_kem_keygen_time_ci.png",
        **kwargs,
    )
    grouped_bar(
        rows,
        operations={"encapsulation", "decapsulation"},
        parameter_sets=["ML-KEM-512", "ML-KEM-768", "ML-KEM-1024"],
        value_key="mean_time_s",
        err_low_key="ci95_low_time_s",
        err_high_key="ci95_high_time_s",
        title=t("ML-KEM encaps / decaps time"),
        ylabel="Time per batch (s)",
        filename="03_mlkem_encap_decap_time_ci.png",
        **kwargs,
    )
    grouped_bar(
        rows,
        operations={"key_agreement"},
        parameter_sets=["ECDH-P-256", "X25519"],
        value_key="mean_time_s",
        err_low_key="ci95_low_time_s",
        err_high_key="ci95_high_time_s",
        title=t("Classical key agreement (derive) time"),
        ylabel="Time per batch (s)",
        filename="04_key_agreement_time_ci.png",
        **kwargs,
    )
    grouped_bar(
        rows,
        operations={"signing", "verification"},
        parameter_sets=["RSA-2048", "RSA-3072", "ECDSA-P-256", "ML-DSA-44", "ML-DSA-65", "ML-DSA-87"],
        value_key="mean_time_s",
        err_low_key="ci95_low_time_s",
        err_high_key="ci95_high_time_s",
        title=t("Classical vs ML-DSA sign/verify time"),
        ylabel="Time per batch (s)",
        filename="05_classical_vs_mldsa_time_ci.png",
        logy=True,
        **kwargs,
    )
    scatter_energy_time(rows, platform_filter=platform_filter, out_dir=out_dir)
    grouped_bar(
        rows,
        operations={
            "signing", "verification", "key_generation",
            "encapsulation", "decapsulation", "key_agreement",
        },
        parameter_sets=None,
        value_key="mean_cpu_percent",
        err_low_key="mean_cpu_percent",
        err_high_key="mean_cpu_percent",
        title=t("Mean CPU utilisation during batches"),
        ylabel="CPU %",
        filename="07_cpu_utilisation.png",
        **kwargs,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--summary", default=None, help="Path to summary CSV")
    parser.add_argument(
        "--include-lab-smoke",
        action="store_true",
        help="Also emit non-publication smoke figures for lab/Windows hosts",
    )
    args = parser.parse_args(argv)
    rows = load_summaries(args.summary)

    fig, ax = plt.subplots(figsize=(6, 3))
    ax.axis("off")
    primary_rows = [r for r in rows if is_primary_platform(r.get("platform", ""))]
    if not primary_rows:
        ax.text(
            0.5, 0.5,
            "No validated Pi 5 / Jetson Nano v2 data yet.\n"
            "Run device_full on both boards after OpenSSL 3.5 verification.\n"
            "Lab/Windows smoke results are excluded from primary figures.",
            ha="center", va="center", fontsize=11,
        )
        save(fig, "00_awaiting_device_data.png")
    else:
        plt.close(fig)
        write_table(rows, "summary_primary.csv", is_primary_platform)
        emit_figure_set(rows, FIG_DIR, is_primary_platform)

    if args.include_lab_smoke or rows:
        smoke_dir = os.path.join(FIG_DIR, "smoke_validation")
        write_table(rows, "summary_all_including_lab.csv", lambda _n: True)
        emit_figure_set(
            rows,
            smoke_dir,
            lambda _n: True,
            title_prefix="[SMOKE ONLY — not publication] ",
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
