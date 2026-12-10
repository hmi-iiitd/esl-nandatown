# SPDX-License-Identifier: Apache-2.0
"""NANDA Town roles for ESL market simulation."""

from __future__ import annotations

from typing import Any

from nandatown.sim.agents import SimAgent, role

from esl_town.core import expected_utilities, logit_draw
from esl_town.town.constants import (
    ACTION_DECLINE,
    ACTION_DIRECT,
    PAYOFF_MODE_X,
    SIGNAL_NAMES,
)
from esl_town.population import PopulationDictionary
from esl_town.town.learners import LOGIT_ROWS, make_learner
from esl_town.town.rng import derive_rng
from esl_town.town.schedule import (
    assignment_for_round,
    blended_emission_probs,
    emission_rng,
    initial_type_for_seller,
    precompute_switches,
    sample_signal_from_probs,
    switch_rng_for_seller,
)


def _logit_probs(utilities: list[float], lam: float) -> list[float]:
    if lam == 0.0:
        n = len(utilities)
        return [1.0 / n] * n
    import math

    z = [lam * u for u in utilities]
    m = max(z)
    w = [math.exp(v - m) for v in z]
    s = sum(w)
    return [x / s for x in w]


def _payoffs_for_mode(mode: str, config: dict[str, Any]) -> list[list[float]]:
    if mode == "C":
        u = config.get("payoff_direct", PAYOFF_MODE_X[0])
        return [list(u), list(u), list(u)]
    custom = config.get("payoffs")
    if custom:
        return [list(row) for row in custom]
    return [list(row) for row in PAYOFF_MODE_X]


@role("esl_seller")
class ESLSeller(SimAgent):
    def on_start(self) -> None:
        self.seller_index = int(self.config.get("seller_index", 1))
        self.type_idx = initial_type_for_seller(self.seller_index)
        self._seed = int(self.config["market_seed"])
        self._emission_age = 0
        self._emission_ramp: int | None = None
        self._catalogue_peak: float | None = None
        self.api.register([f"esl.sell.{self.name}"])

    def handle_esl_seller_context(self, msg: dict[str, Any]) -> None:
        body = msg["body"]
        self._emission_age = int(body.get("age", 0))
        ramp = body.get("emission_ramp")
        self._emission_ramp = int(ramp) if ramp is not None else None
        cat = body.get("catalogue_peak")
        self._catalogue_peak = float(cat) if cat is not None else None

    def handle_esl_set_type(self, msg: dict[str, Any]) -> None:
        self.type_idx = int(msg["body"]["type_idx"])
        self._emission_age = 0

    def handle_esl_trade_request(self, msg: dict[str, Any]) -> None:
        body = msg["body"]
        buyer = str(body["buyer"])
        round_idx = int(body["round"])
        rng = emission_rng(self._seed, self.name, buyer, round_idx)
        probs = blended_emission_probs(
            self.type_idx,
            self._emission_age,
            emission_ramp=self._emission_ramp,
            catalogue_peak=self._catalogue_peak,
        )
        signal = sample_signal_from_probs(rng, probs)
        self.api.observe(
            "esl_signal_emitted",
            self.name,
            {
                "buyer": buyer,
                "seller": self.name,
                "round": round_idx,
                "signal": signal,
                "signal_name": SIGNAL_NAMES[signal],
                "type_idx": self.type_idx,
                "emission_probs": list(probs),
                "emission_age": self._emission_age,
            },
        )
        self.api.reply(
            msg,
            "esl_trade_response",
            {"signal": signal, "signal_name": SIGNAL_NAMES[signal]},
        )


@role("esl_dictionary")
class ESLDictionary(SimAgent):
    """Shared θ for ESL-population (one per run)."""

    def on_start(self) -> None:
        c = self.config
        self.population = PopulationDictionary(
            seed=int(c["market_seed"]),
            k=int(c.get("K", 3)),
            a=int(c.get("A", 3)),
            delta=float(c.get("delta", 1e-4)),
            m=int(c.get("M", 2)),
            gamma=float(c.get("gamma", 0.9)),
            eta=float(c.get("eta", 0.0)),
        )
        self.api.register(["esl.dictionary"])


