# SPDX-License-Identifier: Apache-2.0
"""Replay validator for esl_market scenarios."""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from nandatown.sim.validators import Trace, _check, _missing, validator

from esl_town.core import (
    bayes_step,
    replay_prototype_flush,
    replay_prototype_flush_no_sharing,
)
from esl_town.town.constants import SIGNAL_DEFECT, SIGNAL_GOOD, SIGNAL_POOR
from esl_town.town.constants import PAYOFF_MODE_X
from esl_town.town.decision_replay import replay_decisions
from esl_town.town.schedule import (
    blended_emission_probs,
    emission_rng,
    initial_type_for_seller,
    precompute_switches,
    sample_signal_from_probs,
    seller_age_at_round,
    switch_rng_for_seller,
)

TOL = 1e-9
COVERAGE_ONLY_ROWS = frozenset({"Native reputation", "Stock memory-lock"})


def _market_agent(spec):
    for a in spec.agents:
        if a.role == "esl_market":
            return a
    return None


def _market_buyers(spec) -> list[str]:
    m = _market_agent(spec)
    if m and m.config.get("buyers"):
        return sorted(str(b) for b in m.config["buyers"])
    return sorted(a.name for a in spec.agents if a.role == "esl_buyer")


def _market_sellers(spec) -> list[str]:
    m = _market_agent(spec)
    if m and m.config.get("sellers"):
        return sorted(str(s) for s in m.config["sellers"])
    return sorted(a.name for a in spec.agents if a.role == "esl_seller")


def _market_t(spec) -> int:
    m = _market_agent(spec)
    if m is None:
        return 0
    return int(m.config.get("T", 0))


def _market_seed(spec) -> int:
    m = _market_agent(spec)
    return int(m.config["market_seed"]) if m else 0


def _market_emission_opts(spec) -> tuple[int | None, float | None]:
    m = _market_agent(spec)
    if m is None:
        return None, None
    c = m.config
    ramp = c.get("emission_ramp")
    ramp_i = int(ramp) if ramp is not None else None
    cat = c.get("catalogue_peak")
    cat_f = float(cat) if cat is not None else None
    return ramp_i, cat_f


def _buyer_specs(spec) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for a in spec.agents:
        if a.role == "esl_buyer":
            out[a.name] = a.config
    return out


def _payoffs_for_buyer(cfg: dict) -> list[list[float]]:
    mode = str(cfg.get("mode", "X")).upper()
    if mode.startswith("C"):
        u = cfg.get("payoff_direct", PAYOFF_MODE_X[0])
        return [list(u), list(u), list(u)]
    custom = cfg.get("payoffs")
    if custom:
        return [list(row) for row in custom]
    return [list(row) for row in PAYOFF_MODE_X]


def _seller_index(spec, seller_name: str) -> int:
    for a in spec.agents:
        if a.name == seller_name and a.role == "esl_seller":
            return int(a.config.get("seller_index", 1))
    return int(seller_name.rsplit("-", 1)[-1])


def _expected_switch_events(spec) -> dict[str, list[tuple[int, int, int]]]:
    m = _market_agent(spec)
    if m is None:
        return {}
    c = m.config
    seed = int(c["market_seed"])
    t_max = int(c["T"])
    interval_i = int(c.get("switch_interval", 50))
    hazard_h = float(c.get("switch_hazard", 0.0))
    out: dict[str, list[tuple[int, int, int]]] = {}
    for seller in _market_sellers(spec):
        idx = _seller_index(spec, seller)
        init_t = initial_type_for_seller(idx)
        rng = switch_rng_for_seller(seed, seller)
        out[seller] = precompute_switches(
            rng,
            t_max=t_max,
            interval_i=interval_i,
            hazard_h=hazard_h,
            initial_type=init_t,
        )
    return out


def _close(a: list[float], b: list[float]) -> bool:
    return len(a) == len(b) and all(abs(x - y) <= TOL for x, y in zip(a, b))


def _close_theta(a: list[list[float]], b: list[list[float]]) -> bool:
    return len(a) == len(b) and all(_close(r1, r2) for r1, r2 in zip(a, b))


def _deserialize_buffer(buf: list) -> list[tuple]:
    return [(str(r[0]), int(r[1]), list(r[2])) for r in buf]


def _uniform(k: int) -> list[float]:
    return [1.0 / k] * k


