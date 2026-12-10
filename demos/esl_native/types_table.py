# SPDX-License-Identifier: Apache-2.0
"""Illustrative type emissions (B7 — not M4 TYPE_EMISSIONS)."""

from __future__ import annotations

# (p_full, p_partial, p_failed)
ILLUSTRATIVE_TYPES: list[tuple[float, float, float]] = [
    (0.7, 0.2, 0.1),
    (0.2, 0.6, 0.2),
    (0.1, 0.2, 0.7),
]

LABEL_TO_SIGNAL = {"full": 0, "partial": 1, "failed": 2}
LABELS = ("full", "partial", "failed")


def sample_label(rng, probs: tuple[float, float, float]) -> str:
    r = rng.random()
    acc = 0.0
    for label, p in zip(LABELS, probs):
        acc += p
        if r <= acc:
            return label
    return LABELS[-1]