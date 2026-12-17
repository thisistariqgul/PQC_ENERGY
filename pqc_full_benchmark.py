#!/usr/bin/env python3
"""
pqc_full_benchmark.py — FINAL single-file PQC energy/timing suite.

Copy this one file to Raspberry Pi 5 or Jetson Nano and run:
  python3 pqc_full_benchmark.py

It installs missing Linux packages and OpenSSL 3.5 (side-by-side; system OpenSSL is kept),
then runs every operation and writes a CSV.

  python3 pqc_full_benchmark.py --smoke
  python3 pqc_full_benchmark.py --out results_pi5.csv
  python3 pqc_full_benchmark.py --skip-install

Operations covered:
  ML-KEM-{512,768,1024}: key_generation, encapsulation, decapsulation
  ML-DSA-{44,65,87}:     key_generation, signing, verification
  SLH-DSA ×9:            key_generation, signing, verification
  RSA-2048 / RSA-3072:   key_generation, signing (RSA-PSS+SHA-256), verification
  ECDSA-P-256:           key_generation, signing, verification
  ECDH-P-256 / X25519:   key_generation, key_agreement (derive)

CSV is one row per measured batch. Do stats/charts offline from those files.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import urllib.request
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional, Tuple

# ---------------------------------------------------------------------------
# Optional: reuse repo power_monitor.py when present (best Pi5 / Jetson paths)
# ---------------------------------------------------------------------------
_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

try:
    import power_monitor as _pm  # type: ignore
except ImportError:
    _pm = None


MIN_OPENSSL = (3, 5, 0)
OPENSSL_INSTALL_VERSION = os.environ.get("OPENSSL_VERSION", "3.5.0")
OPENSSL_PREFIX = os.environ.get("OPENSSL_PREFIX", "/usr/local/ssl")
MESSAGE_BYTES = 1024

ALGORITHMS: List[Tuple[str, str, List[str]]] = [
    # (family, parameter_set, operations)
    ("ml_kem", "ML-KEM-512", ["key_generation", "encapsulation", "decapsulation"]),
    ("ml_kem", "ML-KEM-768", ["key_generation", "encapsulation", "decapsulation"]),
    ("ml_kem", "ML-KEM-1024", ["key_generation", "encapsulation", "decapsulation"]),
    ("ml_dsa", "ML-DSA-44", ["key_generation", "signing", "verification"]),
    ("ml_dsa", "ML-DSA-65", ["key_generation", "signing", "verification"]),
    ("ml_dsa", "ML-DSA-87", ["key_generation", "signing", "verification"]),
    ("slh_dsa", "SLH-DSA-SHA2-128s", ["key_generation", "signing", "verification"]),
    ("slh_dsa", "SLH-DSA-SHA2-128f", ["key_generation", "signing", "verification"]),
    ("slh_dsa", "SLH-DSA-SHAKE-128s", ["key_generation", "signing", "verification"]),
    ("slh_dsa", "SLH-DSA-SHA2-192s", ["key_generation", "signing", "verification"]),
    ("slh_dsa", "SLH-DSA-SHA2-192f", ["key_generation", "signing", "verification"]),
    ("slh_dsa", "SLH-DSA-SHAKE-192s", ["key_generation", "signing", "verification"]),
    ("slh_dsa", "SLH-DSA-SHA2-256s", ["key_generation", "signing", "verification"]),
    ("slh_dsa", "SLH-DSA-SHA2-256f", ["key_generation", "signing", "verification"]),
    ("slh_dsa", "SLH-DSA-SHAKE-256s", ["key_generation", "signing", "verification"]),
    ("rsa", "RSA-2048", ["key_generation", "signing", "verification"]),
    ("rsa", "RSA-3072", ["key_generation", "signing", "verification"]),
    ("ecdsa", "ECDSA-P-256", ["key_generation", "signing", "verification"]),
    ("ecdh", "ECDH-P-256", ["key_generation", "key_agreement"]),
    ("x25519", "X25519", ["key_generation", "key_agreement"]),
]

CSV_FIELDS = [
    "platform", "device_model", "processor", "architecture", "os",
    "algorithm_family", "parameter_set", "operation",
    "batch_number", "ops_per_batch", "is_warmup",
    "execution_time_seconds", "cpu_utilisation_percent",
    "idle_power_watts", "average_power_watts", "incremental_power_watts",
    "energy_joules", "energy_per_operation_joules",
    "memory_rss_mb",
    "public_key_size_bytes", "private_key_size_bytes",
    "signature_size_bytes", "ciphertext_size_bytes",
    "openssl_version", "power_source", "measurement_method",
    "ok", "error", "timestamp_utc",
]


# ============================= helpers =====================================

class BenchError(RuntimeError):
    pass


def log(msg: str) -> None:
    print(msg, flush=True)


def file_size(path: str) -> Optional[int]:
    try:
        return os.path.getsize(path)
    except OSError:
        return None


def write_message(path: str, nbytes: int = MESSAGE_BYTES) -> None:
    data = (b"PQC-ENERGY-BENCH-" * ((nbytes // 16) + 1))[:nbytes]
    with open(path, "wb") as f:
        f.write(data)


# ============================= auto-install ================================

def _run(cmd: List[str], timeout: Optional[int] = None) -> subprocess.CompletedProcess:
    log("+ " + " ".join(cmd))
    return subprocess.run(cmd, check=False, timeout=timeout)


def _sudo(cmd: List[str], timeout: Optional[int] = None) -> None:
    is_root = hasattr(os, "geteuid") and os.geteuid() == 0
    full = cmd if is_root else ["sudo", *cmd]
    env = os.environ.copy()
    env["DEBIAN_FRONTEND"] = "noninteractive"
    log("+ " + " ".join(full))
    proc = subprocess.run(full, check=False, timeout=timeout, env=env)
    if proc.returncode != 0:
        raise BenchError(f"Command failed ({proc.returncode}): {' '.join(full)}")


def have_openssl_35() -> bool:
    for path in openssl_candidates():
        ver = _openssl_version_tuple(path)
        if ver is not None and ver >= MIN_OPENSSL:
            return True
    return False


def linux_make_jobs() -> str:
    env = os.environ.get("MAKE_JOBS")
    if env:
        return env
    try:
        with open("/proc/meminfo", encoding="utf-8") as f:
            for line in f:
                if line.startswith("MemTotal:"):
                    kb = int(line.split()[1])
                    return "1" if kb < 2_500_000 else "2"
    except Exception:
        pass
    return "2"


def install_linux_packages() -> None:
    if not shutil.which("apt-get"):
        log("No apt-get; skipping OS package install.")
        return
    log("Installing build packages (system OpenSSL stays installed)...")
    env = os.environ.copy()
    env["DEBIAN_FRONTEND"] = "noninteractive"
    update = ["apt-get", "update"]
    if not (hasattr(os, "geteuid") and os.geteuid() == 0):
        update = ["sudo", *update]
    log("+ " + " ".join(update))
    if subprocess.run(update, env=env).returncode != 0:
        raise BenchError("apt-get update failed (need sudo).")
    _sudo(
        [
            "apt-get", "install", "-y",
            "python3", "python3-pip", "build-essential", "wget", "curl",
            "perl", "zlib1g-dev", "ca-certificates", "tar", "gzip",
        ]
    )


def download_file(url: str, dest: str) -> None:
    log(f"Downloading {url}")
    urllib.request.urlretrieve(url, dest)


def install_openssl_35() -> None:
    prefix_bin = os.path.join(OPENSSL_PREFIX, "bin", "openssl")
    if os.path.isfile(prefix_bin):
        ver = _openssl_version_tuple(prefix_bin)
        if ver is not None and ver >= MIN_OPENSSL:
            log(f"OpenSSL 3.5+ already at {prefix_bin}")
            return

    log(
        f"OpenSSL 3.5 not found. Building {OPENSSL_INSTALL_VERSION} into {OPENSSL_PREFIX}. "
        "System OpenSSL is not removed. This can take 15–40 minutes."
    )
    work = os.path.join(tempfile.gettempdir(), "openssl-build")
    os.makedirs(work, exist_ok=True)
    tarball = os.path.join(work, f"openssl-{OPENSSL_INSTALL_VERSION}.tar.gz")
    src = os.path.join(work, f"openssl-{OPENSSL_INSTALL_VERSION}")
    url = f"https://www.openssl.org/source/openssl-{OPENSSL_INSTALL_VERSION}.tar.gz"
    if not os.path.isfile(tarball):
        download_file(url, tarball)
    if os.path.isdir(src):
        shutil.rmtree(src, ignore_errors=True)
    with tarfile.open(tarball, "r:gz") as tar:
        try:
            tar.extractall(work, filter="data")
        except TypeError:
            tar.extractall(work)

    jobs = linux_make_jobs()
    cwd = os.getcwd()
    try:
        os.chdir(src)
        if _run(["./config", f"--prefix={OPENSSL_PREFIX}", f"--openssldir={OPENSSL_PREFIX}", "shared", "zlib"]).returncode != 0:
            raise BenchError("OpenSSL ./config failed")
        if _run(["make", f"-j{jobs}"]).returncode != 0:
            raise BenchError("OpenSSL make failed (try MAKE_JOBS=1 if RAM is low)")
        _sudo(["make", "install"])
    finally:
        os.chdir(cwd)

    conf = "/etc/ld.so.conf.d/openssl-3.5.conf"
    try:
        _sudo(["bash", "-lc", f"echo {OPENSSL_PREFIX}/lib > {conf}; echo {OPENSSL_PREFIX}/lib64 >> {conf}; ldconfig || true"])
    except Exception as exc:
        log(f"ldconfig note: {exc}")

    env_file = os.path.expanduser("~/openssl35_env.sh")
    with open(env_file, "w", encoding="utf-8") as f:
        f.write(
            f"export PATH={OPENSSL_PREFIX}/bin:$PATH\n"
            f"export LD_LIBRARY_PATH={OPENSSL_PREFIX}/lib:{OPENSSL_PREFIX}/lib64:$LD_LIBRARY_PATH\n"
        )
    os.environ["PATH"] = os.path.join(OPENSSL_PREFIX, "bin") + os.pathsep + os.environ.get("PATH", "")
    os.environ["LD_LIBRARY_PATH"] = (
        f"{OPENSSL_PREFIX}/lib:{OPENSSL_PREFIX}/lib64:" + os.environ.get("LD_LIBRARY_PATH", "")
    )

    ver_text = _openssl_version_text(prefix_bin)
    if not ver_text or (_openssl_version_tuple(prefix_bin) or (0, 0, 0)) < MIN_OPENSSL:
        raise BenchError(f"OpenSSL install finished but {prefix_bin} is not 3.5+: {ver_text}")
    log(f"Installed {prefix_bin}: {ver_text}")


def ensure_dependencies(skip_install: bool = False) -> None:
    if skip_install:
        log("Skipping auto-install (--skip-install).")
        return
    if have_openssl_35():
        log("OpenSSL 3.5+ already available. Keeping existing install.")
        return
    if platform.system() != "Linux":
        raise BenchError(
            "OpenSSL 3.5+ is required. On this OS install OpenSSL 3.5+ yourself, then re-run."
        )
    log("Device OpenSSL is below 3.5 (for example 3.0.13). Installing dependencies in this script...")
    install_linux_packages()
    install_openssl_35()
    if not have_openssl_35():
        raise BenchError("Dependencies installed but OpenSSL 3.5+ still not found.")


# ============================= OpenSSL =====================================

def openssl_env_for(binary: str) -> Dict[str, str]:
    env = os.environ.copy()
    bindir = os.path.dirname(os.path.abspath(binary))
    prefix = os.path.dirname(bindir)
    lib_dirs = [
        os.path.join(prefix, "lib"),
        os.path.join(prefix, "lib64"),
        os.path.join(prefix, "lib", "aarch64-linux-gnu"),
        os.path.join(prefix, "lib", "arm-linux-gnueabihf"),
    ]
    existing = env.get("LD_LIBRARY_PATH", "")
    extra = ":".join(d for d in lib_dirs if os.path.isdir(d))
    if extra:
        env["LD_LIBRARY_PATH"] = extra + (":" + existing if existing else "")
    # Also prepend so this openssl is used if child tools call `openssl`.
    env["PATH"] = bindir + os.pathsep + env.get("PATH", "")
    return env


def _openssl_version_text(binary: str) -> Optional[str]:
    env = openssl_env_for(binary) if os.path.isabs(binary) or os.path.sep in binary else os.environ.copy()
    try:
        return subprocess.check_output(
            [binary, "version"],
            text=True,
            stderr=subprocess.STDOUT,
            timeout=10,
            env=env,
        ).strip()
    except Exception:
        return None


def _openssl_version_tuple(binary: str) -> Optional[Tuple[int, int, int]]:
    text = _openssl_version_text(binary)
    if not text:
        return None
    m = re.search(r"OpenSSL\s+(\d+)\.(\d+)\.(\d+)", text) or re.search(
        r"(\d+)\.(\d+)\.(\d+)", text
    )
    if not m:
        return None
    return tuple(int(x) for x in m.groups())  # type: ignore[return-value]


def openssl_candidates() -> List[str]:
    candidates: List[str] = []
    which = shutil.which("openssl")
    if which:
        candidates.append(which)
    home = os.path.expanduser("~")
    for extra in (
        "/usr/local/ssl/bin/openssl",
        "/usr/local/openssl/bin/openssl",
        "/opt/openssl/bin/openssl",
        os.path.join(home, "openssl", "bin", "openssl"),
        os.path.join(home, ".local", "ssl", "bin", "openssl"),
        "/usr/local/bin/openssl",
    ):
        if extra and os.path.isfile(extra):
            candidates.append(extra)
    seen = set()
    ordered: List[str] = []
    for path in candidates:
        if path in seen:
            continue
        seen.add(path)
        ordered.append(path)
    return ordered


def find_openssl_binary() -> str:
    """Use the first OpenSSL >= 3.5, including a side-by-side /usr/local/ssl install."""
    for path in openssl_candidates():
        ver = _openssl_version_tuple(path)
        if ver is not None and ver >= MIN_OPENSSL:
            return path
    which = shutil.which("openssl")
    return which or "openssl"


class OpenSSL:
    def __init__(self, binary: Optional[str] = None):
        self.binary = binary or find_openssl_binary()
        self.env = openssl_env_for(self.binary)
        self.version_string = self._version()
        self._require_min()

    def _version(self) -> str:
        try:
            return subprocess.check_output(
                [self.binary, "version"],
                text=True,
                stderr=subprocess.STDOUT,
                timeout=10,
                env=self.env,
            ).strip()
        except Exception as exc:
            raise BenchError(f"Cannot run openssl: {exc}") from exc

    def _require_min(self) -> None:
        m = re.search(r"OpenSSL\s+(\d+)\.(\d+)\.(\d+)", self.version_string)
        if not m:
            m = re.search(r"(\d+)\.(\d+)\.(\d+)", self.version_string)
        if not m:
            raise BenchError(f"Unrecognised OpenSSL version: {self.version_string}")
        have = tuple(int(x) for x in m.groups())
        if have < MIN_OPENSSL:
            probed = []
            for path in openssl_candidates():
                probed.append(f"  {path}: {_openssl_version_text(path) or 'not runnable'}")
            detail = "\n".join(probed) if probed else "  (no openssl binaries found)"
            raise BenchError(
                f"{self.version_string} is below required OpenSSL 3.5+.\n"
                f"Probed:\n{detail}\n"
                "Keep the system OpenSSL. Install 3.5 side-by-side, then re-run:\n"
                "  chmod +x install_openssl_35.sh\n"
                "  ./install_openssl_35.sh\n"
                "  python3 pqc_full_benchmark.py --out results.csv"
            )

    def run(self, args: List[str], timeout: int = 600) -> None:
        cmd = [self.binary, *args]
        proc = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=timeout,
            env=self.env,
        )
        if proc.returncode != 0:
            err = (proc.stderr or proc.stdout or "").strip()
            raise BenchError(f"OpenSSL failed ({proc.returncode}): {' '.join(cmd)}\n{err}")


# ============================= inventory / CPU / mem =======================

def _read(path: str) -> str:
    try:
        with open(path, encoding="utf-8", errors="ignore") as f:
            return f.read().strip()
    except OSError:
        return ""


def collect_inventory(openssl_version: str) -> Dict[str, Any]:
    model = (
        _read("/proc/device-tree/model").replace("\x00", "")
        or _read("/sys/firmware/devicetree/base/model").replace("\x00", "")
        or platform.node()
    )
    cpu = platform.processor()
    if not cpu and os.path.exists("/proc/cpuinfo"):
        for line in _read("/proc/cpuinfo").splitlines():
            if line.lower().startswith("model name") or line.lower().startswith("hardware"):
                cpu = line.split(":", 1)[-1].strip()
                break
    return {
        "platform": platform.node(),
        "device_model": model,
        "processor": cpu or "unknown",
        "architecture": platform.machine(),
        "os": f"{platform.system()} {platform.release()}",
        "openssl_version": openssl_version,
    }


def process_rss_mb() -> Optional[float]:
    if platform.system() == "Linux":
        try:
            with open(f"/proc/{os.getpid()}/status", encoding="utf-8") as f:
                for line in f:
                    if line.startswith("VmRSS:"):
                        return float(line.split()[1]) / 1024.0
        except OSError:
            return None
    return None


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

    def stop(self) -> Optional[float]:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=5)
        if not self.samples:
            return None
        return sum(self.samples) / len(self.samples)

    def _loop(self) -> None:
        while not self._stop.is_set():
            u = self._util()
            if u is not None:
                self.samples.append(u)
            self._stop.wait(self.interval)

    def _util(self) -> Optional[float]:
        if platform.system() != "Linux":
            return None
        try:
            with open("/proc/stat", encoding="utf-8") as f:
                parts = [float(x) for x in f.readline().split()[1:8]]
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


# ============================= power =======================================

class PowerSession:
    """Prefer power_monitor.py; otherwise a small Linux/Windows fallback."""

    def __init__(self, baseline_seconds: float = 5.0, sample_interval: float = 0.1):
        self.baseline_seconds = baseline_seconds
        self.sample_interval = sample_interval
        self.idle_power: Optional[float] = None
        self.source = "UNAVAILABLE"
        self.measurement_method = "software_telemetry"
        self._sampler = None
        self._ready = False
        self._fallback_samples: List[float] = []
        self._fb_stop = threading.Event()
        self._fb_thread: Optional[threading.Thread] = None

    def initialise(self) -> None:
        if _pm is not None:
            probe = _pm.read_power()
            self.source = probe.get("source", "UNAVAILABLE")
            if probe.get("power_w") is None:
                time.sleep(0.25)
                probe = _pm.read_power()
                self.source = probe.get("source", self.source)
            self._ready = probe.get("power_w") is not None
            if self._ready:
                self.idle_power, self.source = _pm.measure_baseline_power(
                    duration=self.baseline_seconds,
                    interval=max(self.sample_interval, 0.2),
                    verbose=False,
                )
                self._classify()
            return
        # Minimal fallback
        w = self._fallback_read()
        self._ready = w is not None
        if not self._ready:
            return
        samples = []
        t0 = time.time()
        while time.time() - t0 < self.baseline_seconds:
            v = self._fallback_read()
            if v is not None:
                samples.append(v)
            time.sleep(max(self.sample_interval, 0.2))
        self.idle_power = sum(samples) / len(samples) if samples else None
        self._classify()

    def _classify(self) -> None:
        s = self.source or ""
        if "estimate" in s.lower() or "TDP" in s:
            self.measurement_method = "software_estimate_tdp_x_util"
        elif "RAPL" in s:
            self.measurement_method = "software_rapl_package"
        elif any(x in s for x in ("PMIC", "INA", "tegrastats")):
            self.measurement_method = "software_board_telemetry"
        else:
            self.measurement_method = "software_telemetry"

    def start_load(self) -> None:
        if not self._ready:
            return
        if _pm is not None:
            self._sampler = _pm.PowerSampler(interval=self.sample_interval)
            self._sampler.start()
            return
        self._fallback_samples = []
        self._fb_stop.clear()
        self._fb_thread = threading.Thread(target=self._fb_loop, daemon=True)
        self._fb_thread.start()

    def _fb_loop(self) -> None:
        while not self._fb_stop.is_set():
            v = self._fallback_read()
            if v is not None:
                self._fallback_samples.append(v)
            self._fb_stop.wait(self.sample_interval)

    def stop_load(self, total_time: float, iterations: int) -> Dict[str, Any]:
        on_load = None
        source = self.source
        if self._ready:
            if _pm is not None and self._sampler is not None:
                on_load = self._sampler.stop()
                source = self._sampler.source or source
            else:
                self._fb_stop.set()
                if self._fb_thread:
                    self._fb_thread.join(timeout=5)
                if self._fallback_samples:
                    on_load = sum(self._fallback_samples) / len(self._fallback_samples)

        idle = self.idle_power
        net = None
        energy = None
        epo = None
        if idle is not None and on_load is not None:
            net = on_load - idle
            energy = net * float(total_time)
            if iterations > 0:
                epo = energy / iterations
        return {
            "idle_power_watts": idle,
            "average_power_watts": on_load,
            "incremental_power_watts": net,
            "energy_joules": energy,
            "energy_per_operation_joules": epo,
            "power_source": source,
            "measurement_method": self.measurement_method,
        }

    def _fallback_read(self) -> Optional[float]:
        # Pi 5 PMIC sum
        if shutil.which("vcgencmd"):
            try:
                out = subprocess.check_output(
                    ["vcgencmd", "pmic_read_adc"], text=True, timeout=2, stderr=subprocess.DEVNULL
                )
                total = 0.0
                found = False
                for line in out.splitlines():
                    # e.g. current_...=0.12A voltage_...=5.0V  OR  *_A / *_V pairs
                    if "current" in line.lower() or line.strip().endswith("A"):
                        pass
                # Prefer watt-like tokens: "xxx_W=1.23"
                for m in re.finditer(r"=\s*([0-9.]+)\s*W\b", out, re.I):
                    total += float(m.group(1))
                    found = True
                if found:
                    self.source = "Pi5 PMIC (vcgencmd fallback)"
                    return total
            except Exception:
                pass
        # RAPL energy_uj
        for pkg in (
            "/sys/class/powercap/intel-rapl:0/energy_uj",
            "/sys/class/powercap/intel-rapl/intel-rapl:0/energy_uj",
        ):
            if os.path.exists(pkg):
                try:
                    e1 = int(_read(pkg))
                    time.sleep(0.2)
                    e2 = int(_read(pkg))
                    watts = (e2 - e1) / 0.2 / 1e6
                    if watts >= 0:
                        self.source = "RAPL package (fallback)"
                        return watts
                except Exception:
                    pass
        return None


# ============================= algorithm ops ===============================

def prepare_ops(openssl: OpenSSL, family: str, param: str, workdir: str, msg: str) -> Tuple[Dict[str, Callable[[], None]], Dict[str, Optional[int]]]:
    sizes: Dict[str, Optional[int]] = {
        "public_key_size_bytes": None,
        "private_key_size_bytes": None,
        "signature_size_bytes": None,
        "ciphertext_size_bytes": None,
    }

    def fsz(p: str) -> Optional[int]:
        return file_size(p)

    if family == "ml_kem":
        priv = os.path.join(workdir, "priv.pem")
        pub = os.path.join(workdir, "pub.pem")
        ct = os.path.join(workdir, "ct.bin")
        sec_e = os.path.join(workdir, "sec_e.bin")
        sec_d = os.path.join(workdir, "sec_d.bin")

        def key_generation() -> None:
            openssl.run(["genpkey", "-algorithm", param, "-out", priv])
            openssl.run(["pkey", "-in", priv, "-pubout", "-out", pub])
            sizes["private_key_size_bytes"] = fsz(priv)
            sizes["public_key_size_bytes"] = fsz(pub)

        key_generation()

        def encapsulation() -> None:
            openssl.run(["pkeyutl", "-encap", "-pubin", "-inkey", pub, "-out", ct, "-secret", sec_e])
            sizes["ciphertext_size_bytes"] = fsz(ct)

        def decapsulation() -> None:
            if not os.path.exists(ct):
                encapsulation()
            openssl.run(["pkeyutl", "-decap", "-inkey", priv, "-in", ct, "-secret", sec_d])

        encapsulation()
        decapsulation()
        with open(sec_e, "rb") as a, open(sec_d, "rb") as b:
            if a.read() != b.read():
                raise BenchError(f"{param}: encaps/decaps shared-secret mismatch")
        return {
            "key_generation": key_generation,
            "encapsulation": encapsulation,
            "decapsulation": decapsulation,
        }, sizes

    if family in ("ml_dsa", "slh_dsa"):
        priv = os.path.join(workdir, "priv.pem")
        pub = os.path.join(workdir, "pub.pem")
        sig = os.path.join(workdir, "sig.bin")

        def key_generation() -> None:
            openssl.run(["genpkey", "-algorithm", param, "-out", priv])
            openssl.run(["pkey", "-in", priv, "-pubout", "-out", pub])
            sizes["private_key_size_bytes"] = fsz(priv)
            sizes["public_key_size_bytes"] = fsz(pub)

        key_generation()

        def signing() -> None:
            openssl.run(["pkeyutl", "-sign", "-inkey", priv, "-in", msg, "-out", sig])
            sizes["signature_size_bytes"] = fsz(sig)

        signing()

        def verification() -> None:
            openssl.run(
                ["pkeyutl", "-verify", "-pubin", "-inkey", pub, "-in", msg, "-sigfile", sig]
            )

        verification()
        return {
            "key_generation": key_generation,
            "signing": signing,
            "verification": verification,
        }, sizes

    if family == "rsa":
        bits = param.split("-")[1]
        priv = os.path.join(workdir, "priv.pem")
        pub = os.path.join(workdir, "pub.pem")
        sig = os.path.join(workdir, "sig.bin")
        pss = [
            "-rawin", "-digest", "sha256",
            "-pkeyopt", "rsa_padding_mode:pss",
            "-pkeyopt", "rsa_pss_saltlen:digest",
        ]

        def key_generation() -> None:
            openssl.run(["genrsa", "-out", priv, bits])
            openssl.run(["pkey", "-in", priv, "-pubout", "-out", pub])
            sizes["private_key_size_bytes"] = fsz(priv)
            sizes["public_key_size_bytes"] = fsz(pub)

        key_generation()

        def signing() -> None:
            openssl.run(["pkeyutl", "-sign", "-inkey", priv, "-in", msg, "-out", sig, *pss])
            sizes["signature_size_bytes"] = fsz(sig)

        signing()

        def verification() -> None:
            openssl.run(
                ["pkeyutl", "-verify", "-pubin", "-inkey", pub, "-in", msg, "-sigfile", sig, *pss]
            )

        verification()
        return {
            "key_generation": key_generation,
            "signing": signing,
            "verification": verification,
        }, sizes

    if family == "ecdsa":
        priv = os.path.join(workdir, "priv.pem")
        pub = os.path.join(workdir, "pub.pem")
        sig = os.path.join(workdir, "sig.bin")

        def key_generation() -> None:
            openssl.run(
                [
                    "genpkey", "-algorithm", "EC",
                    "-pkeyopt", "ec_paramgen_curve:P-256",
                    "-out", priv,
                ]
            )
            openssl.run(["pkey", "-in", priv, "-pubout", "-out", pub])
            sizes["private_key_size_bytes"] = fsz(priv)
            sizes["public_key_size_bytes"] = fsz(pub)

        key_generation()

        def signing() -> None:
            openssl.run(
                [
                    "pkeyutl", "-sign", "-inkey", priv, "-in", msg, "-out", sig,
                    "-rawin", "-digest", "sha256",
                ]
            )
            sizes["signature_size_bytes"] = fsz(sig)

        signing()

        def verification() -> None:
            openssl.run(
                [
                    "pkeyutl", "-verify", "-pubin", "-inkey", pub,
                    "-in", msg, "-sigfile", sig,
                    "-rawin", "-digest", "sha256",
                ]
            )

        verification()
        return {
            "key_generation": key_generation,
            "signing": signing,
            "verification": verification,
        }, sizes

    if family in ("ecdh", "x25519"):
        a_priv = os.path.join(workdir, "a_priv.pem")
        a_pub = os.path.join(workdir, "a_pub.pem")
        b_priv = os.path.join(workdir, "b_priv.pem")
        b_pub = os.path.join(workdir, "b_pub.pem")
        sec_a = os.path.join(workdir, "sec_a.bin")
        sec_b = os.path.join(workdir, "sec_b.bin")

        def _gen(priv: str, pub: str) -> None:
            if family == "x25519":
                openssl.run(["genpkey", "-algorithm", "X25519", "-out", priv])
            else:
                openssl.run(
                    [
                        "genpkey", "-algorithm", "EC",
                        "-pkeyopt", "ec_paramgen_curve:P-256",
                        "-out", priv,
                    ]
                )
            openssl.run(["pkey", "-in", priv, "-pubout", "-out", pub])

        def key_generation() -> None:
            _gen(a_priv, a_pub)
            sizes["private_key_size_bytes"] = fsz(a_priv)
            sizes["public_key_size_bytes"] = fsz(a_pub)

        key_generation()
        _gen(b_priv, b_pub)

        def key_agreement() -> None:
            openssl.run(
                ["pkeyutl", "-derive", "-inkey", a_priv, "-peerkey", b_pub, "-out", sec_a]
            )

        key_agreement()
        openssl.run(
            ["pkeyutl", "-derive", "-inkey", b_priv, "-peerkey", a_pub, "-out", sec_b]
        )
        with open(sec_a, "rb") as fa, open(sec_b, "rb") as fb:
            if fa.read() != fb.read():
                raise BenchError(f"{param}: shared-secret mismatch")
        return {"key_generation": key_generation, "key_agreement": key_agreement}, sizes

    raise BenchError(f"Unknown family: {family}")


def timed_batch(fn: Callable[[], None], ops: int) -> float:
    t0 = time.perf_counter()
    for _ in range(ops):
        fn()
    return time.perf_counter() - t0


# ============================= runner ======================================

def append_row(path: str, row: Dict[str, Any]) -> None:
    exists = os.path.exists(path)
    with open(path, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=CSV_FIELDS, extrasaction="ignore")
        if not exists:
            w.writeheader()
        w.writerow({k: row.get(k, "") for k in CSV_FIELDS})


def run_suite(args: argparse.Namespace) -> int:
    openssl = OpenSSL()
    inv = collect_inventory(openssl.version_string)
    log(f"OpenSSL: {openssl.binary}  ({openssl.version_string})")
    log(f"Platform: {inv['platform']} ({inv['device_model']})")
    if _pm is None:
        log("NOTE: power_monitor.py not found beside this script; using built-in fallback.")
    else:
        log("Using power_monitor.py for power telemetry.")

    power = PowerSession(
        baseline_seconds=args.baseline_seconds,
        sample_interval=args.sample_interval,
    )
    log(f"Measuring idle baseline ({args.baseline_seconds:.1f}s)...")
    power.initialise()
    log(f"Power source: {power.source}  idle={power.idle_power} W  method={power.measurement_method}")

    out = args.out
    if not out:
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        safe = re.sub(r"[^\w.\-]+", "_", inv["platform"])
        out = f"pqc_results_{safe}_{stamp}.csv"
    out = os.path.abspath(out)
    inv_path = os.path.splitext(out)[0] + "_inventory.json"
    with open(inv_path, "w", encoding="utf-8") as f:
        json.dump({**inv, "power_source": power.source, "args": vars(args)}, f, indent=2)
    log(f"Writing CSV: {out}")
    log(f"Inventory:   {inv_path}")

    work_root = tempfile.mkdtemp(prefix="pqc_full_")
    warmup = args.warmup
    batches = args.batches
    ops_n = args.ops

    targets = ALGORITHMS
    if args.family:
        targets = [t for t in targets if t[0] == args.family]
    if args.algorithm:
        targets = [t for t in targets if t[1] == args.algorithm]

    total_ops = sum(len(ops) for _, _, ops in targets)
    done = 0

    try:
        for family, param, operations in targets:
            workdir = tempfile.mkdtemp(prefix=f"{param}_", dir=work_root)
            msg = os.path.join(workdir, "message.bin")
            write_message(msg)
            try:
                opmap, sizes = prepare_ops(openssl, family, param, workdir, msg)
            except Exception as exc:
                log(f"PREPARE FAIL {param}: {exc}")
                for op in operations:
                    append_row(out, {
                        **inv,
                        "algorithm_family": family,
                        "parameter_set": param,
                        "operation": op,
                        "batch_number": 0,
                        "ops_per_batch": ops_n,
                        "is_warmup": False,
                        "ok": False,
                        "error": str(exc),
                        "openssl_version": openssl.version_string,
                        "power_source": power.source,
                        "measurement_method": power.measurement_method,
                        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
                    })
                continue

            for op in operations:
                done += 1
                fn = opmap[op]
                log(f"[{done}/{total_ops}] {param} {op}")

                for w in range(1, warmup + 1):
                    try:
                        timed_batch(fn, ops_n)
                        log(f"  warmup {w}/{warmup}")
                    except Exception as exc:
                        log(f"  warmup failed: {exc}")
                        break

                for b in range(1, batches + 1):
                    cpu = CpuSampler(interval=args.sample_interval)
                    cpu.start()
                    power.start_load()
                    err = ""
                    ok = True
                    elapsed = None
                    try:
                        elapsed = timed_batch(fn, ops_n)
                    except Exception as exc:
                        ok = False
                        err = str(exc)
                        elapsed = 0.0
                        log(f"  batch {b} FAILED: {exc}")
                    energy = power.stop_load(elapsed or 0.0, ops_n)
                    cpu_avg = cpu.stop()
                    append_row(out, {
                        **inv,
                        "algorithm_family": family,
                        "parameter_set": param,
                        "operation": op,
                        "batch_number": b,
                        "ops_per_batch": ops_n,
                        "is_warmup": False,
                        "execution_time_seconds": elapsed,
                        "cpu_utilisation_percent": cpu_avg,
                        **energy,
                        "memory_rss_mb": process_rss_mb(),
                        "public_key_size_bytes": sizes.get("public_key_size_bytes"),
                        "private_key_size_bytes": sizes.get("private_key_size_bytes"),
                        "signature_size_bytes": sizes.get("signature_size_bytes"),
                        "ciphertext_size_bytes": sizes.get("ciphertext_size_bytes"),
                        "openssl_version": openssl.version_string,
                        "ok": ok,
                        "error": err,
                        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
                    })
                    if ok:
                        log(
                            f"  batch {b}/{batches}  t={elapsed:.4f}s  "
                            f"E={energy.get('energy_joules')}"
                        )
    finally:
        shutil.rmtree(work_root, ignore_errors=True)

    log(f"Done. Results: {out}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Single-file PQC full benchmark (Pi 5 / Jetson Nano)")
    p.add_argument("--smoke", action="store_true", help="1 warm-up, 2 batches × 3 ops")
    p.add_argument("--warmup", type=int, default=None)
    p.add_argument("--batches", type=int, default=None)
    p.add_argument("--ops", type=int, default=None, help="Operations per batch")
    p.add_argument("--baseline-seconds", type=float, default=None)
    p.add_argument("--sample-interval", type=float, default=0.1)
    p.add_argument("--out", default=None, help="Output CSV path")
    p.add_argument("--family", default=None, help="ml_kem|ml_dsa|slh_dsa|rsa|ecdsa|ecdh|x25519")
    p.add_argument("--algorithm", default=None, help="e.g. ML-KEM-768")
    p.add_argument("--list", action="store_true", help="List all targets and exit")
    p.add_argument("--skip-install", action="store_true", help="Do not auto-install OpenSSL/packages")
    return p


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    if args.list:
        for fam, ps, ops in ALGORITHMS:
            for op in ops:
                print(f"{fam}\t{ps}\t{op}")
        return 0

    if args.smoke:
        args.warmup = args.warmup if args.warmup is not None else 1
        args.batches = args.batches if args.batches is not None else 2
        args.ops = args.ops if args.ops is not None else 3
        args.baseline_seconds = (
            args.baseline_seconds if args.baseline_seconds is not None else 1.0
        )
    else:
        args.warmup = args.warmup if args.warmup is not None else 2
        args.batches = args.batches if args.batches is not None else 30
        args.ops = args.ops if args.ops is not None else 20
        args.baseline_seconds = (
            args.baseline_seconds if args.baseline_seconds is not None else 5.0
        )

    try:
        ensure_dependencies(skip_install=args.skip_install)
        return run_suite(args)
    except BenchError as exc:
        log(f"ERROR: {exc}")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