@role("esl_buyer")
class ESLBuyer(SimAgent):
    def on_start(self) -> None:
        self.market_seed = int(self.config["market_seed"])
        self.mode = str(self.config.get("mode", "X")).upper()
        if self.mode.startswith("C"):
            self.mode = "C"
        else:
            self.mode = "X"
        self.row = str(self.config.get("learner", "ESL"))
        self.lam = float(self.config.get("lambda", 2.0))
        self.learner = make_learner(
            self.config,
            seed=self.market_seed,
            buyer_name=self.name,
            engine=self.api._engine,
        )
        self._action_rng = derive_rng(self.market_seed, "buyer_action", self.name)
        self.payoffs = _payoffs_for_mode(self.mode, self.config)
        self._round_msg: dict[str, Any] | None = None
        self._pending_trade: tuple[int, str, int] | None = None
        self.api.register(["esl.buy"])
        self._emit_theta_init()

    def _emit_theta_init(self) -> None:
        row = self.row
        if row == "No-Sharing-clean":
            shared = self.learner.get_shared_theta()
            payload = {"learner": row, "theta": shared, "shared_initial": shared}
        elif row in ("ESL", "Fixed-K", "ESL-population"):
            payload = {"learner": row, "theta": self.learner.get_theta()}
        elif row in LOGIT_ROWS:
            # Dirichlet / Recency: validator replays counts, not θ.
            k = int(self.config.get("K", 3))
            uniform = [[1.0 / k] * k] * k
            payload = {"learner": row, "theta": uniform, "baseline": True}
        else:
            payload = {"learner": row, "theta": [[0.0, 0.0, 0.0]] * 3, "baseline": True}
        self.api.observe("esl_theta_init", self.name, payload)

    def _emit_learning_update(
        self, round_idx: int, seller: str, action: int, signal: int
    ) -> None:
        from esl_town.baselines import DirichletLearner, RecencyLearner

        row = self.row
        if row not in LOGIT_ROWS or row in ("Native reputation", "Stock memory-lock"):
            return
        b_snap = self.learner.get_belief(seller)
        detail: dict[str, Any] = {
            "round": round_idx,
            "buyer": self.name,
            "seller": seller,
            "action": action,
            "signal": signal,
            "b_snap": b_snap,
            "delta": getattr(self.learner, "delta", 0.0),
            "learner": row,
        }
        if isinstance(self.learner, DirichletLearner):
            detail["counts_snap"] = list(self.learner._counts[seller])
        if isinstance(self.learner, RecencyLearner):
            detail["obs_snap"] = list(self.learner._obs[seller])
            detail["rho"] = self.learner.rho
        self.learner.observe(seller, signal)
        detail["posterior"] = self.learner.get_belief(seller)
        if isinstance(self.learner, DirichletLearner):
            detail["counts_post"] = list(self.learner._counts[seller])
        if isinstance(self.learner, RecencyLearner):
            detail["obs_post"] = list(self.learner._obs[seller])
        self.api.observe("esl_belief_update", self.name, detail)
        flush = getattr(self.learner, "last_prototype_flush", None)
        if flush:
            self.api.observe(
                "esl_prototype_flush",
                self.name,
                {"round": round_idx, "buyer": self.name, **flush},
            )

    def handle_esl_round(self, msg: dict[str, Any]) -> None:
        self._round_msg = msg
        body = msg["body"]
        round_idx = int(body["round"])
        assignment = body["assignment"]
        if assignment["mode"] == "X":
            seller = str(assignment["assigned"])
            if self.row == "Native reputation":
                action, probs = self.learner.mode_x_action(seller)
            elif self.row in LOGIT_ROWS:
                pred = self.learner.predict(seller)
                utils = expected_utilities(pred, self.payoffs)
                action = logit_draw(utils, self.lam, self._action_rng)
                probs = _logit_probs(utils, self.lam)
            else:
                raise RuntimeError(f"unsupported row {self.row} in mode X")
            draw_detail: dict[str, Any] = {
                "round": round_idx,
                "mode": "X",
                "seller": seller,
                "action": action,
                "action_probs": probs,
                "learner": self.row,
            }
            if self.row in LOGIT_ROWS and self.row not in (
                "Native reputation",
                "Stock memory-lock",
            ):
                draw_detail["pred"] = list(pred)
            self.api.observe("esl_action_draw", self.name, draw_detail)
            if action == ACTION_DECLINE:
                self.api.observe(
                    "esl_trade_outcome",
                    self.name,
                    {
                        "round": round_idx,
                        "buyer": self.name,
                        "seller": seller,
                        "action": action,
                        "observed": False,
                        "W": 0,
                    },
                )
                self.api.reply(msg, "esl_round_done", {"buyer": self.name, "round": round_idx})
                self._round_msg = None
                return
            self.api.send(
                seller,
                "esl_trade_request",
                {"buyer": self.name, "round": round_idx},
            )
            self._pending_trade = (round_idx, seller, action)
            return

        candidates = [str(c) for c in assignment["candidates"]]
        if self.row == "Stock memory-lock":
            pick, probs = self.learner.pick(candidates, self._action_rng)
            seller = candidates[pick]
        elif self.row == "Native reputation":
            pick, probs = self.learner.mode_c_pick(candidates, self._action_rng)
            seller = candidates[pick]
        else:
            direct_pay = [self.payoffs[0]] * 3
            pick_utils = [
                expected_utilities(self.learner.predict(s), direct_pay)[0]
                for s in candidates
            ]
            pick = logit_draw(pick_utils, self.lam, self._action_rng)
            seller = candidates[pick]
            probs = _logit_probs(pick_utils, self.lam)
            cand_pred = {c: list(self.learner.predict(c)) for c in candidates}
        draw_c: dict[str, Any] = {
            "round": round_idx,
            "mode": "C",
            "candidates": candidates,
            "picked_seller": seller,
            "picked_index": pick,
            "action_probs": probs,
            "learner": self.row,
        }
        if self.row in LOGIT_ROWS and self.row not in (
            "Native reputation",
            "Stock memory-lock",
        ):
            draw_c["candidate_pred"] = cand_pred
        self.api.observe("esl_action_draw", self.name, draw_c)
        self.api.send(
            seller,
            "esl_trade_request",
            {"buyer": self.name, "round": round_idx},
        )
        self._pending_trade = (round_idx, seller, ACTION_DIRECT)

    def handle_esl_trade_response(self, msg: dict[str, Any]) -> None:
        signal = int(msg["body"]["signal"])
        round_idx, seller, action = self._pending_trade
        if self.row in LOGIT_ROWS:
            self._emit_learning_update(round_idx, seller, action, signal)
        elif self.row == "Native reputation":
            self.learner.observe(seller, signal)
        elif self.row == "Stock memory-lock":
            self.learner.observe(seller, signal)
        self.api.observe(
            "esl_trade_outcome",
            self.name,
            {
                "round": round_idx,
                "buyer": self.name,
                "seller": seller,
                "action": action,
                "signal": signal,
                "observed": True,
                "W": 1,
            },
        )
        if self._round_msg is not None:
            self.api.reply(
                self._round_msg,
                "esl_round_done",
                {"buyer": self.name, "round": round_idx},
            )
            self._round_msg = None


