# SPDX-License-Identifier: Apache-2.0
"""Seller type switch schedule and round matching (PRD §4)."""

from __future__ import annotations

import random

from esl_town.town.constants import CATALOGUE_BLURRED_EMISSIONS, TYPE_EMISSIONS
from esl_town.town.rng import derive_rng


def initial_type_for_seller(seller_index: int) -> int:
    return (int(seller_index) - 1) % 3


def precompute_switches(
    rng: random.Random,
    *,
    t_max: int,
    interval_i: int,
    hazard_h: float,
    initial_type: int,
) -> list[tuple[int, int, int]]:
    """Returns (round, old_type, new_type) when a switch occurs at round start."""
    cur = initial_type
    out: list[tuple[int, int, int]] = []
    for t in range(1, t_max + 1):
        old = cur
        stepped = False
        if interval_i > 0 and t % interval_i == 0:
            cur = (cur + 1) % 3
            stepped = True
        elif hazard_h > 0.0 and rng.random() < hazard_h:
            other = [ty for ty in range(3) if ty != cur]
            cur = other[rng.randrange(2)]
            stepped = True
        if stepped and cur != old:
            out.append((t, old, cur))
    return out


def emission_type_rows(catalogue_peak: float | None) -> list[tuple[float, float, float]]:
    if catalogue_peak is not None:
        return CATALOGUE_BLURRED_EMISSIONS
    return TYPE_EMISSIONS


def blended_emission_probs(
    type_idx: int,
    age: int,
    *,
    emission_ramp: int | None,
    catalogue_peak: float | None,
) -> tuple[float, float, float]:
    rows = emission_type_rows(catalogue_peak)
    q = rows[type_idx % 3]
    if not emission_ramp:
        return q
    ramp = float(emission_ramp)
    blend = min(max(age, 0) / ramp, 1.0) if ramp > 0 else 1.0
    u = 1.0 / 3.0
    return tuple((1.0 - blend) * u + blend * qi for qi in q)


def sample_signal_from_probs(rng: random.Random, probs: tuple[float, float, float]) -> int:
    p0, p1, p2 = probs
    r = rng.random()
    if r < p0:
        return 0
    if r < p0 + p1:
        return 1
    return 2


def sample_signal(rng: random.Random, type_idx: int) -> int:
    return sample_signal_from_probs(rng, TYPE_EMISSIONS[type_idx % 3])


def seller_age_at_round(
    switches: list[tuple[int, int, int]],
    *,
    round_idx: int,
) -> int:
    """Age at trade time in round_idx (switch round resets to 0 before trades)."""
    switch_at = {st for st, _o, _n in switches}
    age = 0
    for t in range(1, round_idx + 1):
        if t in switch_at:
            age = 0
        if t == round_idx:
            return age
        age += 1
    return age


def _pick_seller(rng: random.Random, sellers: list[str]) -> str:
    return sellers[rng.randrange(len(sellers))]


def _pick_candidates(rng: random.Random, sellers: list[str], j: int) -> list[str]:
    pool = list(sellers)
    rng.shuffle(pool)
    return pool[: min(j, len(pool))]


def assignment_for_round(
    seed: int,
    *,
    round_idx: int,
    mode: str,
    buyers: list[str],
    sellers: list[str],
    n_candidates: int = 3,
) -> dict[str, dict]:
    """Per-buyer assignment for one round (identical across learner rows)."""
    out: dict[str, dict] = {}
    for buyer in sorted(buyers):
        br = derive_rng(seed, "matching", round_idx, buyer)
        if mode == "C":
            out[buyer] = {
                "mode": "C",
                "candidates": _pick_candidates(br, sellers, n_candidates),
            }
        else:
            out[buyer] = {"mode": "X", "assigned": _pick_seller(br, sellers)}
    return out


def switch_rng_for_seller(seed: int, seller_name: str) -> random.Random:
    return derive_rng(seed, "switch", seller_name)


def emission_rng(seed: int, seller: str, buyer: str, round_idx: int) -> random.Random:
    return derive_rng(seed, "emission", seller, buyer, round_idx)