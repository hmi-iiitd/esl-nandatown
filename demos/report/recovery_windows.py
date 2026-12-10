# SPDX-License-Identifier: Apache-2.0
"""Accepted-learner recovery windows from partner_choice traces (D4 addendum)."""

from __future__ import annotations

import math
from collections import Counter, defaultdict
from typing import Any

from esl_town.core import expected_utilities
from esl_town.town.constants import PAYOFF_MODE_X

from demos.esl_native.types_table import ILLUSTRATIVE_TYPES

LAMBDA_DEFAULT = 2.0
WINDOW = 20
DIRECT_PAYOFF = [list(PAYOFF_MODE_X[0])] * 3


def _logit_probs(utilities: list[float], lam: float) -> list[float]:
    if lam == 0.0:
        n = len(utilities)
        return [1.0 / n] * n
    z = [lam * u for u in utilities]
    m = max(z)
    weights = [math.exp(v - m) for v in z]
    s = sum(weights)
    return [w / s for w in weights]


def _predict_from_type(type_idx: int) -> list[float]:
    probs = ILLUSTRATIVE_TYPES[int(type_idx)]
    return [float(probs[0]), float(probs[1]), float(probs[2])]


INITIAL_SELLER_TYPES: dict[str, int] = {
    "seller-1": 0,
    "seller-2": 1,
    "seller-3": 2,
    "seller-4": 0,
}


def seller_types_over_rounds(events: list[dict[str, Any]]) -> dict[int, dict[str, int]]:
    """Map round -> seller -> type_idx (illustrative catalogue; switch at round 60)."""
    changes: list[tuple[int, str, int]] = []
    max_round = 0
    for ev in events:
        if ev.get("kind") == "esl_native_partner_choice":
            max_round = max(max_round, int((ev.get("detail") or {}).get("round", 0)))
        if ev.get("kind") != "typed_seller_switch":
            continue
        d = ev.get("detail") or {}
        changes.append((int(d["round"]), str(d["seller"]), int(d["new_type_idx"])))
    if max_round <= 0:
        return {}
    changes.sort(key=lambda x: (x[0], x[1]))
    current = dict(INITIAL_SELLER_TYPES)
    out: dict[int, dict[str, int]] = {}
    ci = 0
    for r in range(1, max_round + 1):
        while ci < len(changes) and changes[ci][0] == r:
            _, seller, tidx = changes[ci]
            current[seller] = tidx
            ci += 1
        out[r] = dict(current)
    return out


def choice_rows(events: list[dict[str, Any]], *, buyer: str = "buyer-1") -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for ev in events:
        if ev.get("kind") != "esl_native_partner_choice" or ev.get("observer") != buyer:
            continue
        d = ev["detail"]
        if d.get("marker") == "fallback: cold_start":
            rows.append(
                {
                    "round": int(d["round"]),
                    "cold": True,
                    "candidates": list(d.get("candidates") or []),
                    "picked_seller": str(d.get("picked_seller", "")),
                }
            )
            continue
        if not d.get("action_probs"):
            continue
        cands = [str(c) for c in d.get("candidates") or []]
        cmap = d.get("candidate_pred") or {}
        probs = list(d["action_probs"])
        for seller in cands:
            pred = list(cmap.get(seller) or [])
            eu = float(expected_utilities(pred, DIRECT_PAYOFF)[0]) if pred else 0.0
            pick_p = float(probs[cands.index(seller)]) if seller in cands else 0.0
            rows.append(
                {
                    "round": int(d["round"]),
                    "cold": False,
                    "seller": seller,
                    "predictive": pred,
                    "eu_direct": eu,
                    "pick_prob": pick_p,
                    "picked_seller": str(d.get("picked_seller", "")),
                    "candidates": cands,
                    "action_probs": probs,
                }
            )
    return rows


def oracle_pick_prob(
    *,
    seller: str,
    candidates: list[str],
    types_at_round: dict[str, int],
    lam: float = LAMBDA_DEFAULT,
) -> float:
    pick_utils = []
    for c in candidates:
        pred = _predict_from_type(types_at_round.get(c, 0))
        pick_utils.append(float(expected_utilities(pred, DIRECT_PAYOFF)[0]))
    probs = _logit_probs(pick_utils, lam)
    return float(probs[candidates.index(seller)])


def _window_segments(
    t_max: int, *, window: int, switch_round: int
) -> list[tuple[int, int]]:
    segments: list[tuple[int, int]] = []
    start = 1
    while start <= t_max:
        end = min(start + window, t_max + 1)
        if start < switch_round < end:
            if start < switch_round:
                segments.append((start, switch_round))
            segments.append((switch_round, end))
        else:
            segments.append((start, end))
        start += window
    return segments


def window_table(
    events: list[dict[str, Any]],
    *,
    seller: str,
    t_max: int,
    switch_round: int,
    window: int = WINDOW,
    lam: float = LAMBDA_DEFAULT,
) -> list[dict[str, Any]]:
    types_by_round = seller_types_over_rounds(events)
    per_round = [r for r in choice_rows(events) if r.get("seller") == seller and not r.get("cold")]
    out = []
    for start, end in _window_segments(t_max, window=window, switch_round=switch_round):
        bucket = [r for r in per_round if start <= r["round"] < end]
        if not bucket:
            continue
        n = len(bucket)
        mean_pred = sum(r["predictive"][0] for r in bucket if r["predictive"]) / n
        mean_eu = sum(r["eu_direct"] for r in bucket) / n
        mean_pick = sum(r["pick_prob"] for r in bucket) / n
        pick_rounds = {r["round"] for r in bucket}
        picks: Counter[str] = Counter()
        for ev in events:
            if ev.get("kind") != "esl_native_partner_choice":
                continue
            d = ev.get("detail") or {}
            rnd = int(d.get("round", 0))
            if rnd not in pick_rounds or d.get("marker") == "fallback: cold_start":
                continue
            picks[str(d.get("picked_seller", ""))] += 1
        post_only = start >= switch_round
        oracle_vals = []
        if post_only:
            for r in bucket:
                types = types_by_round.get(r["round"], {})
                if types and r["candidates"]:
                    oracle_vals.append(
                        oracle_pick_prob(
                            seller=seller,
                            candidates=r["candidates"],
                            types_at_round=types,
                            lam=lam,
                        )
                    )
        mean_oracle = sum(oracle_vals) / len(oracle_vals) if oracle_vals else None
        out.append(
            {
                "rounds": f"{start}–{end - 1}",
                "n": n,
                "mean_p_full": mean_pred,
                "mean_eu_direct": mean_eu,
                "mean_pick_prob": mean_pick,
                "mean_oracle_pick_prob": mean_oracle,
                "picks": dict(sorted(picks.items())),
            }
        )
    return out


def per_seller_series(events: list[dict[str, Any]], seller: str) -> list[dict[str, Any]]:
    return sorted(
        [r for r in choice_rows(events) if r.get("seller") == seller],
        key=lambda x: x["round"],
    )