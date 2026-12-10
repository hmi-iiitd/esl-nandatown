# SPDX-License-Identifier: Apache-2.0
"""Deterministic RNG streams for common random numbers across learner rows."""

from __future__ import annotations

import random


def _fold(values: list[int]) -> int:
    x = 0
    for v in values:
        x = (x * 1_000_003 + (v & 0x7FFFFFFF)) & 0x7FFFFFFF
    return x or 1


def _encode(name: str) -> list[int]:
    return [ord(c) for c in name]


def derive_rng(seed: int, purpose: str, *entities: str | int) -> random.Random:
    """Hash-free mixed integer seed for an isolated random stream."""
    parts = [int(seed)] + _encode(purpose)
    for e in entities:
        if isinstance(e, int):
            parts.append(int(e))
        else:
            parts.extend(_encode(str(e)))
    return random.Random(_fold(parts))