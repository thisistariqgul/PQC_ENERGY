#!/usr/bin/env python3
"""Unit-style checks for multi-batch statistics (Phase 4)."""

from __future__ import annotations

import math
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, ROOT)

from benchmark_framework.statistics.analysis import summarise


def approx(a, b, tol=1e-9) -> bool:
    if a is None or b is None:
        return a is b
    return abs(a - b) <= tol


def main() -> int:
    data = [10.0, 12.0, 11.0, 13.0, 10.5, 11.5, 12.5, 9.5, 14.0, 11.0]
    s = summarise(data, z_threshold=3.0)
    assert s["n"] == 10
    assert approx(s["mean"], sum(data) / len(data))
    assert s["median"] == 11.25 or approx(s["median"], 11.25)
    assert s["min"] == 9.5 and s["max"] == 14.0
    assert s["stdev"] is not None and s["stdev"] > 0
    assert s["iqr"] is not None and s["iqr"] >= 0
    assert s["ci95_low"] is not None and s["ci95_high"] is not None
    assert s["ci95_low"] < s["mean"] < s["ci95_high"]
    assert s["outlier_count"] == 0

    # Flagged outlier, not removed
    with_out = data + [1000.0]
    so = summarise(with_out, z_threshold=3.0)
    assert so["n"] == 11
    assert so["outlier_count"] >= 1
    assert so["mean"] > s["mean"]  # outlier still included

    empty = summarise([])
    assert empty["n"] == 0 and empty["mean"] is None

    print("validate_stats: PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
