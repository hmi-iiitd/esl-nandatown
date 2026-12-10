# SPDX-License-Identifier: Apache-2.0
"""Factory for ESL Town buyer learners."""

from __future__ import annotations

from typing import Any

from esl_town.baselines import (
    DirichletLearner,
    NativeReputationLearner,
    RecencyLearner,
    StockMemoryLock,
)
from esl_town.core import ESLLearner, FixedKLearner, NoSharingCleanLearner, paper_initial_theta
from esl_town.population import ESLPopulationLearner
from esl_town.town.rng import derive_rng

LEARNER_ROWS = (
    "ESL",
    "No-Sharing-clean",
    "Fixed-K",
    "Dirichlet",
    "Recency",
    "Native reputation",
    "Stock memory-lock",
    "ESL-population",
)
LOGIT_ROWS = frozenset(
    {"ESL", "No-Sharing-clean", "Fixed-K", "Dirichlet", "Recency", "ESL-population"}
)


def find_population_dictionary(engine) -> Any:
    for agent in engine.agents.values():
        if getattr(agent, "role", None) == "esl_dictionary":
            return agent.population
    raise RuntimeError("ESL-population requires an esl_dictionary agent in the scenario")


def make_learner(
    config: dict[str, Any],
    *,
    seed: int,
    buyer_name: str,
    engine=None,
):
    row = str(config.get("learner", "ESL"))
    k = int(config.get("K", 3))
    a = int(config.get("A", 3))
    mode = str(config.get("mode", "X")).upper()
    if row == "Stock memory-lock" and mode.startswith("X"):
        raise ValueError("Stock memory-lock is C-only")

    if row == "Dirichlet":
        return DirichletLearner(k)
    if row == "Recency":
        return RecencyLearner(k, rho=float(config.get("rho", 0.9)))
    if row == "Native reputation":
        return NativeReputationLearner()
    if row == "Stock memory-lock":
        return StockMemoryLock()
    if row == "ESL-population":
        if engine is None:
            raise ValueError("engine required for ESL-population")
        learner = ESLPopulationLearner(find_population_dictionary(engine))
        learner.bind_buyer(buyer_name)
        return learner

    delta = float(config.get("delta", 1e-4))
    m = int(config.get("M", 2))
    gamma = float(config.get("gamma", 0.9))
    eta = float(config.get("eta", 0.0))
    theta_rng = derive_rng(seed, "theta_init", buyer_name)
    theta = paper_initial_theta(theta_rng, k, a)
    if row == "ESL":
        return ESLLearner(k, a, theta, delta=delta, M=m, gamma=gamma, eta=eta)
    if row == "No-Sharing-clean":
        return NoSharingCleanLearner(k, a, theta, delta=delta, M=m, gamma=gamma, eta=eta)
    if row == "Fixed-K":
        return FixedKLearner(k, a, theta, delta=delta)
    raise ValueError(f"unknown learner row {row!r}")