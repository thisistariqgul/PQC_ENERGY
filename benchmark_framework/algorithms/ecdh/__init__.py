"""ECDH P-256 keygen and shared-secret derivation."""

from __future__ import annotations

import os
from typing import Callable, Dict

from benchmark_framework.algorithms.common import OpContext


def prepare(ctx: OpContext, parameter_set: str) -> Dict[str, Callable[[], None]]:
    a_priv = os.path.join(ctx.workdir, f"{parameter_set}_a_priv.pem")
    a_pub = os.path.join(ctx.workdir, f"{parameter_set}_a_pub.pem")
    b_priv = os.path.join(ctx.workdir, f"{parameter_set}_b_priv.pem")
    b_pub = os.path.join(ctx.workdir, f"{parameter_set}_b_pub.pem")
    secret_a = os.path.join(ctx.workdir, f"{parameter_set}_secret_a.bin")
    secret_b = os.path.join(ctx.workdir, f"{parameter_set}_secret_b.bin")

    def _gen(priv: str, pub: str) -> None:
        ctx.openssl.run(
            [
                "genpkey", "-algorithm", "EC",
                "-pkeyopt", "ec_paramgen_curve:P-256",
                "-out", priv,
            ]
        )
        ctx.openssl.run(["pkey", "-in", priv, "-pubout", "-out", pub])

    def key_generation() -> None:
        _gen(a_priv, a_pub)
        ctx.sizes["private_key_size_bytes"] = ctx.openssl.file_size(a_priv)
        ctx.sizes["public_key_size_bytes"] = ctx.openssl.file_size(a_pub)

    key_generation()
    _gen(b_priv, b_pub)

    def key_agreement() -> None:
        # Timed path: one unidirectional derive (A with B's public key).
        ctx.openssl.run(
            ["pkeyutl", "-derive", "-inkey", a_priv, "-peerkey", b_pub, "-out", secret_a]
        )

    # Validate mutual agreement once (not in the timed loop).
    key_agreement()
    ctx.openssl.run(
        ["pkeyutl", "-derive", "-inkey", b_priv, "-peerkey", a_pub, "-out", secret_b]
    )
    with open(secret_a, "rb") as fa, open(secret_b, "rb") as fb:
        if fa.read() != fb.read():
            raise RuntimeError("ECDH-P-256 shared secrets mismatch")

    return {
        "key_generation": key_generation,
        "key_agreement": key_agreement,
    }
