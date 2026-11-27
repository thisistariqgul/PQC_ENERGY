"""ECDSA P-256 keygen / sign / verify."""

from __future__ import annotations

import os
from typing import Callable, Dict

from benchmark_framework.algorithms.common import OpContext


def prepare(ctx: OpContext, parameter_set: str) -> Dict[str, Callable[[], None]]:
    priv = os.path.join(ctx.workdir, f"{parameter_set}_priv.pem")
    pub = os.path.join(ctx.workdir, f"{parameter_set}_pub.pem")
    sig = os.path.join(ctx.workdir, f"{parameter_set}_sig.bin")

    def key_generation() -> None:
        ctx.openssl.run(
            [
                "genpkey", "-algorithm", "EC",
                "-pkeyopt", "ec_paramgen_curve:P-256",
                "-out", priv,
            ]
        )
        ctx.openssl.run(["pkey", "-in", priv, "-pubout", "-out", pub])
        ctx.sizes["private_key_size_bytes"] = ctx.openssl.file_size(priv)
        ctx.sizes["public_key_size_bytes"] = ctx.openssl.file_size(pub)

    key_generation()

    def signing() -> None:
        ctx.openssl.run(
            [
                "pkeyutl", "-sign", "-inkey", priv,
                "-in", ctx.message_path, "-out", sig,
                "-rawin", "-digest", "sha256",
            ]
        )
        ctx.sizes["signature_size_bytes"] = ctx.openssl.file_size(sig)

    signing()

    def verification() -> None:
        ctx.openssl.run(
            [
                "pkeyutl", "-verify", "-pubin", "-inkey", pub,
                "-in", ctx.message_path, "-sigfile", sig,
                "-rawin", "-digest", "sha256",
            ]
        )

    verification()

    return {
        "key_generation": key_generation,
        "signing": signing,
        "verification": verification,
    }
