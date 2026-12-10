# SPDX-License-Identifier: Apache-2.0
"""Replay buyer trace (D1 standard); cross-check coordinator message order."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from demos.esl_native.replay_native import replay_native_buyer
from esl_deploy.replay import ReplayStats


@dataclass
class _Agent:
    name: str
    role: str
    config: dict[str, Any]


@dataclass
class _Spec:
    seed: int
    agents: list[_Agent]


def make_spec(*, seed: int, sharing: str, cold_start_n: int = 5) -> _Spec:
    return _Spec(
        seed=seed,
        agents=[
            _Agent(
                name="buyer-1",
                role="esl_native_buyer",
                config={"market_seed": seed, "sharing": sharing, "cold_start_n": cold_start_n},
            )
        ],
    )


def replay_buyer_trace(
    trace_rows: list[dict[str, Any]],
    *,
    seed: int,
    sharing: str,
    cold_start_n: int = 5,
    stats: ReplayStats | None = None,
) -> tuple[bool, list[str]]:
    spec = make_spec(seed=seed, sharing=sharing, cold_start_n=cold_start_n)
    events = [{"kind": r["kind"], "observer": r["observer"], "detail": r["detail"]} for r in trace_rows]
    return replay_native_buyer(events, spec=spec, buyer="buyer-1", stats=stats)


def delivery_accept_order(coordinator_events: list[dict[str, Any]]) -> list[str]:
    """message_id order for esl_delivery accepted to buyer-1."""
    mids: list[str] = []
    for ev in coordinator_events:
        if ev.get("kind") != "message_accepted":
            continue
        d = ev.get("detail") or {}
        if d.get("kind") == "esl_delivery" and d.get("to") == "buyer-1":
            mids.append(str(d.get("message_id", ev.get("subject", ""))))
    return mids


def trace_delivery_order_ids(trace_rows: list[dict[str, Any]]) -> list[str]:
    oids: list[str] = []
    for row in trace_rows:
        if row.get("kind") != "esl_native_belief_update":
            continue
        d = row["detail"]
        if d.get("buyer") != "buyer-1":
            continue
        oids.append(str(d["outcome_id"]))
    return oids


def cross_check_deliveries(
    coordinator_events: list[dict[str, Any]],
    trace_rows: list[dict[str, Any]],
) -> list[str]:
    """Compare delivery message acceptance order to belief_update outcome_ids."""
    failures: list[str] = []
    msg_mids = delivery_accept_order(coordinator_events)
    trace_oids = trace_delivery_order_ids(trace_rows)
    if len(msg_mids) != len(trace_oids):
        failures.append(f"delivery count msg={len(msg_mids)} trace={len(trace_oids)}")
    for i, (mid, oid) in enumerate(zip(msg_mids, trace_oids, strict=False)):
        if f"deliver-{oid}" != mid and mid != oid and not mid.endswith(oid):
            failures.append(f"delivery order mismatch at {i}: msg={mid} oid={oid}")
    return failures


def comparable_trace_details(trace_rows: list[dict[str, Any]]) -> list[tuple[str, str, dict]]:
    """Strip volatile fields for seed-identity comparison."""
    out: list[tuple[str, str, dict]] = []
    for row in trace_rows:
        kind = row["kind"]
        obs = row["observer"]
        detail = dict(row["detail"])
        detail.pop("b_snap", None)
        out.append((kind, obs, detail))
    return out