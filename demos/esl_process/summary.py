# SPDX-License-Identifier: Apache-2.0
"""Pick analytics for buyer trace rows (same rules as D2 persist)."""

from __future__ import annotations

from collections import Counter
from typing import Any


def pick_analytics_from_trace(
    trace: list[dict[str, Any]], *, switch_round: int
) -> dict[str, Any]:
    picks: list[dict[str, Any]] = []
    before: Counter[str] = Counter()
    after: Counter[str] = Counter()
    for row in trace:
        if row.get("kind") != "esl_native_partner_choice":
            continue
        d = row["detail"]
        r = int(d.get("round", 0))
        seller = str(d.get("picked_seller", ""))
        entry = {
            "round": r,
            "picked_seller": seller,
            "marker": d.get("marker"),
            "draw": d.get("draw"),
        }
        picks.append(entry)
        if d.get("marker") == "fallback: cold_start":
            continue
        if r < switch_round:
            before[seller] += 1
        else:
            after[seller] += 1
    post_switch = [p for p in picks if p["round"] >= switch_round and p.get("marker") != "fallback: cold_start"]
    return {
        "switch_round": switch_round,
        "pick_counts_before_switch": dict(before),
        "pick_counts_after_switch": dict(after),
        "post_switch_picks_sample": post_switch[:12],
    }