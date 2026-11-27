"""Statistical summaries for batch measurements."""

from __future__ import annotations

import math
from typing import Dict, Iterable, List, Optional, Sequence


def _sorted(values: Sequence[float]) -> List[float]:
    return sorted(float(v) for v in values)


def mean(values: Sequence[float]) -> Optional[float]:
    if not values:
        return None
    return sum(values) / len(values)


def median(values: Sequence[float]) -> Optional[float]:
    if not values:
        return None
    data = _sorted(values)
    n = len(data)
    mid = n // 2
    if n % 2:
        return data[mid]
    return 0.5 * (data[mid - 1] + data[mid])


def stdev(values: Sequence[float]) -> Optional[float]:
    if len(values) < 2:
        return 0.0 if values else None
    m = mean(values)
    var = sum((x - m) ** 2 for x in values) / (len(values) - 1)
    return math.sqrt(var)


def percentile(values: Sequence[float], p: float) -> Optional[float]:
    if not values:
        return None
    data = _sorted(values)
    if len(data) == 1:
        return data[0]
    k = (len(data) - 1) * (p / 100.0)
    f = math.floor(k)
    c = math.ceil(k)
    if f == c:
        return data[int(k)]
    return data[f] * (c - k) + data[c] * (k - f)


def iqr(values: Sequence[float]) -> Optional[float]:
    q1 = percentile(values, 25)
    q3 = percentile(values, 75)
    if q1 is None or q3 is None:
        return None
    return q3 - q1


def confidence_interval_95(values: Sequence[float]) -> Dict[str, Optional[float]]:
    """Normal approx CI using sample stdev (t≈1.96 for n>=30)."""
    n = len(values)
    m = mean(values)
    s = stdev(values)
    if m is None or s is None or n < 2:
        return {"ci95_low": None, "ci95_high": None}
    # Student-t rough factors for small n
    tcrit = {
        2: 12.706, 3: 4.303, 4: 3.182, 5: 2.776,
        6: 2.571, 7: 2.447, 8: 2.365, 9: 2.306, 10: 2.262,
    }.get(n, 2.045 if n < 30 else 1.96)
    half = tcrit * s / math.sqrt(n)
    return {"ci95_low": m - half, "ci95_high": m + half}


def zscore_outliers(values: Sequence[float], threshold: float = 3.0) -> List[bool]:
    """Flag outliers by |z| > threshold. Does not remove them."""
    m = mean(values)
    s = stdev(values)
    if m is None or s is None or s == 0:
        return [False] * len(values)
    return [abs((v - m) / s) > threshold for v in values]


def summarise(values: Sequence[float], z_threshold: float = 3.0) -> Dict[str, object]:
    vals = [float(v) for v in values if v is not None and not (isinstance(v, float) and math.isnan(v))]
    ci = confidence_interval_95(vals)
    flags = zscore_outliers(vals, z_threshold)
    return {
        "n": len(vals),
        "mean": mean(vals),
        "median": median(vals),
        "stdev": stdev(vals),
        "min": min(vals) if vals else None,
        "max": max(vals) if vals else None,
        "iqr": iqr(vals),
        "ci95_low": ci["ci95_low"],
        "ci95_high": ci["ci95_high"],
        "outlier_count": sum(1 for f in flags if f),
        "outlier_method": f"zscore_abs_gt_{z_threshold}",
        "outlier_flags": flags,
    }