def _seller_type_at_round(
    seller: str,
    round_idx: int,
    switches: dict[str, list[tuple[int, int, int]]],
    *,
    seller_index: int,
) -> int:
    typ = initial_type_for_seller(seller_index)
    for st, _old, new_type in switches.get(seller, []):
        if st <= round_idx:
            typ = new_type
    return typ


def _batch_m(spec) -> int:
    for a in spec.agents:
        if a.role == "esl_buyer":
            return int(a.config.get("M", 2))
    return 2


def _close_probs(a: list[float], b: list[float]) -> bool:
    return _close(a, b)


def _signal_score_delta(signal: int) -> int:
    if signal == SIGNAL_GOOD:
        return 1
    if signal in (SIGNAL_POOR, SIGNAL_DEFECT):
        return -1
    return 0


def _native_probs_x(score: int) -> list[float]:
    # action index: direct=0, escrow=1, decline=2 (independent of baselines.py)
    if score >= 0:
        return [1.0, 0.0, 0.0]
    return [0.0, 0.0, 1.0]


def _native_probs_c(scores: dict[str, int], candidates: list[str]) -> list[float]:
    vals = [scores.get(c, 0) for c in candidates]
    best = max(vals)
    tied = [i for i, v in enumerate(vals) if v == best]
    probs = [0.0] * len(candidates)
    w = 1.0 / len(tied)
    for i in tied:
        probs[i] = w
    return probs


def _stock_probs(
    *, locked: str | None, seen_good: bool, candidates: list[str]
) -> list[float]:
    n = len(candidates)
    if not seen_good or locked is None:
        return [1.0 / n] * n
    if locked in candidates:
        probs = [0.0] * n
        probs[candidates.index(locked)] = 1.0
        return probs
    return [1.0 / n] * n


def _apply_w1_to_native_scores(
    scores: dict[str, int], buyer: str, out_ev
) -> None:
    d = out_ev.detail
    if int(d.get("W", 0)) != 1:
        return
    seller = str(d["seller"])
    scores[seller] = scores.get(seller, 0) + _signal_score_delta(int(d["signal"]))


def _apply_w1_to_stock_state(
    locked: list[str | None], seen: list[bool], buyer: str, out_ev
) -> None:
    d = out_ev.detail
    if int(d.get("W", 0)) != 1:
        return
    if int(d.get("signal", -1)) == SIGNAL_GOOD and not seen[0]:
        seen[0] = True
        locked[0] = str(d["seller"])


def _replay_baseline_action_probs(
    *,
    buyer: str,
    row: str,
    expected_rounds: list[int],
    action_by_buyer_round: dict,
    outcome_by_buyer_round: dict,
    matching_by_round: dict[int, dict],
) -> tuple[bool, list[str]]:
    """Replay decision rule from W=1 history; check emitted action_probs only."""
    if row not in COVERAGE_ONLY_ROWS:
        return True, []
    ok = True
    evidence: list[str] = []
    scores: dict[str, int] = defaultdict(int)
    locked: list[str | None] = [None]
    seen_good: list[bool] = [False]
    for r in expected_rounds:
        act = action_by_buyer_round.get((buyer, r))
        if act is None:
            ok = False
            continue
        d = act.detail
        mode = str(d.get("mode", "X"))
        asn = matching_by_round.get(r, {}).get(buyer, {})
        traced_probs = list(d["action_probs"])
        if row == "Native reputation":
            if mode == "X":
                seller = str(asn.get("assigned", d.get("seller", "")))
                exp_probs = _native_probs_x(scores.get(seller, 0))
            else:
                cands = [str(c) for c in d.get("candidates", asn.get("candidates", []))]
                exp_probs = _native_probs_c(scores, cands)
        else:
            cands = [str(c) for c in d.get("candidates", asn.get("candidates", []))]
            exp_probs = _stock_probs(
                locked=locked[0],
                seen_good=seen_good[0],
                candidates=cands,
            )
        if not _close_probs(traced_probs, exp_probs):
            ok = False
        evidence.append(act.event_id)
        out = outcome_by_buyer_round.get((buyer, r))
        if out is not None:
            if row == "Native reputation":
                _apply_w1_to_native_scores(scores, buyer, out)
            else:
                _apply_w1_to_stock_state(locked, seen_good, buyer, out)
    return ok, evidence