@role("esl_market")
class ESLMarket(SimAgent):
    """Scenario driver: reads seller configs via engine; emits switch facts as town."""

    def on_start(self) -> None:
        c = self.config
        self._seed = int(self.config["market_seed"])
        self.T = int(c.get("T", 200))
        self.I = int(c.get("switch_interval", 50))
        self.h = float(c.get("switch_hazard", 0.0))
        self.mode = str(c.get("mode", "X")).upper()
        self._buyers: list[str] = sorted(c.get("buyers", []))
        self._sellers: list[str] = sorted(c.get("sellers", []))
        self.J = len(self._sellers)
        self.n_candidates = int(c.get("n_candidates", 3))
        self._emission_ramp = c.get("emission_ramp")
        if self._emission_ramp is not None:
            self._emission_ramp = int(self._emission_ramp)
        cat = c.get("catalogue_peak")
        self._catalogue_peak = float(cat) if cat is not None else None
        self._round = 0
        self._seller_ages: dict[str, int] = {}
        self._switch_events: dict[str, list[tuple[int, int, int]]] = {}
        for seller in self._sellers:
            agent = self.api._engine.agents[seller]
            idx = int(agent.config.get("seller_index", 1))
            init_t = initial_type_for_seller(idx)
            rng = switch_rng_for_seller(self._seed, seller)
            self._switch_events[seller] = precompute_switches(
                rng,
                t_max=self.T,
                interval_i=self.I,
                hazard_h=self.h,
                initial_type=init_t,
            )
            self.api.send(seller, "esl_set_type", {"type_idx": init_t})
            self._seller_ages[seller] = 0
        self._pending_buyers: set[str] = set()
        self.api.register(["esl.market"])
        self.api.later(0.0, self._start_round_1)

    def _start_round_1(self) -> None:
        self._run_round(1)

    def _run_round(self, t: int) -> None:
        if t > self.T:
            return
        self._round = t
        eng = self.api._engine
        for seller in self._sellers:
            for st, old, new in self._switch_events.get(seller, []):
                if st == t:
                    self._seller_ages[seller] = 0
                    eng.emit(
                        "town",
                        "esl_seller_switch",
                        seller,
                        {
                            "round": t,
                            "seller": seller,
                            "old_type": old,
                            "new_type": new,
                        },
                    )
                    self.api.send(seller, "esl_set_type", {"type_idx": new})
        for seller in self._sellers:
            self.api.send(
                seller,
                "esl_seller_context",
                {
                    "age": self._seller_ages.get(seller, 0),
                    "emission_ramp": self._emission_ramp,
                    "catalogue_peak": self._catalogue_peak,
                },
            )
        assign = assignment_for_round(
            self._seed,
            round_idx=t,
            mode=self.mode,
            buyers=self._buyers,
            sellers=self._sellers,
            n_candidates=self.n_candidates,
        )
        self.api.observe(
            "esl_matching",
            "town",
            {
                "round": t,
                "mode": self.mode,
                "J": self.J,
                "n_candidates": self.n_candidates,
                "assignments": assign,
            },
        )
        self._pending_buyers = set(self._buyers)
        for buyer in self._buyers:
            self.api.send(
                buyer,
                "esl_round",
                {"round": t, "assignment": assign[buyer]},
            )

    def handle_esl_round_done(self, msg: dict[str, Any]) -> None:
        buyer = str(msg["body"]["buyer"])
        self._pending_buyers.discard(buyer)
        if not self._pending_buyers:
            for seller in self._sellers:
                self._seller_ages[seller] = self._seller_ages.get(seller, 0) + 1
            nxt = self._round + 1
            self.api.later(1.0, lambda n=nxt: self._run_round(n))