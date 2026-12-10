# SPDX-License-Identifier: Apache-2.0
"""PRD §4 signal alphabet, repertoire, and payoffs."""

from __future__ import annotations

# Signals: fulfil-good, fulfil-poor, defect
SIGNAL_GOOD = 0
SIGNAL_POOR = 1
SIGNAL_DEFECT = 2
SIGNAL_NAMES = ("fulfil-good", "fulfil-poor", "defect")

# Latent types 0=reliable, 1=sloppy, 2=defector
TYPE_EMISSIONS: list[tuple[float, float, float]] = [
    (0.8, 0.1, 0.1),
    (0.1, 0.8, 0.1),
    (0.1, 0.1, 0.8),
]

CATALOGUE_BLURRED_EMISSIONS: list[tuple[float, float, float]] = [
    (0.6, 0.2, 0.2),
    (0.2, 0.6, 0.2),
    (0.2, 0.2, 0.6),
]

# Mode X actions: direct, escrow, decline
ACTION_DIRECT = 0
ACTION_ESCROW = 1
ACTION_DECLINE = 2

PAYOFF_MODE_X: list[list[float]] = [
    [1.0, -0.4, -1.0],
    [0.2, 0.6, -0.5],
    [0.0, 0.0, 0.0],
]

OBSERVED_ACTIONS = frozenset({ACTION_DIRECT, ACTION_ESCROW})