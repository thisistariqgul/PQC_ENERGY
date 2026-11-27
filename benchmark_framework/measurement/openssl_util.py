"""OpenSSL CLI wrapper with fail-fast exit-code checking."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from typing import List, Optional, Sequence


class OpenSSLError(RuntimeError):
    pass


class OpenSSL:
    def __init__(self, binary: Optional[str] = None, min_version: str = "3.5.0"):
        self.binary = binary or shutil.which("openssl") or "openssl"
        self.min_version = min_version
        self.version_string = self._probe_version()
        self._assert_min_version()

    def _probe_version(self) -> str:
        try:
            out = subprocess.check_output(
                [self.binary, "version"],
                stderr=subprocess.STDOUT,
                text=True,
                timeout=10,
            ).strip()
        except Exception as exc:
            raise OpenSSLError(f"Cannot run openssl: {exc}") from exc
        return out

    @staticmethod
    def _parse_version(text: str) -> tuple:
        match = re.search(r"OpenSSL\s+(\d+)\.(\d+)\.(\d+)", text)
        if not match:
            # OpenSSL 4.x still matches; also allow bare major.minor.patch
            match = re.search(r"(\d+)\.(\d+)\.(\d+)", text)
        if not match:
            raise OpenSSLError(f"Unrecognised OpenSSL version string: {text}")
        return tuple(int(x) for x in match.groups())

    def _assert_min_version(self) -> None:
        have = self._parse_version(self.version_string)
        need = self._parse_version(self.min_version)
        if have < need:
            raise OpenSSLError(
                f"OpenSSL {self.version_string} is below required {self.min_version}. "
                "PQC algorithms need OpenSSL 3.5+."
            )

    def run(self, args: Sequence[str], *, check: bool = True, timeout: int = 300) -> subprocess.CompletedProcess:
        cmd = [self.binary, *args]
        try:
            proc = subprocess.run(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                timeout=timeout,
            )
        except subprocess.TimeoutExpired as exc:
            raise OpenSSLError(f"Timed out: {' '.join(cmd)}") from exc
        if check and proc.returncode != 0:
            err = (proc.stderr or proc.stdout or "").strip()
            raise OpenSSLError(
                f"OpenSSL failed ({proc.returncode}): {' '.join(cmd)}\n{err}"
            )
        return proc

    def supports_algorithm(self, name: str) -> bool:
        """Best-effort probe: try generating a tiny key or listing providers."""
        safe = name.replace("ECDSA-P-256", "EC")
        try:
            if name.startswith("RSA-"):
                bits = name.split("-")[1]
                self.run(["genrsa", bits], check=True, timeout=60)
                return True
            if name in ("ECDSA-P-256", "ECDH-P-256"):
                self.run(
                    ["genpkey", "-algorithm", "EC", "-pkeyopt", "ec_paramgen_curve:P-256"],
                    check=True,
                    timeout=60,
                )
                return True
            self.run(["genpkey", "-algorithm", safe], check=True, timeout=120)
            return True
        except OpenSSLError:
            return False

    def file_size(self, path: str) -> Optional[int]:
        try:
            return os.path.getsize(path)
        except OSError:
            return None
