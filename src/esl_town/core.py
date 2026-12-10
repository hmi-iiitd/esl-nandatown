# SPDX-License-Identifier: Apache-2.0
"""ESL primitives and learner updates (Eqs. 1–2); no numpy."""

from __future__ import annotations

import copy
import math
import random
from typing import Hashable

from esl_town.simplex import project_to_simplex_with_floor

EPS = 1e-12


def stable_softmax(logits: list[float]) -> list[float]:
    m = max(logits)
    ex = [math.exp(v - m) for v in logits]
    s = sum(ex)
    return [e / s for e in ex]


def stable_log_softmax(logits: list[float]) -> list[float]:
    m = max(logits)
    ex = [math.exp(v - m) for v in logits]
    log_sum = math.log(sum(ex)) + m
    return [v - log_sum for v in logits]


def likelihoods(theta_k: list[float], signal: int) -> float:
    return math.exp(stable_log_softmax(theta_k)[signal])


def likelihood_vector(theta: list[list[float]], signal: int) -> list[float]:
    return [likelihoods(theta[k], signal) for k in range(len(theta))]


def score_gradient(theta_k: list[float], signal: int) -> list[float]:
    p = stable_softmax(theta_k)
    g = [-pi for pi in p]
    g[signal] += 1.0
    return g


def bayes_step(
    prior: list[float],
    theta: list[list[float]],
    signal: int,
    *,
    delta: float,
    eps: float = EPS,
) -> list[float]:
    lk = likelihood_vector(theta, signal)
    num = [prior[k] * lk[k] for k in range(len(prior))]
    den = sum(num) + eps
    raw = [n / den for n in num]
    return project_to_simplex_with_floor(raw, delta)


def predictive_distribution(belief: list[float], theta: list[list[float]]) -> list[float]:
    k = len(belief)
    a = len(theta[0])
    out = [0.0] * a
    for i in range(k):
        pk = stable_softmax(theta[i])
        for j in range(a):
            out[j] += belief[i] * pk[j]
    return out


def expected_utilities(predictive: list[float], payoff_matrix: list[list[float]]) -> list[float]:
    """payoff_matrix[action][signal]"""
    return [sum(payoff_matrix[a][s] * predictive[s] for s in range(len(predictive))) for a in range(len(payoff_matrix))]


def logit_draw(
    utilities: list[float],
    lam: float,
    rng: random.Random,
) -> int:
    if lam == 0.0:
        return rng.randrange(len(utilities))
    z = [lam * u for u in utilities]
    m = max(z)
    w = [math.exp(v - m) for v in z]
    s = sum(w)
    probs = [wi / s for wi in w]
    r = rng.random()
    acc = 0.0
    for i, p in enumerate(probs):
        acc += p
        if r <= acc:
            return i
    return len(utilities) - 1


def _deep_copy_theta(theta: list[list[float]]) -> list[list[float]]:
    return [row[:] for row in theta]


def _uniform_belief(k: int) -> list[float]:
    return [1.0 / k] * k


def paper_initial_theta(rng: random.Random, k: int, a: int) -> list[list[float]]:
    """Paper App. C.1: N(0, 0.5²) plus +1 on (k, k mod A)."""
    theta: list[list[float]] = []
    for ki in range(k):
        row = [rng.gauss(0.0, 0.5) for _ in range(a)]
        row[ki % a] += 1.0
        theta.append(row)
    return theta


def replay_prototype_flush(
    theta: list[list[float]],
    buffer: list[tuple],
    *,
    gamma: float,
    eta: float,
    a: int,
) -> list[list[float]]:
    """Apply one ESL prototype step (shared θ) from serialized buffer records."""
    n = len(buffer)
    grad = [[0.0] * a for _ in range(len(theta))]
    for _partner, signal, b_snap in buffer:
        for k in range(len(theta)):
            gk = score_gradient(theta[k], int(signal))
            w = float(b_snap[k])
            for j in range(a):
                grad[k][j] += w * gk[j]
    out = _deep_copy_theta(theta)
    for k in range(len(out)):
        for j in range(a):
            out[k][j] += gamma * (grad[k][j] / n - eta * out[k][j])
    return out


