"""Algorithm operation factories keyed by family / parameter set."""

from . import ecdh, ecdsa, ml_dsa, ml_kem, rsa, slh_dsa, x25519

REGISTRY = {
    "ml_kem": ml_kem,
    "ml_dsa": ml_dsa,
    "slh_dsa": slh_dsa,
    "rsa": rsa,
    "ecdsa": ecdsa,
    "ecdh": ecdh,
    "x25519": x25519,
}


def family_for(parameter_set: str) -> str:
    p = parameter_set.upper()
    if p.startswith("ML-KEM"):
        return "ml_kem"
    if p.startswith("ML-DSA"):
        return "ml_dsa"
    if p.startswith("SLH-DSA"):
        return "slh_dsa"
    if p.startswith("RSA"):
        return "rsa"
    if p.startswith("ECDSA"):
        return "ecdsa"
    if p.startswith("ECDH"):
        return "ecdh"
    if p == "X25519":
        return "x25519"
    raise KeyError(parameter_set)
