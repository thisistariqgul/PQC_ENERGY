"""Process RSS helpers without mandatory third-party deps."""

from __future__ import annotations

import os
import platform
from typing import Optional


def process_rss_mb(pid: Optional[int] = None) -> Optional[float]:
    pid = pid or os.getpid()
    system = platform.system()
    if system == "Linux":
        try:
            with open(f"/proc/{pid}/status", encoding="utf-8") as f:
                for line in f:
                    if line.startswith("VmRSS:"):
                        kb = float(line.split()[1])
                        return kb / 1024.0
        except OSError:
            return None
    if system == "Windows":
        try:
            import ctypes
            from ctypes import wintypes

            class PROCESS_MEMORY_COUNTERS(ctypes.Structure):
                _fields_ = [
                    ("cb", wintypes.DWORD),
                    ("PageFaultCount", wintypes.DWORD),
                    ("PeakWorkingSetSize", ctypes.c_size_t),
                    ("WorkingSetSize", ctypes.c_size_t),
                    ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                    ("PagefileUsage", ctypes.c_size_t),
                    ("PeakPagefileUsage", ctypes.c_size_t),
                ]

            psapi = ctypes.WinDLL("psapi")
            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            handle = kernel32.OpenProcess(0x0410, False, pid)  # QUERY_INFORMATION | VM_READ
            if not handle:
                return None
            counters = PROCESS_MEMORY_COUNTERS()
            counters.cb = ctypes.sizeof(counters)
            ok = psapi.GetProcessMemoryInfo(handle, ctypes.byref(counters), counters.cb)
            kernel32.CloseHandle(handle)
            if not ok:
                return None
            return counters.WorkingSetSize / (1024.0 * 1024.0)
        except Exception:
            return None
    if system == "Darwin":
        try:
            import subprocess

            out = subprocess.check_output(["ps", "-o", "rss=", "-p", str(pid)], text=True)
            return float(out.strip()) / 1024.0
        except Exception:
            return None
    return None