def replay_prototype_flush_no_sharing(
    per_theta: dict,
    buffer: list[tuple],
    *,
    gamma: float,
    eta: float,
    a: int,
) -> dict:
    n = len(buffer)
    grad: dict = {}
    for partner, signal, b_snap in buffer:
        theta = per_theta[partner]
        g_partner = grad.setdefault(partner, [[0.0] * a for _ in range(len(theta))])
        for k in range(len(theta)):
            gk = score_gradient(theta[k], int(signal))
            w = float(b_snap[k])
            for j in range(a):
                g_partner[k][j] += w * gk[j]
    out = {p: _deep_copy_theta(t) for p, t in per_theta.items()}
    for partner, g_partner in grad.items():
        for k in range(len(out[partner])):
            for j in range(a):
                out[partner][k][j] += gamma * (
                    g_partner[k][j] / n - eta * out[partner][k][j]
                )
    return out


class _BeliefPartnerMixin:
    K: int
    A: int
    delta: float
    _beliefs: dict[Hashable, list[float]]

    def _ensure_partner(self, partner: Hashable) -> None:
        if partner not in self._beliefs:
            self._beliefs[partner] = _uniform_belief(self.K)

    def get_belief(self, partner: Hashable) -> list[float]:
        self._ensure_partner(partner)
        return self._beliefs[partner][:]

    def predict(self, partner: Hashable) -> list[float]:
        self._ensure_partner(partner)
        return predictive_distribution(self._beliefs[partner], self._theta_for_partner(partner))

    def _theta_for_partner(self, partner: Hashable) -> list[list[float]]:  # noqa: ARG002
        raise NotImplementedError


class ESLLearner(_BeliefPartnerMixin):
    """Per-learner shared θ dictionary; global buffer of M records."""

    def __init__(
        self,
        K: int,
        A: int,
        initial_theta: list[list[float]],
        *,
        delta: float = 1e-4,
        M: int = 2,
        gamma: float = 0.9,
        eta: float = 0.0,
    ) -> None:
        if len(initial_theta) != K or any(len(row) != A for row in initial_theta):
            raise ValueError("initial_theta shape must be (K, A)")
        self.K = K
        self.A = A
        self.delta = delta
        self.M = M
        self.gamma = gamma
        self.eta = eta
        self._theta = _deep_copy_theta(initial_theta)
        self._beliefs = {}
        self._buffer: list[tuple[Hashable, int, list[float]]] = []
        self.last_prototype_flush: dict | None = None

    def get_theta(self) -> list[list[float]]:
        return _deep_copy_theta(self._theta)

    def _theta_for_partner(self, partner: Hashable) -> list[list[float]]:  # noqa: ARG002
        return self._theta

    def observe(self, partner: Hashable, signal: int) -> None:
        self.last_prototype_flush = None
        self._ensure_partner(partner)
        b_snap = self._beliefs[partner][:]
        self._beliefs[partner] = bayes_step(
            self._beliefs[partner], self._theta, signal, delta=self.delta
        )
        self._buffer.append((partner, signal, b_snap))
        if len(self._buffer) >= self.M:
            self._flush_prototypes()

    def _flush_prototypes(self) -> None:
        theta_before = _deep_copy_theta(self._theta)
        n = len(self._buffer)
        grad = [[0.0] * self.A for _ in range(self.K)]
        for _partner, signal, b_snap in self._buffer:
            for k in range(self.K):
                gk = score_gradient(self._theta[k], signal)
                w = b_snap[k]
                for a in range(self.A):
                    grad[k][a] += w * gk[a]
        for k in range(self.K):
            for a in range(self.A):
                self._theta[k][a] += self.gamma * (grad[k][a] / n - self.eta * self._theta[k][a])
        records = [
            [str(p), int(s), list(b)] for p, s, b in self._buffer
        ]
        self._buffer.clear()
        self.last_prototype_flush = {
            "learner": "ESL",
            "buffer": records,
            "theta_before": theta_before,
            "theta_after": _deep_copy_theta(self._theta),
            "gamma": self.gamma,
            "eta": self.eta,
        }


