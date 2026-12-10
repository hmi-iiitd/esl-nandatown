# SPDX-License-Identifier: Apache-2.0
"""Write D2 trace artifacts (C1)."""

from __future__ import annotations

import gzip
import json
import resource
from collections import Counter
from pathlib import Path
from typing import Any

SWITCH_ROUND_DEFAULT = 60

# Fields that break byte-reproducibility across runs (same seed/config).
_CANONICAL_OMIT_KEYS = frozenset({"run_id"})


def _looks_like_run_token(value: str) -> bool:
    return value.startswith("sim-") or value.startswith("run-")


def canonical_event_record(
    ev: Any,
    *,
    seq: int,
    demonstration_label: str | None = None,
) -> dict[str, Any]:
    if hasattr(ev, "model_dump"):
        data: dict[str, Any] = ev.model_dump()
    elif isinstance(ev, dict):
        data = dict(ev)
    else:
        raise TypeError(f"unsupported event type {type(ev)}")
    for key in _CANONICAL_OMIT_KEYS:
        data.pop(key, None)
    data["event_id"] = f"ev-{seq}"
    kind = str(data.get("kind", ""))
    subj = data.get("subject")
    if isinstance(subj, str) and _looks_like_run_token(subj) and kind in ("run_created", "run_finished"):
        data["subject"] = "run"
    if demonstration_label:
        data["demonstration_label"] = demonstration_label
    return data


def write_jsonl_gz(
    events: list[Any],
    path: Path,
    *,
    demonstration_label: str | None = None,
) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    nbytes = 0
    with gzip.GzipFile(path, "wb", mtime=0) as gz:
        for seq, ev in enumerate(events, start=1):
            line = (
                json.dumps(
                    canonical_event_record(ev, seq=seq, demonstration_label=demonstration_label),
                    sort_keys=True,
                    separators=(",", ":"),
                )
                + "\n"
            )
            chunk = line.encode("utf-8")
            gz.write(chunk)
            nbytes += len(chunk)
    return path.stat().st_size


def pick_analytics(events: list[Any], *, switch_round: int = SWITCH_ROUND_DEFAULT) -> dict:
    picks: list[dict[str, Any]] = []
    before = Counter()
    after = Counter()
    for ev in events:
        if getattr(ev, "kind", None) != "esl_native_partner_choice":
            continue
        d = ev.detail if isinstance(ev.detail, dict) else {}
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
    return {
        "switch_round": switch_round,
        "picks_by_round": picks,
        "pick_counts_before_switch": dict(before),
        "pick_counts_after_switch": dict(after),
    }


def build_summary(
    *,
    seed: int,
    sharing: str,
    wall_seconds: float,
    peak_rss_kb: int,
    events: list[Any],
    artifact_bytes: int,
    raw_jsonl_bytes: int,
    verdict: str,
    stages: dict[str, str],
    switch_round: int = SWITCH_ROUND_DEFAULT,
) -> dict[str, Any]:
    return {
        "seed": seed,
        "sharing": sharing,
        "verdict": verdict,
        "wall_seconds": wall_seconds,
        "peak_rss_kb": peak_rss_kb,
        "event_count": len(events),
        "artifact_gzip_bytes": artifact_bytes,
        "artifact_jsonl_uncompressed_bytes": raw_jsonl_bytes,
        "stages": stages,
        **pick_analytics(events, switch_round=switch_round),
    }


def peak_rss_kb() -> int:
    return int(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)