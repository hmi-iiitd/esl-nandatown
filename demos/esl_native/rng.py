# SPDX-License-Identifier: Apache-2.0
"""Deterministic streams for esl_native (matches esl_town.town.rng style)."""

from __future__ import annotations

import random

from esl_town.town.rng import derive_rng


def delivery_rng(seed: int, seller: str, round_idx: int) -> random.Random:
    return derive_rng(seed, "delivery", seller, round_idx)