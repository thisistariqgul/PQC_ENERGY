#!/usr/bin/env python3
"""Merge raw / summary CSVs under results_v2 after independent Pi5 + Jetson runs."""

from __future__ import annotations

import argparse
import csv
import glob
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
RAW = os.path.join(ROOT, "results_v2", "raw")
PROCESSED = os.path.join(ROOT, "results_v2", "processed")


def merge_csvs(paths: list[str], out_path: str) -> int:
    if not paths:
        print("No input files")
        return 0
    fieldnames = None
    rows = []
    for p in paths:
        with open(p, newline="", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            if fieldnames is None:
                fieldnames = reader.fieldnames
            for row in reader:
                rows.append(row)
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames or [])
        writer.writeheader()
        writer.writerows(rows)
    print(f"merged {len(paths)} files -> {out_path} ({len(rows)} rows)")
    return len(rows)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--only-platforms",
        nargs="*",
        default=None,
        help="Optional substrings that platform/filename must contain",
    )
    args = parser.parse_args(argv)

    raw_paths = sorted(
        p for p in glob.glob(os.path.join(RAW, "*.csv"))
        if not p.endswith("latest_raw.csv") and not p.endswith("merged_raw.csv")
    )
    sum_paths = sorted(
        p for p in glob.glob(os.path.join(PROCESSED, "*_summary.csv"))
        if not p.endswith("latest_summary.csv") and "merged" not in os.path.basename(p)
    )
    if args.only_platforms:
        def keep(path: str) -> bool:
            name = os.path.basename(path).lower()
            return any(s.lower() in name for s in args.only_platforms)
        raw_paths = [p for p in raw_paths if keep(p)]
        sum_paths = [p for p in sum_paths if keep(p)]

    merge_csvs(raw_paths, os.path.join(RAW, "merged_raw.csv"))
    merge_csvs(sum_paths, os.path.join(PROCESSED, "merged_summary.csv"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
