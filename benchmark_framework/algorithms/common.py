from __future__ import annotations

import os
import tempfile
from dataclasses import dataclass, field
from typing import Callable, Dict, Optional

from benchmark_framework.measurement.openssl_util import OpenSSL


@dataclass
class OpContext:
    openssl: OpenSSL
    workdir: str
    message_path: str
    sizes: Dict[str, Optional[int]] = field(default_factory=dict)


def make_message(path: str, nbytes: int) -> None:
    data = (b"PQC-ENERGY-BENCH-" * ((nbytes // 16) + 1))[:nbytes]
    with open(path, "wb") as f:
        f.write(data)


def ensure_workdir(base: str) -> str:
    os.makedirs(base, exist_ok=True)
    return tempfile.mkdtemp(prefix="run_", dir=base)
