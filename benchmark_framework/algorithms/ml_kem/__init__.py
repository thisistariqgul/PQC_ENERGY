"""ML-KEM (FIPS 203): keygen, encapsulation, decapsulation."""

from __future__ import annotations

import os
from typing import Callable, Dict

from benchmark_framework.algorithms.common import OpContext


def prepare(ctx: OpContext, parameter_set: str) -> Dict[str, Callable[[], None]]:
    priv = os.path.join(ctx.workdir, f"{parameter_set}_priv.pem")
    pub = os.path.join(ctx.workdir, f"{parameter_set}_pub.pem")
    ct = os.path.join(ctx.workdir, f"{parameter_set}_ct.bin")
    sec_enc = os.path.join(ctx.workdir, f"{parameter_set}_sec_enc.bin")
    sec_dec = os.path.join(ctx.workdir, f"{parameter_set}_sec_dec.bin")

    def key_generation() -> None:
        ctx.openssl.run(["genpkey", "-algorithm", parameter_set, "-out", priv])
        ctx.openssl.run(["pkey", "-in", priv, "-pubout", "-out", pub])
        ctx.sizes["private_key_size_bytes"] = ctx.openssl.file_size(priv)
        ctx.sizes["public_key_size_bytes"] = ctx.openssl.file_size(pub)

    # One-time material for encaps/decaps timing loops
    key_generation()

    def encapsulation() -> None:
        ctx.openssl.run(
            [
                "pkeyutl", "-encap", "-pubin", "-inkey", pub,
                "-out", ct, "-secret", sec_enc,
            ]
        )
        ctx.sizes["ciphertext_size_bytes"] = ctx.openssl.file_size(ct)

    def decapsulation() -> None:
        # Ensure ciphertext exists
        if not os.path.exists(ct):
            encapsulation()
        ctx.openssl.run(
            [
                "pkeyutl", "-decap", "-inkey", priv,
                "-in", ct, "-secret", sec_dec,
            ]
        )

    # Validate shared secrets once
    encapsulation()
    decapsulation()
    with open(sec_enc, "rb") as a, open(sec_dec, "rb") as b:
        if a.read() != b.read():
            raise RuntimeError(f"{parameter_set}: encaps/decaps shared secrets mismatch")

    return {
        "key_generation": key_generation,
        "encapsulation": encapsulation,
        "decapsulation": decapsulation,
    }
