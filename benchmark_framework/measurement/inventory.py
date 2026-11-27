"""Hardware / software inventory capture for reproducible runs."""

from __future__ import annotations

import os
import platform
import subprocess
from datetime import datetime, timezone
from typing import Any, Dict


def _read(path: str) -> str:
    try:
        with open(path, encoding="utf-8", errors="ignore") as f:
            return f.read().strip()
    except OSError:
        return ""


def _cmd(args) -> str:
    try:
        return subprocess.check_output(
            args, stderr=subprocess.DEVNULL, text=True, timeout=5
        ).strip()
    except Exception:
        return ""


def collect_inventory(openssl_version: str = "") -> Dict[str, Any]:
    uname = platform.uname()
    cpu = platform.processor() or _cmd(["sysctl", "-n", "machdep.cpu.brand_string"])
    if not cpu and os.path.exists("/proc/cpuinfo"):
        for line in _read("/proc/cpuinfo").splitlines():
            if line.lower().startswith("model name") or line.lower().startswith("hardware"):
                cpu = line.split(":", 1)[-1].strip()
                break

    mem_mb = None
    if hasattr(os, "sysconf"):
        try:
            pages = os.sysconf("SC_PHYS_PAGES")
            page = os.sysconf("SC_PAGE_SIZE")
            mem_mb = round(pages * page / (1024 * 1024), 1)
        except (ValueError, OSError):
            pass
    if mem_mb is None and platform.system() == "Windows":
        out = _cmd(["wmic", "ComputerSystem", "get", "TotalPhysicalMemory", "/value"])
        for line in out.splitlines():
            if line.startswith("TotalPhysicalMemory="):
                try:
                    mem_mb = round(int(line.split("=", 1)[1]) / (1024 * 1024), 1)
                except ValueError:
                    pass

    governor = _read("/sys/devices/system/cpu/cpu0/cpufreq/scaling_governor")
    freq_khz = _read("/sys/devices/system/cpu/cpu0/cpufreq/scaling_cur_freq")
    temp = (
        _read("/sys/class/thermal/thermal_zone0/temp")
        or _cmd(["vcgencmd", "measure_temp"])
    )
    if temp.isdigit():
        temp = f"{int(temp) / 1000.0:.1f}C"

    model = (
        _read("/proc/device-tree/model").replace("\x00", "")
        or _read("/sys/firmware/devicetree/base/model").replace("\x00", "")
        or platform.node()
    )

    return {
        "platform": platform.node(),
        "processor": cpu or "unknown",
        "architecture": platform.machine(),
        "os": f"{uname.system} {uname.release}",
        "kernel": uname.version,
        "cpu_cores": os.cpu_count(),
        "ram_mb": mem_mb,
        "openssl_version": openssl_version,
        "compiler": _cmd(["gcc", "--version"]).splitlines()[0] if _cmd(["gcc", "--version"]) else "",
        "cpu_governor": governor or "",
        "cpu_freq_khz": freq_khz or "",
        "temperature": temp or "",
        "device_model": model,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
    }