class FixedKLearner(_BeliefPartnerMixin):
    """ESL belief updates with θ frozen at the initial draw."""

    def __init__(
        self,
        K: int,
        A: int,
        initial_theta: list[list[float]],
        *,
        delta: float = 1e-4,
    ) -> None:
        if len(initial_theta) != K or any(len(row) != A for row in initial_theta):
            raise ValueError("initial_theta shape must be (K, A)")
        self.K = K
        self.A = A
        self.delta = delta
        self._theta = _deep_copy_theta(initial_theta)
        self._beliefs = {}

    def get_theta(self) -> list[list[float]]:
        return _deep_copy_theta(self._theta)

    def _theta_for_partner(self, partner: Hashable) -> list[list[float]]:  # noqa: ARG002
        return self._theta

    def observe(self, partner: Hashable, signal: int) -> None:
        self._ensure_partner(partner)
        self._beliefs[partner] = bayes_step(
            self._beliefs[partner], self._theta, signal, delta=self.delta
        )


class NoSharingCleanLearner(_BeliefPartnerMixin):
    """Per-partner θ (same initial copy); global M-buffer; gradients routed per partner.

    With η>0, the −ηθ decay runs only on partners that appear in the flushed batch;
    ESL decays its single shared θ every flush. PRD headline uses η=0.
    """

    def __init__(
        self,
        K: int,
        A: int,
        initial_theta: list[list[float]],
        *,
        delta: float = 1e-4,
        M: int = 2,
        gamma: float = 0.9,
        eta: float = 0.0,
    ) -> None:
        if len(initial_theta) != K or any(len(row) != A for row in initial_theta):
            raise ValueError("initial_theta shape must be (K, A)")
        self.K = K
        self.A = A
        self.delta = delta
        self.M = M
        self.gamma = gamma
        self.eta = eta
        self._initial = _deep_copy_theta(initial_theta)
        self._per_theta: dict[Hashable, list[list[float]]] = {}
        self._beliefs = {}
        self._buffer: list[tuple[Hashable, int, list[float]]] = []
        self.last_prototype_flush: dict | None = None

    def _ensure_partner(self, partner: Hashable) -> None:
        super()._ensure_partner(partner)
        if partner not in self._per_theta:
            self._per_theta[partner] = copy.deepcopy(self._initial)

    def get_shared_theta(self) -> list[list[float]]:
        """Shared initial draw copied to every partner dictionary (PRD §5)."""
        return _deep_copy_theta(self._initial)

    def get_theta(self, partner: Hashable | None = None) -> list[list[float]]:
        if partner is None:
            return self.get_shared_theta()
        self._ensure_partner(partner)
        return _deep_copy_theta(self._per_theta[partner])

    def _theta_for_partner(self, partner: Hashable) -> list[list[float]]:
        self._ensure_partner(partner)
        return self._per_theta[partner]

    def observe(self, partner: Hashable, signal: int) -> None:
        self.last_prototype_flush = None
        self._ensure_partner(partner)
        theta = self._per_theta[partner]
        b_snap = self._beliefs[partner][:]
        self._beliefs[partner] = bayes_step(self._beliefs[partner], theta, signal, delta=self.delta)
        self._buffer.append((partner, signal, b_snap))
        if len(self._buffer) >= self.M:
            self._flush_prototypes()

    def _flush_prototypes(self) -> None:
        theta_before = {p: _deep_copy_theta(t) for p, t in self._per_theta.items()}
        n = len(self._buffer)
        grad: dict[Hashable, list[list[float]]] = {}
        for partner, signal, b_snap in self._buffer:
            theta = self._per_theta[partner]
            g_partner = grad.setdefault(partner, [[0.0] * self.A for _ in range(self.K)])
            for k in range(self.K):
                gk = score_gradient(theta[k], signal)
                w = b_snap[k]
                for a in range(self.A):
                    g_partner[k][a] += w * gk[a]
        for partner, g_partner in grad.items():
            theta = self._per_theta[partner]
            for k in range(self.K):
                for a in range(self.A):
                    theta[k][a] += self.gamma * (g_partner[k][a] / n - self.eta * theta[k][a])
        records = [
            [str(p), int(s), list(b)] for p, s, b in self._buffer
        ]
        self._buffer.clear()
        self.last_prototype_flush = {
            "learner": "No-Sharing-clean",
            "buffer": records,
            "theta_before": {str(p): theta_before[p] for p in theta_before},
            "theta_after": {str(p): _deep_copy_theta(self._per_theta[p]) for p in grad},
            "gamma": self.gamma,
            "eta": self.eta,
        }