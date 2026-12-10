# SPDX-License-Identifier: Apache-2.0
"""Replay esl_market traces through PartnerSelector (parity / A1)."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Iterable

from esl_town.core import ESLLearner, NoSharingCleanLearner

from esl_deploy.config import SharingMode
from esl_deploy.selector import PartnerSelector, _logit_probs

DECISION_TOL = 1e-12


def _close(a: list[float], b: list[float], tol: float = DECISION_TOL) -> bool:
    return len(a) == len(b) and all(abs(x - y) <= tol for x, y in zip(a, b))


def _max_abs(a: list[float], b: list[float]) -> float:
    if len(a) != len(b):
        return float("inf")
    return max((abs(x - y) for x, y in zip(a, b)), default=0.0)


def _theta_max_abs(
    a: list[list[float]], b: list[list[float]]
) -> float:
    if len(a) != len(b):
        return float("inf")
    return max(
        (_max_abs(ar, br) for ar, br in zip(a, b)),
        default=0.0,
    )


def _events_to_dicts(events: Iterable[Any]) -> list[dict[str, Any]]:
    out = []
    for ev in events:
        if hasattr(ev, "model_dump"):
            out.append(ev.model_dump())
        elif hasattr(ev, "kind"):
            out.append(
                {
                    "kind": ev.kind,
                    "observer": ev.observer,
                    "subject": getattr(ev, "subject", None),
                    "detail": dict(ev.detail),
                }
            )
        else:
            out.append(dict(ev))
    return out


def _learner_row(evs: list[dict], buyer: str) -> str:
    for ev in evs:
        if ev.get("kind") == "esl_theta_init" and ev.get("observer") == buyer:
            return str(ev["detail"].get("learner", "ESL"))
    return "ESL"


def _selector_theta(
    learner: Any, row: str, *, partner: str | None = None
) -> list[list[float]]:
    if isinstance(learner, ESLLearner):
        return learner.get_theta()
    if isinstance(learner, NoSharingCleanLearner):
        if partner is not None:
            learner._ensure_partner(partner)
            return learner.get_theta(partner)
        return learner.get_shared_theta()
    raise TypeError(type(learner))


@dataclass
class ReplayStats:
    draws_compared: int = 0
    beliefs_compared: int = 0
    flushes_compared: int = 0
    max_pred_diff: float = 0.0
    max_posterior_diff: float = 0.0
    max_action_probs_diff: float = 0.0
    max_theta_diff: float = 0.0


def replay_market_events(
    events: Iterable[Any],
    *,
    market_seed: int,
    buyer: str,
    sharing: SharingMode,
    cold_start_n: int = 0,
    mode: str,
    stats: ReplayStats | None = None,
) -> tuple[bool, list[str]]:
    """Return (ok, failure_messages)."""
    st = stats if stats is not None else ReplayStats()
    evs = _events_to_dicts(events)
    row = _learner_row(evs, buyer)

    matching_by_round: dict[int, dict] = {}
    failures: list[str] = []
    for ev in evs:
        if ev.get("kind") == "esl_matching":
            r = int(ev["detail"]["round"])
            matching_by_round[r] = ev["detail"]["assignments"]

    log_draws = [
        ev
        for ev in evs
        if ev.get("kind") == "esl_action_draw" and ev.get("observer") == buyer
    ]
    log_beliefs = [
        ev
        for ev in evs
        if ev.get("kind") == "esl_belief_update"
        and str(ev.get("detail", {}).get("buyer")) == buyer
    ]
    log_flushes = [
        ev for ev in evs if ev.get("kind") == "esl_prototype_flush" and ev.get("observer") == buyer
    ]

    selector = PartnerSelector(
        seed=int(market_seed),
        buyer_name=buyer,
        sharing=sharing,
        cold_start_n=cold_start_n,
        mode=mode,
    )

    for ev in evs:
        if ev.get("kind") == "esl_theta_init" and ev.get("observer") == buyer:
            logged = ev["detail"]["theta"]
            got = _selector_theta(selector._learner, row)
            dth = _theta_max_abs(got, logged)
            st.max_theta_diff = max(st.max_theta_diff, dth)
            if dth > DECISION_TOL:
                failures.append(f"theta_init mismatch max={dth}")
            break

    timeline: list[tuple[int, str, dict]] = []
    for i, ev in enumerate(evs):
        k = ev.get("kind")
        if k == "esl_action_draw" and ev.get("observer") == buyer:
            timeline.append((i, "draw", ev))
        elif k == "esl_belief_update" and str(ev.get("detail", {}).get("buyer")) == buyer:
            timeline.append((i, "belief", ev))
        elif k == "esl_prototype_flush" and ev.get("observer") == buyer:
            timeline.append((i, "flush", ev))
    timeline.sort(key=lambda x: x[0])

    draws_seen: set[int] = set()
    for _i, kind, ev in timeline:
        if kind == "draw":
            d = ev["detail"]
            r = int(d["round"])
            if r in draws_seen:
                continue
            draws_seen.add(r)
            assign = matching_by_round.get(r, {}).get(buyer, {})
            mode_ev = str(d.get("mode", mode))
            if mode_ev == "X":
                seller = str(d.get("seller") or assign.get("assigned", ""))
                selector.register_opportunities([seller])
                action, tr = selector.choose_action(seller)
                st.draws_compared += 1
                pred = list(selector._learner.predict(seller))
                if d.get("pred"):
                    md = _max_abs(pred, list(d["pred"]))
                    st.max_pred_diff = max(st.max_pred_diff, md)
                    if md > DECISION_TOL:
                        failures.append(f"round {r} pred mismatch max={md}")
                if "action_probs" in d and tr.get("action_probs") is not None:
                    probs = tr["action_probs"]
                    md = _max_abs(probs, list(d["action_probs"]))
                    st.max_action_probs_diff = max(st.max_action_probs_diff, md)
                    if md > DECISION_TOL:
                        failures.append(f"round {r} action_probs mismatch max={md}")
                if int(d["action"]) != int(action):
                    failures.append(f"round {r} action mismatch")
            else:
                cands = [str(c) for c in d["candidates"]]
                selector.register_opportunities(cands)
                fb = str(cands[0])
                seller, tr = selector.choose_partner(cands, fb)
                st.draws_compared += 1
                if "action_probs" in d and tr.get("action_probs"):
                    md = _max_abs(tr["action_probs"], list(d["action_probs"]))
                    st.max_action_probs_diff = max(st.max_action_probs_diff, md)
                    if md > DECISION_TOL:
                        failures.append(f"round {r} action_probs mismatch max={md}")
                pi = tr.get("picked_index")
                if pi is not None:
                    if int(d["picked_index"]) != int(pi):
                        failures.append(f"round {r} pick mismatch")
                if str(d.get("picked_seller")) != seller:
                    failures.append(f"round {r} seller mismatch")
                cmap = d.get("candidate_pred", {})
                for c in cands:
                    rec = cmap.get(c) or cmap.get(str(c))
                    if rec is not None:
                        p = list(selector._learner.predict(c))
                        md = _max_abs(list(rec), p)
                        st.max_pred_diff = max(st.max_pred_diff, md)
                        if md > DECISION_TOL:
                            failures.append(f"round {r} cand_pred {c}")
        elif kind == "belief":
            d = ev["detail"]
            seller = str(d["seller"])
            r = int(d["round"])
            oid = f"{buyer}:{seller}:{r}"
            selector.observe(seller, int(d["signal"]), oid)
            st.beliefs_compared += 1
            post = list(selector._learner.get_belief(seller))
            md = _max_abs(post, list(d["posterior"]))
            st.max_posterior_diff = max(st.max_posterior_diff, md)
            if md > DECISION_TOL:
                failures.append(f"belief round {r} posterior mismatch max={md}")
        elif kind == "flush":
            d = ev["detail"]
            st.flushes_compared += 1
            learner = selector._learner
            if isinstance(learner, ESLLearner):
                md = _theta_max_abs(learner.get_theta(), d["theta_after"])
            elif isinstance(learner, NoSharingCleanLearner):
                md = 0.0
                for partner, logged_th in d["theta_after"].items():
                    got = _selector_theta(learner, row, partner=str(partner))
                    md = max(md, _theta_max_abs(got, logged_th))
            else:
                md = float("inf")
            st.max_theta_diff = max(st.max_theta_diff, md)
            if md > DECISION_TOL:
                failures.append(f"flush theta mismatch max={md}")

    if cold_start_n == 0:
        if st.draws_compared != len(log_draws):
            failures.append(
                f"vacuity: draws compared {st.draws_compared} != log {len(log_draws)}"
            )
        if st.beliefs_compared != len(log_beliefs):
            failures.append(
                f"vacuity: beliefs {st.beliefs_compared} != log {len(log_beliefs)}"
            )
        if log_flushes and st.flushes_compared != len(log_flushes):
            failures.append(
                f"vacuity: flushes {st.flushes_compared} != log {len(log_flushes)}"
            )
        if st.draws_compared <= 0 or st.beliefs_compared <= 0:
            failures.append("vacuity: zero draws or beliefs compared")
        if log_flushes and st.flushes_compared <= 0:
            failures.append("vacuity: zero flushes compared")

    return len(failures) == 0, failures


def _merge_stats(agg: ReplayStats, part: ReplayStats) -> None:
    agg.draws_compared += part.draws_compared
    agg.beliefs_compared += part.beliefs_compared
    agg.flushes_compared += part.flushes_compared
    agg.max_pred_diff = max(agg.max_pred_diff, part.max_pred_diff)
    agg.max_posterior_diff = max(agg.max_posterior_diff, part.max_posterior_diff)
    agg.max_action_probs_diff = max(agg.max_action_probs_diff, part.max_action_probs_diff)
    agg.max_theta_diff = max(agg.max_theta_diff, part.max_theta_diff)


def replay_all_buyers(
    events: Iterable[Any],
    *,
    market_seed: int,
    row: str,
    mode: str,
    cold_start_n: int = 0,
    stats: ReplayStats | None = None,
) -> tuple[bool, list[str]]:
    sharing = SharingMode.OFF if row == "No-Sharing-clean" else SharingMode.UNTESTED
    evs = _events_to_dicts(events)
    buyers = sorted(
        {
            ev["observer"]
            for ev in evs
            if ev.get("kind") == "esl_theta_init"
            and str(ev.get("detail", {}).get("learner")) == row
        }
    )
    ok = True
    msgs: list[str] = []
    agg = stats if stats is not None else ReplayStats()
    for buyer in buyers:
        per_buyer = ReplayStats()
        b_ok, b_fail = replay_market_events(
            evs,
            market_seed=market_seed,
            buyer=buyer,
            sharing=sharing,
            cold_start_n=cold_start_n,
            mode=mode,
            stats=per_buyer,
        )
        _merge_stats(agg, per_buyer)
        ok = ok and b_ok
        msgs.extend([f"{buyer}: {m}" for m in b_fail])
    return ok, msgs