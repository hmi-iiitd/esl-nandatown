# SPDX-License-Identifier: Apache-2.0
"""ESL-population: shared θ and global M-buffer across buyers."""

from __future__ import annotations

import copy
from typing import Any, Hashable

from esl_town.core import (
    _deep_copy_theta,
    bayes_step,
    paper_initial_theta,
    predictive_distribution,
)
from esl_town.town.rng import derive_rng


class PopulationDictionary:
    """Shared prototype state; buyers hold private beliefs only."""

    def __init__(
        self,
        *,
        seed: int,
        k: int,
        a: int,
        delta: float = 1e-4,
        m: int = 2,
        gamma: float = 0.9,
        eta: float = 0.0,
    ) -> None:
        rng = derive_rng(seed, "theta_init", "population")
        self.K = k
        self.A = a
        self.delta = delta
        self.M = m
        self.gamma = gamma
        self.eta = eta
        self._theta = paper_initial_theta(rng, k, a)
        self._buffer: list[tuple[str, Hashable, int, list[float]]] = []
        self.last_prototype_flush: dict | None = None

    def get_theta(self) -> list[list[float]]:
        return _deep_copy_theta(self._theta)

    def record(
        self, buyer: str, partner: Hashable, signal: int, b_snap: list[float]
    ) -> dict | None:
        self.last_prototype_flush = None
        self._buffer.append((buyer, partner, int(signal), list(b_snap)))
        if len(self._buffer) < self.M:
            return None
        return self._flush()

    def _flush(self) -> dict:
        theta_before = _deep_copy_theta(self._theta)
        n = len(self._buffer)
        grad = [[0.0] * self.A for _ in range(self.K)]
        from esl_town.core import score_gradient

        for _buyer, _partner, signal, b_snap in self._buffer:
            for k in range(self.K):
                gk = score_gradient(self._theta[k], signal)
                w = b_snap[k]
                for j in range(self.A):
                    grad[k][j] += w * gk[j]
        for k in range(self.K):
            for j in range(self.A):
                self._theta[k][j] += self.gamma * (
                    grad[k][j] / n - self.eta * self._theta[k][j]
                )
        records = [
            [b, str(p), int(s), list(snap)] for b, p, s, snap in self._buffer
        ]
        self._buffer.clear()
        flush = {
            "learner": "ESL-population",
            "buffer": records,
            "theta_before": theta_before,
            "theta_after": _deep_copy_theta(self._theta),
            "gamma": self.gamma,
            "eta": self.eta,
        }
        self.last_prototype_flush = flush
        return flush


class ESLPopulationLearner:
    """Private beliefs; prototype updates go through PopulationDictionary."""

    def __init__(self, dictionary: PopulationDictionary) -> None:
        self.dict = dictionary
        self.K = dictionary.K
        self.A = dictionary.A
        self.delta = dictionary.delta
        self._beliefs: dict[Hashable, list[float]] = {}
        self.last_prototype_flush: dict | None = None

    def _ensure(self, partner: Hashable) -> None:
        if partner not in self._beliefs:
            self._beliefs[partner] = [1.0 / self.K] * self.K

    def get_theta(self) -> list[list[float]]:
        return self.dict.get_theta()

    def predict(self, partner: Hashable) -> list[float]:
        self._ensure(partner)
        return predictive_distribution(self._beliefs[partner], self.dict.get_theta())

    def get_belief(self, partner: Hashable) -> list[float]:
        self._ensure(partner)
        return self._beliefs[partner][:]

    def observe(self, partner: Hashable, signal: int) -> None:
        self.last_prototype_flush = None
        self._ensure(partner)
        b_snap = self._beliefs[partner][:]
        self._beliefs[partner] = bayes_step(
            self._beliefs[partner],
            self.dict.get_theta(),
            signal,
            delta=self.delta,
        )
        flush = self.dict.record(self._buyer_name, partner, signal, b_snap)
        if flush:
            self.last_prototype_flush = flush

    def bind_buyer(self, name: str) -> None:
        self._buyer_name = name