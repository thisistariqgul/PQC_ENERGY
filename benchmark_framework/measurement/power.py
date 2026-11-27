"""Power session wrapping the legacy power_monitor.py backend."""

from __future__ import annotations

import os
import sys
import time
from typing import Any, Dict, Optional

# Reuse the audited root-level power_monitor without modifying it.
_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

import power_monitor  # noqa: E402


class PowerSession:
    """Baseline once, then sample on-load during a workload."""

    def __init__(
        self,
        baseline_seconds: float = 5.0,
        sample_interval: float = 0.1,
    ):
        self.baseline_seconds = baseline_seconds
        self.sample_interval = sample_interval
        self.idle_power: Optional[float] = None
        self.source: str = "UNAVAILABLE"
        self.measurement_method: str = "software_telemetry"
        self._sampler: Optional[power_monitor.PowerSampler] = None
        self._ready = False

    def initialise(self) -> None:
        probe = power_monitor.read_power()
        self.source = probe.get("source", "UNAVAILABLE")
        # First RAPL / util sample may be None; retry briefly.
        if probe.get("power_w") is None:
            time.sleep(0.25)
            probe = power_monitor.read_power()
            self.source = probe.get("source", self.source)
        self._ready = probe.get("power_w") is not None
        if not self._ready:
            self.idle_power = None
            return
        self.idle_power, self.source = power_monitor.measure_baseline_power(
            duration=self.baseline_seconds,
            interval=max(self.sample_interval, 0.2),
            verbose=False,
        )
        if "estimate" in (self.source or "").lower() or "TDP" in (self.source or ""):
            self.measurement_method = "software_estimate_tdp_x_util"
        elif "RAPL" in (self.source or ""):
            self.measurement_method = "software_rapl_package"
        elif "PMIC" in (self.source or "") or "INA" in (self.source or "") or "tegrastats" in (self.source or ""):
            self.measurement_method = "software_board_telemetry"
        else:
            self.measurement_method = "software_telemetry"

    def start_load(self) -> None:
        self._sampler = power_monitor.PowerSampler(interval=self.sample_interval)
        if self._ready:
            self._sampler.start()

    def stop_load(self, total_time: float, iterations: int) -> Dict[str, Any]:
        on_load = None
        source = self.source
        if self._ready and self._sampler is not None:
            on_load = self._sampler.stop()
            source = self._sampler.source or source
        baseline = self.idle_power
        fields = power_monitor.csv_energy_fields(
            baseline, on_load, total_time, iterations
        )
        baseline_v, onload_v, net_v, jpi, ipj = fields
        energy = ""
        if net_v != "" and total_time is not None:
            try:
                energy = float(net_v) * float(total_time)
            except (TypeError, ValueError):
                energy = ""
        return {
            "idle_power_watts": baseline_v if baseline_v != "" else None,
            "average_power_watts": onload_v if onload_v != "" else None,
            "incremental_power_watts": net_v if net_v != "" else None,
            "energy_joules": energy if energy != "" else None,
            "energy_per_operation_joules": jpi if jpi != "" else None,
            "iterations_per_joule": ipj if ipj != "" else None,
            "power_source": source,
            "measurement_method": self.measurement_method,
        }
