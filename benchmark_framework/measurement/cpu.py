"""CPU utilisation sampling without requiring psutil."""

from __future__ import annotations

import os
import platform
import threading
import time
from typing import List, Optional


class CpuSampler:
    def __init__(self, interval: float = 0.1):
        self.interval = interval
        self.samples: List[float] = []
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._prev = None

    def start(self) -> None:
        self.samples = []
        self._stop.clear()
        self._prev = None
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def stop(self) -> dict:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=5)
            self._thread = None
        if not self.samples:
            return {"cpu_utilisation_percent": None, "peak_cpu_utilisation_percent": None}
        return {
            "cpu_utilisation_percent": sum(self.samples) / len(self.samples),
            "peak_cpu_utilisation_percent": max(self.samples),
        }

    def _loop(self) -> None:
        while not self._stop.is_set():
            util = self._read_util()
            if util is not None:
                self.samples.append(util)
            self._stop.wait(self.interval)

    def _read_util(self) -> Optional[float]:
        system = platform.system()
        if system == "Windows":
            return self._windows_util()
        if system == "Darwin":
            return self._macos_util()
        return self._linux_util()

    def _linux_util(self) -> Optional[float]:
        try:
            with open("/proc/stat", encoding="utf-8") as f:
                line = f.readline()
            parts = [float(x) for x in line.split()[1:8]]
        except Exception:
            return None
        idle = parts[3] + (parts[4] if len(parts) > 4 else 0.0)
        total = sum(parts)
        if self._prev is None:
            self._prev = (idle, total)
            return None
        idle_d = idle - self._prev[0]
        total_d = total - self._prev[1]
        self._prev = (idle, total)
        if total_d <= 0:
            return None
        return max(0.0, min(100.0 * (1.0 - idle_d / total_d), 100.0))

    def _windows_util(self) -> Optional[float]:
        import ctypes
        from ctypes import wintypes

        class FILETIME(ctypes.Structure):
            _fields_ = [
                ("dwLowDateTime", wintypes.DWORD),
                ("dwHighDateTime", wintypes.DWORD),
            ]

        idle = FILETIME()
        kernel = FILETIME()
        user = FILETIME()
        if not ctypes.windll.kernel32.GetSystemTimes(
            ctypes.byref(idle), ctypes.byref(kernel), ctypes.byref(user)
        ):
            return None

        def to_int(ft):
            return (ft.dwHighDateTime << 32) | ft.dwLowDateTime

        cur = (to_int(idle), to_int(kernel), to_int(user))
        if self._prev is None:
            self._prev = cur
            return None
        idle_d = cur[0] - self._prev[0]
        kernel_d = cur[1] - self._prev[1]
        user_d = cur[2] - self._prev[2]
        self._prev = cur
        total = kernel_d + user_d
        if total <= 0:
            return None
        busy = total - idle_d
        return max(0.0, min(100.0 * busy / total, 400.0))

    def _macos_util(self) -> Optional[float]:
        import subprocess

        try:
            raw = subprocess.check_output(
                ["sysctl", "-n", "kern.cp_time"], text=True, timeout=2
            )
            ticks = [float(x) for x in raw.replace(",", " ").split()]
        except Exception:
            return None
        if len(ticks) < 4:
            return None
        idle = ticks[3]
        total = sum(ticks)
        if self._prev is None:
            self._prev = (idle, total)
            return None
        idle_d = idle - self._prev[0]
        total_d = total - self._prev[1]
        self._prev = (idle, total)
        if total_d <= 0:
            return None
        return max(0.0, min(100.0 * (1.0 - idle_d / total_d), 100.0))
