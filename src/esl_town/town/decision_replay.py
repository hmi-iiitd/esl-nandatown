# SPDX-License-Identifier: Apache-2.0
"""Replay buyer decisions for esl_decision_replay (validator)."""

from __future__ import annotations

import math
import random
from typing import Any

from esl_town.town.learners import LOGIT_ROWS
from esl_town.town.rng import derive_rng

DECISION_TOL = 1e-12
COVERAGE_ONLY = frozenset({"Native reputation", "Stock memory-lock"})


def _close(a: list[float], b: list[float], tol: float = DECISION_TOL) -> bool:
    return len(a) == len(b) and all(abs(x - y) <= tol for x, y in zip(a, b))


def _logit_probs(utilities: list[float], lam: float) -> list[float]:
    if lam == 0.0:
        n = len(utilities)
        return [1.0 / n] * n
    z = [lam * u for u in utilities]
    m = max(z)
    w = [math.exp(v - m) for v in z]
    s = sum(w)
    return [wi / s for wi in w]


def _eu(predictive: list[float], payoff_matrix: list[list[float]]) -> list[float]:
    return [
        sum(payoff_matrix[a][s] * predictive[s] for s in range(len(predictive)))
        for a in range(len(payoff_matrix))
    ]


def _inverse_cdf(probs: list[float], r: float) -> int:
    acc = 0.0
    for i, p in enumerate(probs):
        acc += p
        if r <= acc:
            return i
    return len(probs) - 1


def _native_probs_x(score: int) -> list[float]:
    return [1.0, 0.0, 0.0] if score >= 0 else [0.0, 0.0, 1.0]


def _native_action_x(score: int) -> int:
    return 0 if score >= 0 else 2


def _native_probs_c(scores: dict[str, int], candidates: list[str]) -> list[float]:
    vals = [scores.get(c, 0) for c in candidates]
    best = max(vals)
    tied = [i for i, v in enumerate(vals) if v == best]
    probs = [0.0] * len(candidates)
    w = 1.0 / len(tied)
    for i in tied:
        probs[i] = w
    return probs


def _native_pick_c(scores: dict[str, int], candidates: list[str], rng: random.Random) -> int:
    vals = [scores.get(c, 0) for c in candidates]
    best = max(vals)
    tied = [i for i, v in enumerate(vals) if v == best]
    return tied[rng.randrange(len(tied))]


def _stock_probs(*, locked: str | None, seen: bool, candidates: list[str]) -> list[float]:
    n = len(candidates)
    if not seen or locked is None:
        return [1.0 / n] * n
    if locked in candidates:
        p = [0.0] * n
        p[candidates.index(locked)] = 1.0
        return p
    return [1.0 / n] * n


def _stock_pick(*, locked: str | None, seen: bool, candidates: list[str], rng: random.Random) -> int:
    if seen and locked is not None and locked in candidates:
        return candidates.index(locked)
    return rng.randrange(len(candidates))


def _score_delta(signal: int) -> int:
    if signal == 0:
        return 1
    if signal in (1, 2):
        return -1
    return 0


class BuyerReplayState:
    def __init__(self, row: str, *, lam: float, k: int) -> None:
        self.row = row
        self.lam = lam
        self.k = k
        self.theta: list[list[float]] | None = None
        self.initial_shared: list[list[float]] | None = None
        self.per_theta: dict[str, list[list[float]]] = {}
        self.population_theta: list[list[float]] | None = None
        self.belief: dict[str, list[float]] = {}
        self.dirichlet: dict[str, list[float]] = {}
        self.recency_obs: dict[str, list[float]] = {}
        self.native: dict[str, int] = {}
        self.stock_locked: str | None = None
        self.stock_seen = False

    def pred(self, seller: str) -> list[float]:
        row = self.row
        if row == "Dirichlet":
            c = self.dirichlet.setdefault(seller, [1.0, 1.0, 1.0])
            s = sum(c)
            return [x / s for x in c]
        if row == "Recency":
            o = self.recency_obs.setdefault(seller, [0.0, 0.0, 0.0])
            counts = [1.0 + o[0], 1.0 + o[1], 1.0 + o[2]]
            s = sum(counts)
            return [x / s for x in counts]
        from esl_town.core import predictive_distribution

        b = self.belief.get(seller, [1.0 / self.k] * self.k)
        if row == "ESL-population":
            assert self.population_theta is not None
            return predictive_distribution(b, self.population_theta)
        if row == "No-Sharing-clean":
            assert self.initial_shared is not None
            th = self.per_theta.get(seller, [list(r) for r in self.initial_shared])
            return predictive_distribution(b, th)
        assert self.theta is not None
        return predictive_distribution(b, self.theta)

    def apply_belief_update(self, seller: str, posterior: list[float]) -> None:
        self.belief[seller] = list(posterior)

    def apply_dirichlet_snap(self, seller: str, counts: list[float]) -> None:
        self.dirichlet[seller] = list(counts)

    def apply_recency_snap(self, seller: str, obs: list[float]) -> None:
        self.recency_obs[seller] = list(obs)

    def apply_w1_baseline(self, seller: str, signal: int) -> None:
        sig = int(signal)
        row = self.row
        if row == "Native reputation":
            self.native[seller] = self.native.get(seller, 0) + _score_delta(sig)
        elif row == "Stock memory-lock":
            if sig == 0 and not self.stock_seen:
                self.stock_seen = True
                self.stock_locked = seller

    def apply_flush(self, detail: dict, *, gamma: float, eta: float) -> None:
        row = self.row
        if row == "ESL-population":
            after = [list(r) for r in detail["theta_after"]]
            if self.population_theta is not None:
                self.population_theta.clear()
                self.population_theta.extend(after)
        elif row == "ESL":
            self.theta = [list(r) for r in detail["theta_after"]]
        elif row == "No-Sharing-clean":
            after_map = {str(k): v for k, v in detail["theta_after"].items()}
            for p, th in after_map.items():
                self.per_theta[p] = [list(r) for r in th]