@validator("esl_market")
def esl_market_validator(spec, trace: Trace) -> list:
    batch_m = _batch_m(spec)
    evt_pos = {ev.event_id: i for i, ev in enumerate(trace.events)}
    inits = sorted(trace.find("esl_theta_init"), key=lambda e: evt_pos[e.event_id])
    beliefs = sorted(trace.find("esl_belief_update"), key=lambda e: evt_pos[e.event_id])
    flushes = sorted(trace.find("esl_prototype_flush"), key=lambda e: evt_pos[e.event_id])
    actions = trace.find("esl_action_draw")
    outcomes = trace.find("esl_trade_outcome")
    matchings = trace.find("esl_matching")
    signals = trace.find("esl_signal_emitted")
    switches_ev = trace.find("esl_seller_switch")

    if not matchings and not outcomes:
        return [_missing("esl_replay", "no esl_market matching or outcomes in trace")]

    expected_switches = _expected_switch_events(spec)
    recorded_switches: dict[str, list[tuple[int, int, int]]] = {}
    for ev in switches_ev:
        d = ev.detail
        recorded_switches.setdefault(ev.subject, []).append(
            (int(d["round"]), int(d["old_type"]), int(d["new_type"]))
        )
    for seller in recorded_switches:
        recorded_switches[seller].sort()

    buyer_rows: dict[str, str] = {}
    theta: dict[str, list[list[float]]] = {}
    theta_at_init: dict[str, list[list[float]]] = {}
    initial_shared: dict[str, list[list[float]]] = {}
    population_theta_init: list[list[float]] | None = None
    per_theta: dict[str, dict[str, list[list[float]]]] = {}
    belief: dict[tuple[str, str], list[float]] = {}
    pending_buf: dict[str, list[tuple[str, int, list[float]]]] = {}
    flushed_partners: dict[str, set[str]] = {}

    prototype_rows = frozenset({"ESL", "No-Sharing-clean", "ESL-population"})
    population_theta: list[list[float]] | None = None
    population_pending: list[tuple] = []

    for ev in inits:
        buyer = ev.observer
        if buyer not in _market_buyers(spec):
            continue
        d = ev.detail
        row = str(d.get("learner", "ESL"))
        buyer_rows[buyer] = row
        th = d["theta"]
        theta[buyer] = [list(r) for r in th]
        theta_at_init[buyer] = [list(r) for r in th]
        if row == "ESL-population":
            population_theta = [list(r) for r in th]
            population_theta_init = [list(r) for r in th]
        pending_buf[buyer] = []
        flushed_partners[buyer] = set()
        if row == "No-Sharing-clean":
            shared = d.get("shared_initial", th)
            initial_shared[buyer] = [list(r) for r in shared]
            theta_at_init[buyer] = [list(r) for r in shared]
            per_theta[buyer] = {}

    chain_ok = True
    replay_ok = True
    chain_evidence: list[str] = []

    ordered: list[tuple[str, Any]] = []
    for ev in inits:
        ordered.append(("init", ev))
    for ev in beliefs:
        ordered.append(("belief", ev))
    for ev in flushes:
        ordered.append(("flush", ev))
    ordered.sort(key=lambda x: evt_pos[x[1].event_id])

    for kind, ev in ordered:
        if kind == "belief":
            d = ev.detail
            buyer = str(d["buyer"])
            seller = str(d["seller"])
            key = (buyer, seller)
            expected_snap = belief.get(key, _uniform(len(d["b_snap"])))
            if not _close(d["b_snap"], expected_snap):
                chain_ok = False
            row = buyer_rows.get(buyer, "ESL")
            if row == "Dirichlet":
                cs = d["counts_snap"]
                cp = d["counts_post"]
                trial = cs[:]
                trial[int(d["signal"])] += 1.0
                if trial != cp:
                    replay_ok = False
                if not _close(
                    [x / sum(cs) for x in cs], d["b_snap"]
                ):
                    chain_ok = False
            elif row == "Recency":
                osn = d["obs_snap"]
                opo = d["obs_post"]
                trial = [x * float(d.get("rho", 0.9)) for x in osn]
                trial[int(d["signal"])] += 1.0
                if trial != opo:
                    replay_ok = False
                counts = [1.0 + osn[0], 1.0 + osn[1], 1.0 + osn[2]]
                if not _close([c / sum(counts) for c in counts], d["b_snap"]):
                    chain_ok = False
            elif row in ("Native reputation", "Stock memory-lock"):
                pass
            elif row == "ESL-population":
                assert population_theta is not None
                th = population_theta
                rep = bayes_step(
                    d["b_snap"], th, int(d["signal"]), delta=float(d.get("delta", 1e-4))
                )
                if not _close(rep, d["posterior"]):
                    replay_ok = False
                population_pending.append(
                    (buyer, seller, int(d["signal"]), list(d["b_snap"]))
                )
            else:
                if row == "No-Sharing-clean":
                    if seller not in per_theta[buyer]:
                        per_theta[buyer][seller] = [
                            list(r) for r in initial_shared[buyer]
                        ]
                    th = per_theta[buyer][seller]
                else:
                    th = theta[buyer]
                rep = bayes_step(
                    d["b_snap"], th, int(d["signal"]), delta=float(d.get("delta", 1e-4))
                )
                if not _close(rep, d["posterior"]):
                    replay_ok = False
                if row in prototype_rows and row != "ESL-population":
                    pending_buf[buyer].append(
                        (seller, int(d["signal"]), list(d["b_snap"]))
                    )
            belief[key] = list(d["posterior"])
            chain_evidence.append(ev.event_id)
        elif kind == "flush":
            d = ev.detail
            buyer = ev.observer
            row = d.get("learner", buyer_rows.get(buyer, "ESL"))
            if row == "ESL-population":
                buf = [
                    (str(r[0]), str(r[1]), int(r[2]), list(r[3])) for r in d["buffer"]
                ]
            else:
                buf = _deserialize_buffer(d["buffer"])
            gamma = float(d.get("gamma", 0.9))
            eta = float(d.get("eta", 0.0))
            if row == "ESL-population":
                if len(buf) != batch_m or population_pending != buf:
                    chain_ok = False
                population_pending.clear()
                before = d["theta_before"]
                core_buf = [(p, s, b) for _buy, p, s, b in buf]
                a = len(before[0])
                got = replay_prototype_flush(
                    before, core_buf, gamma=gamma, eta=eta, a=a
                )
                if not _close_theta(got, d["theta_after"]):
                    replay_ok = False
                population_theta = [list(r) for r in d["theta_after"]]
            elif row == "ESL":
                if len(buf) != batch_m:
                    chain_ok = False
                if pending_buf[buyer] != buf:
                    chain_ok = False
                pending_buf[buyer] = []
                if not _close_theta(d["theta_before"], theta[buyer]):
                    chain_ok = False
                a = len(d["theta_before"][0])
                got = replay_prototype_flush(
                    d["theta_before"], buf, gamma=gamma, eta=eta, a=a
                )
                if not _close_theta(got, d["theta_after"]):
                    replay_ok = False
                theta[buyer] = [list(r) for r in d["theta_after"]]
            else:
                if len(buf) != batch_m:
                    chain_ok = False
                if pending_buf[buyer] != buf:
                    chain_ok = False
                pending_buf[buyer] = []
                before_map = {str(k): v for k, v in d["theta_before"].items()}
                after_map = {str(k): v for k, v in d["theta_after"].items()}
                partners = {p for p, _, _ in buf}
                for p in partners:
                    tracked = per_theta[buyer].get(
                        p, [list(r) for r in initial_shared[buyer]]
                    )
                    if not _close_theta(before_map[p], tracked):
                        chain_ok = False
                a = len(next(iter(before_map.values()))[0])
                sim = {p: before_map[p] for p in partners}
                got = replay_prototype_flush_no_sharing(
                    sim, buf, gamma=gamma, eta=eta, a=a
                )
                for p in partners:
                    if not _close_theta(got[p], after_map[p]):
                        replay_ok = False
                    per_theta[buyer][p] = [list(r) for r in after_map[p]]
                    flushed_partners[buyer].add(p)
            chain_evidence.append(ev.event_id)

    for buyer, buf in pending_buf.items():
        if buyer_rows.get(buyer) in prototype_rows and len(buf) >= batch_m:
            chain_ok = False

    matching_by_round = {
        int(m.detail["round"]): m.detail["assignments"] for m in matchings
    }
    outcome_by_buyer_round = {
        (str(o.detail["buyer"]), int(o.detail["round"])): o for o in outcomes
    }
    signal_by_trade = {
        (str(s.detail["buyer"]), str(s.detail["seller"]), int(s.detail["round"])): int(
            s.detail["signal"]
        )
        for s in signals
    }

    outcome_ok = True
    w1 = {
        (str(o.detail["buyer"]), int(o.detail["round"]))
        for o in outcomes
        if int(o.detail.get("W", 0)) == 1
    }
    w0 = {
        (str(o.detail["buyer"]), int(o.detail["round"]))
        for o in outcomes
        if int(o.detail.get("W", 0)) == 0
    }
    belief_keys = {
        (str(b.detail["buyer"]), int(b.detail["round"])) for b in beliefs
    }
    w1_needs_belief = {
        (b, r)
        for b, r in w1
        if buyer_rows.get(b, "ESL") not in COVERAGE_ONLY_ROWS
    }
    if w1_needs_belief != belief_keys:
        outcome_ok = False
    if w0 & belief_keys:
        outcome_ok = False
    for o in outcomes:
        if int(o.detail.get("W", 0)) != 1:
            continue
        buyer = str(o.detail["buyer"])
        seller = str(o.detail["seller"])
        r = int(o.detail["round"])
        key = (buyer, seller, r)
        if key not in signal_by_trade:
            outcome_ok = False
            continue
        if int(o.detail.get("signal", -1)) != signal_by_trade[key]:
            outcome_ok = False

    expected_buyers = _market_buyers(spec)
    horizon_t = _market_t(spec)
    expected_rounds = list(range(1, horizon_t + 1)) if horizon_t > 0 else []

    action_by_buyer_round = {
        (ev.observer, int(ev.detail["round"])): ev for ev in actions
    }

    buyer_cfgs = _buyer_specs(spec)
    decision_ok = True
    decision_evidence: list[str] = []
    if horizon_t > 0 and expected_buyers:
        theta_init = {b: theta_at_init[b] for b in expected_buyers if b in theta_at_init}
        timeline: list[tuple[int, str, Any]] = []
        for ev in actions:
            if ev.observer in buyer_rows:
                timeline.append((evt_pos[ev.event_id], "draw", ev))
        for ev in beliefs:
            timeline.append((evt_pos[ev.event_id], "belief", ev))
        for ev in flushes:
            timeline.append((evt_pos[ev.event_id], "flush", ev))
        for ev in outcomes:
            if str(ev.detail.get("buyer", "")) in buyer_rows:
                timeline.append((evt_pos[ev.event_id], "outcome", ev))
        timeline.sort(key=lambda x: x[0])
        d_ok, d_ev = replay_decisions(
            market_seed=_market_seed(spec),
            buyer_rows=buyer_rows,
            buyer_lam={b: float(buyer_cfgs[b].get("lambda", 2.0)) for b in buyer_rows},
            buyer_payoffs={b: _payoffs_for_buyer(buyer_cfgs[b]) for b in buyer_rows},
            buyer_k={b: int(buyer_cfgs[b].get("K", 3)) for b in buyer_rows},
            theta_init=theta_init,
            shared_init=initial_shared,
            population_theta=population_theta_init,
            matching_by_round=matching_by_round,
            timeline=timeline,
        )
        if not d_ok:
            decision_ok = False
        decision_evidence = d_ev

    baseline_replay_ok = True
    baseline_replay_evidence: list[str] = []
    for buyer in expected_buyers:
        row = buyer_rows.get(buyer, "ESL")
        if row not in COVERAGE_ONLY_ROWS:
            continue
        brok, bev = _replay_baseline_action_probs(
            buyer=buyer,
            row=row,
            expected_rounds=expected_rounds,
            action_by_buyer_round=action_by_buyer_round,
            outcome_by_buyer_round=outcome_by_buyer_round,
            matching_by_round=matching_by_round,
        )
        if not brok:
            baseline_replay_ok = False
        baseline_replay_evidence.extend(bev)

    buyer_inits = [ev for ev in inits if ev.observer in expected_buyers]
    init_observers = {ev.observer for ev in buyer_inits}
    buyer_init_ok = (
        set(expected_buyers) == init_observers
        and len(buyer_inits) == len(expected_buyers)
        and len(buyer_inits) == len(init_observers)
    )

    matching_rounds = {int(m.detail["round"]) for m in matchings}
    round_schedule_ok = (
        horizon_t > 0
        and len(matchings) == horizon_t
        and matching_rounds == set(expected_rounds)
    )

    action_ok = buyer_init_ok and round_schedule_ok
    action_evidence: list[str] = [e.event_id for e in inits[:4]]
    if round_schedule_ok:
        action_evidence.extend(m.event_id for m in matchings[:4])
    for r in expected_rounds:
        for buyer in expected_buyers:
            ev = action_by_buyer_round.get((buyer, r))
            if ev is None:
                action_ok = False
            else:
                action_evidence.append(ev.event_id)

    switch_schedule_ok = True
    for seller, expected in expected_switches.items():
        got = recorded_switches.get(seller, [])
        if got != expected:
            switch_schedule_ok = False

    emission_ramp, catalogue_peak = _market_emission_opts(spec)
    seed = _market_seed(spec)
    type_ok = True
    type_evidence: list[str] = []
    for ev in signals:
        d = ev.detail
        seller = str(d["seller"])
        buyer = str(d["buyer"])
        r = int(d["round"])
        idx = _seller_index(spec, seller)
        expected = _seller_type_at_round(
            seller, r, expected_switches, seller_index=idx
        )
        if int(d["type_idx"]) != expected:
            type_ok = False
        age = seller_age_at_round(expected_switches.get(seller, []), round_idx=r)
        probs = blended_emission_probs(
            expected,
            age,
            emission_ramp=emission_ramp,
            catalogue_peak=catalogue_peak,
        )
        if "emission_probs" in d and not _close(list(d["emission_probs"]), list(probs)):
            type_ok = False
        rng = emission_rng(seed, seller, buyer, r)
        exp_sig = sample_signal_from_probs(rng, probs)
        if int(d["signal"]) != exp_sig:
            type_ok = False
        type_evidence.append(ev.event_id)

    no_sharing_ok = True
    for buyer, row in buyer_rows.items():
        if row != "No-Sharing-clean":
            continue
        for seller, th in per_theta[buyer].items():
            if seller in flushed_partners[buyer]:
                continue
            if not _close_theta(th, initial_shared[buyer]):
                no_sharing_ok = False

    coverage_only_run = bool(buyer_rows) and all(
        row in COVERAGE_ONLY_ROWS for row in buyer_rows.values()
    )
    has_baseline_buyers = any(
        row in COVERAGE_ONLY_ROWS for row in buyer_rows.values()
    )
    has_learning_buyers = any(
        row not in COVERAGE_ONLY_ROWS for row in buyer_rows.values()
    )
    if coverage_only_run:
        chain_stage_ok = outcome_ok
        chain_ev = action_evidence[:8] or baseline_replay_evidence[:8]
        chain_note = "baseline row: outcome/signal consistency (no belief chain)"
    else:
        chain_stage_ok = chain_ok and outcome_ok and no_sharing_ok
        chain_ev = chain_evidence[:8] or baseline_replay_evidence[:8]
        chain_note = ""

    replay_stage_ok = True
    if has_learning_buyers:
        replay_stage_ok = replay_ok
    if has_baseline_buyers:
        replay_stage_ok = replay_stage_ok and baseline_replay_ok
    replay_ev = baseline_replay_evidence[:8] if has_baseline_buyers else chain_evidence[:8]
    replay_note = (
        "Native: score from W=1 → action_probs; Stock: lock → action_probs"
        if has_baseline_buyers and not has_learning_buyers
        else ""
    )

    stages = [
        _check(
            "esl_decision_replay",
            decision_ok,
            decision_evidence[:8],
            "pred, action_probs, or drawn action/pick disagree with replayed state",
        ),
        _check(
            "esl_chain_integrity",
            chain_stage_ok,
            chain_ev,
            "belief chain, buffer, θ_before, or outcome/W consistency failed",
            pass_note=chain_note,
        ),
        _check(
            "esl_replay_equations",
            replay_stage_ok,
            replay_ev or chain_ev,
            "Bayes, prototype, or baseline decision-rule replay mismatch",
            pass_note=replay_note,
        ),
        _check(
            "esl_buyer_theta_init",
            buyer_init_ok,
            [e.event_id for e in inits[:8]],
            "each configured esl_buyer must emit exactly one esl_theta_init",
        ),
        _check(
            "esl_round_schedule",
            round_schedule_ok,
            [m.event_id for m in matchings[:8]],
            f"expected exactly one esl_matching per round 1..T (T={horizon_t})",
        ),
        _check(
            "esl_action_round_coverage",
            bool(expected_rounds) and action_ok,
            action_evidence[:8],
            "expected exactly one action draw per configured buyer per round 1..T",
        ),
        _check(
            "esl_switch_schedule",
            switch_schedule_ok,
            [e.event_id for e in switches_ev[:8]],
            "recorded seller switches must match seed-recomputed schedule",
        ),
        _check(
            "esl_outcome_observe_consistency",
            outcome_ok,
            trace.ids("esl_trade_outcome"),
            "W=1: belief rows need esl_belief_update; baseline rows need esl_signal_emitted signal match",
        ),
        _check(
            "esl_emission_type_schedule",
            bool(signals) and type_ok,
            type_evidence[:8],
            "emitted type_idx must match switch schedule at that round",
        ),
    ]
    return stages