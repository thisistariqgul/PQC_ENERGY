"""Batch timing helpers."""

from __future__ import annotations

import time
from typing import Callable, Dict


def timed_batch(fn: Callable[[], None], ops: int) -> Dict[str, float]:
    """Run *ops* iterations of *fn* and return wall-clock seconds."""
    start = time.perf_counter()
    for _ in range(ops):
        fn()
    elapsed = time.perf_counter() - start
    return {"execution_time_seconds": elapsed, "ops": ops}
