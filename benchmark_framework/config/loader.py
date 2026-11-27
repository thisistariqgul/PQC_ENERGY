from __future__ import annotations

import os
from typing import Any, Dict

try:
    import yaml
except ImportError:  # minimal fallback parser for our simple YAML
    yaml = None


DEFAULT_PATH = os.path.join(os.path.dirname(__file__), "default.yaml")


def _simple_yaml_load(text: str) -> Dict[str, Any]:
    """Tiny subset loader if PyYAML is unavailable."""
    # Prefer json-compatible subset via a hard-coded defaults merge in that case.
    raise RuntimeError("PyYAML required, or use loader.load_config defaults")


def load_config(path: str = DEFAULT_PATH, profile: str | None = None) -> Dict[str, Any]:
    if yaml is None:
        cfg = _builtin_defaults()
    else:
        with open(path, encoding="utf-8") as f:
            cfg = yaml.safe_load(f)
    if profile:
        overrides = (cfg.get("profiles") or {}).get(profile) or {}
        cfg.update(overrides)
    return cfg


def _builtin_defaults() -> Dict[str, Any]:
    return {
        "openssl_min_version": "3.5.0",
        "message_bytes": 1024,
        "warmup_batches": 1,
        "batches": 2,
        "ops_per_batch": 3,
        "baseline_seconds": 1.0,
        "power_sample_interval": 0.1,
        "outlier_z_threshold": 3.0,
        "confidence_level": 0.95,
        "algorithms": {
            "ml_kem": ["ML-KEM-512", "ML-KEM-768", "ML-KEM-1024"],
            "ml_dsa": ["ML-DSA-44", "ML-DSA-65", "ML-DSA-87"],
            "slh_dsa": [
                "SLH-DSA-SHA2-128s", "SLH-DSA-SHA2-128f", "SLH-DSA-SHAKE-128s",
                "SLH-DSA-SHA2-192s", "SLH-DSA-SHA2-192f", "SLH-DSA-SHAKE-192s",
                "SLH-DSA-SHA2-256s", "SLH-DSA-SHA2-256f", "SLH-DSA-SHAKE-256s",
            ],
            "rsa": ["RSA-2048", "RSA-3072"],
            "ecdsa": ["ECDSA-P-256"],
            "ecdh": ["ECDH-P-256"],
            "x25519": ["X25519"],
        },
        "operations": {
            "ml_kem": ["key_generation", "encapsulation", "decapsulation"],
            "ml_dsa": ["key_generation", "signing", "verification"],
            "slh_dsa": ["key_generation", "signing", "verification"],
            "rsa": ["key_generation", "signing", "verification"],
            "ecdsa": ["key_generation", "signing", "verification"],
            "ecdh": ["key_generation", "key_agreement"],
            "x25519": ["key_generation", "key_agreement"],
        },
    }
