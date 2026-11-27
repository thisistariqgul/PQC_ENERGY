#!/usr/bin/env python3
"""Dependency and OpenSSL capability check for Pi 5 / Jetson Nano."""

from __future__ import annotations

import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, ROOT)

from benchmark_framework.measurement.openssl_util import OpenSSL, OpenSSLError
from benchmark_framework.measurement.inventory import collect_inventory
import power_monitor


REQUIRED = [
    "ML-KEM-512", "ML-KEM-768", "ML-KEM-1024",
    "ML-DSA-44", "ML-DSA-65", "ML-DSA-87",
    "SLH-DSA-SHA2-128f", "SLH-DSA-SHA2-128s",
    "X25519",
]


def main() -> int:
    print("=== Inventory ===")
    try:
        ossl = OpenSSL(min_version="3.5.0")
    except OpenSSLError as exc:
        print("FAIL:", exc)
        return 1
    inv = collect_inventory(ossl.version_string)
    for k, v in inv.items():
        print(f"  {k}: {v}")

    print("\n=== Power probe ===")
    probe = power_monitor.read_power()
    print(f"  source={probe.get('source')} power_w={probe.get('power_w')}")

    print("\n=== Algorithm probes (genpkey/genrsa smoke) ===")
    failed = []
    for name in REQUIRED:
        ok = False
        try:
            if name.startswith("ML-") or name.startswith("SLH-") or name == "X25519":
                ossl.run(["genpkey", "-algorithm", name], check=True, timeout=120)
                ok = True
            else:
                ok = True
        except Exception as exc:
            failed.append((name, str(exc)))
            print(f"  FAIL {name}: {exc}")
        if ok:
            print(f"  OK   {name}")

    # Encaps smoke
    print("\n=== ML-KEM-768 encaps/decaps smoke ===")
    import tempfile
    td = tempfile.mkdtemp(prefix="pqc_check_")
    try:
        priv = os.path.join(td, "priv.pem")
        pub = os.path.join(td, "pub.pem")
        ct = os.path.join(td, "ct.bin")
        s1 = os.path.join(td, "s1.bin")
        s2 = os.path.join(td, "s2.bin")
        ossl.run(["genpkey", "-algorithm", "ML-KEM-768", "-out", priv])
        ossl.run(["pkey", "-in", priv, "-pubout", "-out", pub])
        ossl.run(["pkeyutl", "-encap", "-pubin", "-inkey", pub, "-out", ct, "-secret", s1])
        ossl.run(["pkeyutl", "-decap", "-inkey", priv, "-in", ct, "-secret", s2])
        with open(s1, "rb") as a, open(s2, "rb") as b:
            match = a.read() == b.read()
        print("  shared secret match:", match)
        if not match:
            failed.append(("ML-KEM-768-encap", "secret mismatch"))
    except Exception as exc:
        print("  FAIL:", exc)
        failed.append(("ML-KEM-768-encap", str(exc)))

    if failed:
        print("\nEnvironment check FAILED")
        return 1
    print("\nEnvironment check PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
