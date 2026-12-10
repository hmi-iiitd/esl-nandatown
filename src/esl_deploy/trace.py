# SPDX-License-Identifier: Apache-2.0
"""JSON trace record builders."""

from __future__ import annotations

import hashlib
import json
from typing import Any

from esl_town.core import ESLLearner, NoSharingCleanLearner


def _theta_digest(theta: list[list[float]]) -> str:
    payload = json.dumps(theta, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode()).hexdigest()[:16]


def learner_snapshot(learner: Any, partner: str) -> dict[str, Any]:
    belief = list(learner.get_belief(partner))
    pred = list(learner.predict(partner))
    if isinstance(learner, ESLLearner):
        theta = learner.get_theta()
        return {
            "belief": belief,
            "predictive": pred,
            "theta": [list(r) for r in theta],
            "theta_digest": _theta_digest(theta),
        }
    if isinstance(learner, NoSharingCleanLearner):
        th = learner.get_theta(partner)
        return {
            "belief": belief,
            "predictive": pred,
            "theta": [list(r) for r in th],
            "theta_digest": _theta_digest(th),
        }
    return {"belief": belief, "predictive": pred}


def base_trace(
    *,
    sharing_label: str,
    sharing_mode: str,
    partner: str | None = None,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    out: dict[str, Any] = {
        "sharing_label": sharing_label,
        "sharing_mode": sharing_mode,
    }
    if partner is not None:
        out["partner"] = partner
    if extra:
        out.update(extra)
    return out