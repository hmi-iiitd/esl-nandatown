# SPDX-License-Identifier: Apache-2.0
"""PRD §5 baseline partner models (pure Python)."""

from __future__ import annotations

import random
from typing import Hashable

from esl_town.town.constants import ACTION_DECLINE, ACTION_DIRECT, SIGNAL_DEFECT, SIGNAL_GOOD, SIGNAL_POOR


def _norm(counts: list[float]) -> list[float]:
    s = sum(counts)
    return [c / s for c in counts]


class DirichletLearner:
    """Per-partner Dirichlet(1,1,1) counts → predictive over signals."""

    def __init__(self, k: int = 3) -> None:
        self.K = k
        self.delta = 0.0
        self._counts: dict[Hashable, list[float]] = {}

    def _ensure(self, partner: Hashable) -> None:
        if partner not in self._counts:
            self._counts[partner] = [1.0, 1.0, 1.0]

    def predict(self, partner: Hashable) -> list[float]:
        self._ensure(partner)
        return _norm(self._counts[partner])

    def get_belief(self, partner: Hashable) -> list[float]:
        return self.predict(partner)

    def observe(self, partner: Hashable, signal: int) -> None:
        self._ensure(partner)
        c = self._counts[partner]
        c[int(signal)] += 1.0


class RecencyLearner:
    """Discounted counts; prior (1,1,1) stays in the undiscounted base each step."""

    def __init__(self, k: int = 3, *, rho: float = 0.9) -> None:
        self.K = k
        self.delta = 0.0
        self.rho = float(rho)
        self._obs: dict[Hashable, list[float]] = {}

    def _ensure(self, partner: Hashable) -> None:
        if partner not in self._obs:
            self._obs[partner] = [0.0, 0.0, 0.0]

    def _counts(self, partner: Hashable) -> list[float]:
        self._ensure(partner)
        o = self._obs[partner]
        return [1.0 + o[0], 1.0 + o[1], 1.0 + o[2]]

    def predict(self, partner: Hashable) -> list[float]:
        return _norm(self._counts(partner))

    def get_belief(self, partner: Hashable) -> list[float]:
        return self.predict(partner)

    def observe(self, partner: Hashable, signal: int) -> None:
        self._ensure(partner)
        o = self._obs[partner]
        self._obs[partner] = [x * self.rho for x in o]
        self._obs[partner][int(signal)] += 1.0


class NativeReputationLearner:
    """Scalar score per partner from own receipts."""

    def __init__(self) -> None:
        self.delta = 0.0
        self._score: dict[Hashable, int] = {}

    def _delta_signal(self, signal: int) -> int:
        if signal == SIGNAL_GOOD:
            return 1
        if signal in (SIGNAL_POOR, SIGNAL_DEFECT):
            return -1
        return 0

    def score(self, partner: Hashable) -> int:
        return self._score.get(partner, 0)

    def predict(self, partner: Hashable) -> list[float]:
        return [1 / 3, 1 / 3, 1 / 3]

    def get_belief(self, partner: Hashable) -> list[float]:
        return self.predict(partner)

    def observe(self, partner: Hashable, signal: int) -> None:
        self._score[partner] = self.score(partner) + self._delta_signal(signal)

    def mode_x_action(self, partner: Hashable) -> tuple[int, list[float]]:
        s = self.score(partner)
        if s >= 0:
            return ACTION_DIRECT, [1.0, 0.0, 0.0]
        return ACTION_DECLINE, [0.0, 0.0, 1.0]

    def mode_c_pick(self, candidates: list[str], rng: random.Random) -> tuple[int, list[float]]:
        scores = [self.score(c) for c in candidates]
        best = max(scores)
        tied = [i for i, sc in enumerate(scores) if sc == best]
        pick = rng.choice(tied)
        probs = [0.0] * len(candidates)
        for i in tied:
            probs[i] += 1.0 / len(tied)
        return pick, probs


class StockMemoryLock:
    """C-only: lock seller after first fulfil-good."""

    def __init__(self) -> None:
        self.delta = 0.0
        self._locked: str | None = None
        self._seen_good = False

    def predict(self, partner: Hashable) -> list[float]:
        return [1 / 3, 1 / 3, 1 / 3]

    def get_belief(self, partner: Hashable) -> list[float]:
        return self.predict(partner)

    def observe(self, partner: Hashable, signal: int) -> None:
        if int(signal) == SIGNAL_GOOD and not self._seen_good:
            self._seen_good = True
            self._locked = str(partner)

    def pick(self, candidates: list[str], rng: random.Random) -> tuple[int, list[float]]:
        if not self._seen_good or self._locked is None:
            probs = [1.0 / len(candidates)] * len(candidates)
            return rng.randrange(len(candidates)), probs
        if self._locked in candidates:
            i = candidates.index(self._locked)
            probs = [0.0] * len(candidates)
            probs[i] = 1.0
            return i, probs
        probs = [1.0 / len(candidates)] * len(candidates)
        return rng.randrange(len(candidates)), probs