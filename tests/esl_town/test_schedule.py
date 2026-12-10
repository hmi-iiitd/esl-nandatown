# SPDX-License-Identifier: Apache-2.0
"""PRD §4 switch schedule (ADR-003 hazard landing)."""

from __future__ import annotations

import random

from esl_town.town.schedule import precompute_switches, switch_rng_for_seller


def test_hazard_lands_on_other_two_types_only():
    """ADR-003: hazard switches uniform over the two non-current types."""
    seed = 20261207
    rng = switch_rng_for_seller(seed, "seller-1")
    switches = precompute_switches(
        rng, t_max=80_000, interval_i=0, hazard_h=0.01, initial_type=0
    )
    assert len(switches) > 500
    landed = {0: 0, 1: 0, 2: 0}
    for _r, old, new in switches:
        assert new != old
        landed[new] += 1
        assert new in {(old + 1) % 3, (old + 2) % 3}
    assert landed[0] > 0 and landed[1] > 0 and landed[2] > 0
    n = sum(landed.values())
    for k in (0, 1, 2):
        share = landed[k] / n
        assert 0.30 < share < 0.40, f"type {k} share {share:.3f}"


def test_interval_switch_is_plus_one():
    rng = random.Random(1)
    switches = precompute_switches(
        rng, t_max=100, interval_i=25, hazard_h=0.0, initial_type=1
    )
    assert switches == [(25, 1, 2), (50, 2, 0), (75, 0, 1), (100, 1, 2)]