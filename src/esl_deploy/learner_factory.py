# SPDX-License-Identifier: Apache-2.0
"""ESL / No-Sharing-clean construction mirroring make_learner."""

from __future__ import annotations

from typing import Any

from esl_town.core import ESLLearner, NoSharingCleanLearner, paper_initial_theta
from esl_town.town.rng import derive_rng

from esl_deploy.config import SharingMode

_K = 3
_A = 3
_M = 2
_GAMMA = 0.9
_ETA = 0.0
_DELTA = 1e-4


def build_learner(*, seed: int, buyer_name: str, sharing: SharingMode) -> Any:
    theta_rng = derive_rng(seed, "theta_init", buyer_name)
    theta = paper_initial_theta(theta_rng, _K, _A)
    if sharing is SharingMode.OFF:
        return NoSharingCleanLearner(
            _K, _A, theta, delta=_DELTA, M=_M, gamma=_GAMMA, eta=_ETA
        )
    return ESLLearner(_K, _A, theta, delta=_DELTA, M=_M, gamma=_GAMMA, eta=_ETA)