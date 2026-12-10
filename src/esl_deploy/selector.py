# SPDX-License-Identifier: Apache-2.0
"""PartnerSelector: observe / choose / rank with deployment §3 semantics."""

from __future__ import annotations

import random
from typing import Any

from esl_town.core import ESLLearner, expected_utilities, logit_draw
from esl_town.town.constants import ACTION_DIRECT, ACTION_DECLINE, PAYOFF_MODE_X
from esl_town.town.rng import derive_rng

from esl_deploy.cold_start import ColdStartTracker, is_cold
from esl_deploy.config import (
    RegimeAssertion,
    SharingMode,
    resolve_sharing_at_construct,
    sharing_label,
)
from esl_deploy.learner_factory import build_learner
from esl_deploy import state as state_mod
from esl_deploy.trace import base_trace, learner_snapshot


def _payoffs_for_mode(mode: str) -> list[list[float]]:
    if mode.upper().startswith("C"):
        u = list(PAYOFF_MODE_X[0])
        return [u, u, u]
    return [list(row) for row in PAYOFF_MODE_X]


def _logit_probs(utilities: list[float], lam: float) -> list[float]:
    import math

    if lam == 0.0:
        n = len(utilities)
        return [1.0 / n] * n
    z = [lam * u for u in utilities]
    m = max(z)
    w = [math.exp(v - m) for v in z]
    s = sum(w)
    return [wi / s for wi in w]