def replay_decisions(
    *,
    market_seed: int,
    buyer_rows: dict[str, str],
    buyer_lam: dict[str, float],
    buyer_payoffs: dict[str, list[list[float]]],
    buyer_k: dict[str, int],
    theta_init: dict[str, list[list[float]]],
    shared_init: dict[str, list[list[float]]],
    population_theta: list[list[float]] | None,
    matching_by_round: dict[int, dict],
    timeline: list[tuple[int, str, Any]],
) -> tuple[bool, list[str]]:
    ok = True
    evidence: list[str] = []
    states: dict[str, BuyerReplayState] = {}
    shared_pop_theta: list[list[float]] | None = None
    if population_theta is not None:
        shared_pop_theta = [list(row) for row in population_theta]
    for buyer, row in buyer_rows.items():
        st = BuyerReplayState(row, lam=buyer_lam[buyer], k=buyer_k[buyer])
        if row == "ESL-population":
            st.population_theta = shared_pop_theta
        elif row == "No-Sharing-clean":
            st.initial_shared = shared_init.get(buyer, theta_init[buyer])
        elif row in LOGIT_ROWS:
            st.theta = [list(r) for r in theta_init[buyer]]
        states[buyer] = st
    rngs = {b: derive_rng(market_seed, "buyer_action", b) for b in buyer_rows}

    for _pos, kind, ev in timeline:
        if kind == "belief":
            d = ev.detail
            buyer = str(d["buyer"])
            seller = str(d["seller"])
            st = states[buyer]
            row = st.row
            if row == "Dirichlet":
                st.apply_dirichlet_snap(seller, list(d["counts_post"]))
            elif row == "Recency":
                st.apply_recency_snap(seller, list(d["obs_post"]))
            else:
                st.apply_belief_update(seller, list(d["posterior"]))
        elif kind == "flush":
            buyer = ev.observer
            st = states[buyer]
            st.apply_flush(ev.detail, gamma=float(ev.detail.get("gamma", 0.9)), eta=float(ev.detail.get("eta", 0.0)))
        elif kind == "outcome":
            d = ev.detail
            if int(d.get("W", 0)) != 1:
                continue
            buyer = str(d["buyer"])
            st = states[buyer]
            if st.row in COVERAGE_ONLY:
                st.apply_w1_baseline(str(d["seller"]), int(d["signal"]))
        elif kind == "draw":
            buyer = ev.observer
            d = ev.detail
            r = int(d["round"])
            st = states[buyer]
            row = st.row
            pay = buyer_payoffs[buyer]
            rng = rngs[buyer]
            mode = str(d.get("mode", "X"))
            if row in LOGIT_ROWS and row not in COVERAGE_ONLY:
                if mode == "X":
                    seller = str(d.get("seller", ""))
                    pred = st.pred(seller)
                    if not _close(pred, list(d["pred"])):
                        ok = False
                    utils = _eu(pred, pay)
                    probs = _logit_probs(utils, st.lam)
                    if not _close(probs, list(d["action_probs"])):
                        ok = False
                    if int(d["action"]) != _inverse_cdf(probs, rng.random()):
                        ok = False
                else:
                    cands = [str(c) for c in d["candidates"]]
                    direct = pay[0]
                    utils = []
                    for c in cands:
                        p = st.pred(c)
                        cmap = d.get("candidate_pred", {})
                        rec = cmap.get(c) or cmap.get(str(c))
                        if rec is None or not _close(list(rec), p):
                            ok = False
                        utils.append(sum(p[s] * direct[s] for s in range(len(p))))
                    probs = _logit_probs(utils, st.lam)
                    if not _close(probs, list(d["action_probs"])):
                        ok = False
                    pick = _inverse_cdf(probs, rng.random())
                    if int(d["picked_index"]) != pick:
                        ok = False
                    if str(d.get("picked_seller")) != cands[pick]:
                        ok = False
            elif row == "Native reputation":
                if mode == "X":
                    seller = str(
                        matching_by_round.get(r, {}).get(buyer, {}).get("assigned", d.get("seller", ""))
                    )
                    sc = st.native.get(seller, 0)
                    if not _close(_native_probs_x(sc), list(d["action_probs"])):
                        ok = False
                    if int(d["action"]) != _native_action_x(sc):
                        ok = False
                else:
                    cands = [str(c) for c in d["candidates"]]
                    if not _close(_native_probs_c(st.native, cands), list(d["action_probs"])):
                        ok = False
                    if int(d["picked_index"]) != _native_pick_c(st.native, cands, rng):
                        ok = False
            elif row == "Stock memory-lock":
                cands = [str(c) for c in d["candidates"]]
                if not _close(
                    _stock_probs(locked=st.stock_locked, seen=st.stock_seen, candidates=cands),
                    list(d["action_probs"]),
                ):
                    ok = False
                if int(d["picked_index"]) != _stock_pick(
                    locked=st.stock_locked, seen=st.stock_seen, candidates=cands, rng=rng
                ):
                    ok = False
            evidence.append(ev.event_id)
    return ok, evidence