class PartnerSelector:
    """Mode-C slate pick is the trade action (direct); no follow-on action draw (A2)."""

    def __init__(
        self,
        *,
        seed: int,
        buyer_name: str,
        sharing: SharingMode | str = SharingMode.OFF,
        regime: RegimeAssertion | dict[str, Any] | None = None,
        cold_start_n: int = 5,
        fallback_action: str = "decline",
        mode: str = "X",
        lambda_: float = 2.0,
    ) -> None:
        if isinstance(sharing, str):
            sharing = SharingMode(sharing)
        reg_obj: RegimeAssertion | None = None
        if regime is not None:
            reg_obj = (
                regime
                if isinstance(regime, RegimeAssertion)
                else RegimeAssertion.from_dict(regime)
            )
        self._sharing = resolve_sharing_at_construct(sharing, reg_obj)
        self._regime = reg_obj.to_dict() if reg_obj is not None else None
        self._cold_start_n = int(cold_start_n)
        self._fallback_action = str(fallback_action)
        self._mode = "C" if str(mode).upper().startswith("C") else "X"
        self._seed = int(seed)
        self._buyer_name = str(buyer_name)
        self._lam = float(lambda_)
        self._payoffs = _payoffs_for_mode(self._mode)
        self._learner = build_learner(
            seed=self._seed, buyer_name=self._buyer_name, sharing=self._sharing
        )
        self._action_rng: random.Random = derive_rng(
            self._seed, "buyer_action", self._buyer_name
        )
        self._cold = ColdStartTracker()
        self._seen: set[str] = set()
        self._label = sharing_label(self._sharing)

    @property
    def sharing_mode(self) -> SharingMode:
        return self._sharing

    def register_opportunities(self, partners: list[str]) -> None:
        self._cold.register([str(p) for p in partners])

    def observe(
        self, partner: str, signal: int, outcome_id: str
    ) -> dict[str, Any]:
        partner = str(partner)
        oid = str(outcome_id)
        snap = learner_snapshot(self._learner, partner)
        if oid in self._seen:
            return base_trace(
                sharing_label=self._label,
                sharing_mode=self._sharing.value,
                partner=partner,
                extra={
                    **snap,
                    "outcome_id": oid,
                    "marker": "duplicate_ignored",
                    "observed": False,
                },
            )
        self._seen.add(oid)
        self._cold.observe(partner, int(signal))
        self._learner.observe(partner, int(signal))
        post = learner_snapshot(self._learner, partner)
        return base_trace(
            sharing_label=self._label,
            sharing_mode=self._sharing.value,
            partner=partner,
            extra={
                **post,
                "outcome_id": oid,
                "signal": int(signal),
                "observed": True,
            },
        )

    def _cold_trace(
        self, partner: str, action: int, *, slate_fallback: bool = False
    ) -> dict[str, Any]:
        snap = learner_snapshot(self._learner, partner)
        extra: dict[str, Any] = {
            **snap,
            "action": int(action),
            "draw": None,
            "marker": "fallback: cold_start",
            "slate_fallback": slate_fallback,
        }
        if self._mode == "C":
            extra["mode_c_action"] = int(action)
        return base_trace(
            sharing_label=self._label,
            sharing_mode=self._sharing.value,
            partner=partner,
            extra=extra,
        )

    def choose_action(self, partner: str) -> tuple[int, dict[str, Any]]:
        """Mode-X action draw only; not used after a mode-C pick (A2)."""
        partner = str(partner)
        if is_cold(self._cold.count(partner), self._cold_start_n):
            action = self._cold.decline_or_native_action(
                partner, fallback_action=self._fallback_action
            )
            return action, self._cold_trace(partner, action)
        pred = list(self._learner.predict(partner))
        utils = expected_utilities(pred, self._payoffs)
        action = logit_draw(utils, self._lam, self._action_rng)
        probs = _logit_probs(utils, self._lam)
        snap = learner_snapshot(self._learner, partner)
        trace = base_trace(
            sharing_label=self._label,
            sharing_mode=self._sharing.value,
            partner=partner,
            extra={
                **snap,
                "predictive": pred,
                "action": int(action),
                "action_probs": probs,
                "draw": "logit",
            },
        )
        return int(action), trace

    def choose_partner(
        self, candidates: list[str], fallback_partner: str
    ) -> tuple[str, dict[str, Any]]:
        """Slate pick is direct trade (ACTION_DIRECT); consumes one action RNG draw."""
        cands = [str(c) for c in candidates]
        fallback_partner = str(fallback_partner)
        if any(
            is_cold(self._cold.count(c), self._cold_start_n) for c in cands
        ):
            action = self._cold.decline_or_native_action(
                fallback_partner, fallback_action=self._fallback_action
            )
            trace = self._cold_trace(
                fallback_partner, action, slate_fallback=True
            )
            trace["candidates"] = cands
            trace["picked_seller"] = fallback_partner
            trace["picked_index"] = None
            return fallback_partner, trace
        direct_pay = [self._payoffs[0]] * 3
        pick_utils = [
            expected_utilities(self._learner.predict(s), direct_pay)[0]
            for s in cands
        ]
        cand_pred = {c: list(self._learner.predict(c)) for c in cands}
        pick = logit_draw(pick_utils, self._lam, self._action_rng)
        probs = _logit_probs(pick_utils, self._lam)
        seller = cands[pick]
        snap = learner_snapshot(self._learner, seller)
        trace = base_trace(
            sharing_label=self._label,
            sharing_mode=self._sharing.value,
            partner=seller,
            extra={
                **snap,
                "candidates": cands,
                "candidate_pred": cand_pred,
                "picked_seller": seller,
                "picked_index": int(pick),
                "action_probs": probs,
                "mode": "C",
                "mode_c_action": ACTION_DIRECT,
                "action": ACTION_DIRECT,
                "draw": "logit",
            },
        )
        return seller, trace

    def rank(self, candidates: list[str]) -> list[str]:
        direct_pay = [self._payoffs[0]] * 3
        keyed = [
            (
                expected_utilities(self._learner.predict(s), direct_pay)[0],
                s,
            )
            for s in candidates
        ]
        keyed.sort(key=lambda x: (-x[0], x[1]))
        return [s for _, s in keyed]

    def to_state(self) -> str:
        scores = getattr(self._cold._native, "_score", {})
        return state_mod.pack_state(
            sharing_mode=self._sharing.value,
            regime=self._regime,
            cold_start_n=self._cold_start_n,
            fallback_action=self._fallback_action,
            mode=self._mode,
            seed=self._seed,
            buyer_name=self._buyer_name,
            lambda_=self._lam,
            action_rng_state=self._action_rng.getstate(),
            seen_outcome_ids=sorted(self._seen),
            opportunity_counts=self._cold.opportunity_counts,
            native_scores={str(k): int(v) for k, v in scores.items()},
            learner=self._learner,
        )

    @classmethod
    def from_state(cls, blob: str) -> PartnerSelector:
        data = state_mod.unpack_state(blob)
        if data["sharing_mode"] == SharingMode.ASSERTED.value:
            if data.get("regime") is None:
                raise ValueError("asserted state missing regime")
            resolve_sharing_at_construct(
                SharingMode.ASSERTED, RegimeAssertion.from_dict(data["regime"])
            )
        sel = cls(
            seed=int(data["seed"]),
            buyer_name=str(data["buyer_name"]),
            sharing=SharingMode(data["sharing_mode"]),
            regime=data.get("regime"),
            cold_start_n=int(data["cold_start_n"]),
            fallback_action=str(data["fallback_action"]),
            mode=str(data["mode"]),
            lambda_=float(data["lambda"]),
        )
        sel._learner = data["learner"]
        sel._action_rng.setstate(data["action_rng_state"])
        sel._seen = set(data["seen_outcome_ids"])
        sel._cold.opportunity_counts = dict(data["opportunity_counts"])
        for partner, score in data.get("native_scores", {}).items():
            sel._cold._native._score[partner] = int(score)
        return sel