# SPDX-License-Identifier: Apache-2.0
"""JSON serialisation for PartnerSelector."""

from __future__ import annotations

import json
from typing import Any

from esl_town.core import ESLLearner, NoSharingCleanLearner

_STATE_VERSION = 1


def _serialise_learner(learner: Any) -> dict[str, Any]:
    if isinstance(learner, ESLLearner):
        return {
            "kind": "ESL",
            "K": learner.K,
            "A": learner.A,
            "delta": learner.delta,
            "M": learner.M,
            "gamma": learner.gamma,
            "eta": learner.eta,
            "theta": [list(r) for r in learner.get_theta()],
            "beliefs": {str(k): list(v) for k, v in learner._beliefs.items()},
            "buffer": [
                [str(p), int(s), list(b)] for p, s, b in learner._buffer
            ],
        }
    if isinstance(learner, NoSharingCleanLearner):
        return {
            "kind": "NoSharingClean",
            "K": learner.K,
            "A": learner.A,
            "delta": learner.delta,
            "M": learner.M,
            "gamma": learner.gamma,
            "eta": learner.eta,
            "initial": [list(r) for r in learner.get_shared_theta()],
            "per_theta": {
                str(k): [list(r) for r in v]
                for k, v in learner._per_theta.items()
            },
            "beliefs": {str(k): list(v) for k, v in learner._beliefs.items()},
            "buffer": [
                [str(p), int(s), list(b)] for p, s, b in learner._buffer
            ],
        }
    raise TypeError(f"unsupported learner type {type(learner)}")


def _deserialise_learner(data: dict[str, Any]) -> Any:
    kind = data["kind"]
    if kind == "ESL":
        learner = ESLLearner(
            int(data["K"]),
            int(data["A"]),
            [list(r) for r in data["theta"]],
            delta=float(data["delta"]),
            M=int(data["M"]),
            gamma=float(data["gamma"]),
            eta=float(data["eta"]),
        )
        learner._beliefs = {k: list(v) for k, v in data["beliefs"].items()}
        learner._buffer = [
            (p, int(s), list(b)) for p, s, b in data["buffer"]
        ]
        return learner
    if kind == "NoSharingClean":
        initial = [list(r) for r in data["initial"]]
        learner = NoSharingCleanLearner(
            int(data["K"]),
            int(data["A"]),
            initial,
            delta=float(data["delta"]),
            M=int(data["M"]),
            gamma=float(data["gamma"]),
            eta=float(data["eta"]),
        )
        learner._per_theta = {
            k: [list(r) for r in v] for k, v in data["per_theta"].items()
        }
        learner._beliefs = {k: list(v) for k, v in data["beliefs"].items()}
        learner._buffer = [
            (p, int(s), list(b)) for p, s, b in data["buffer"]
        ]
        return learner
    raise ValueError(f"unknown learner kind {kind!r}")


def pack_state(
    *,
    sharing_mode: str,
    regime: dict[str, Any] | None,
    cold_start_n: int,
    fallback_action: str,
    mode: str,
    seed: int,
    buyer_name: str,
    lambda_: float,
    action_rng_state: object,
    seen_outcome_ids: list[str],
    opportunity_counts: dict[str, int],
    native_scores: dict[str, int],
    learner: Any,
) -> str:
    payload = {
        "version": _STATE_VERSION,
        "sharing_mode": sharing_mode,
        "regime": regime,
        "cold_start_n": cold_start_n,
        "fallback_action": fallback_action,
        "mode": mode,
        "seed": seed,
        "buyer_name": buyer_name,
        "lambda": lambda_,
        "action_rng_state": action_rng_state,
        "seen_outcome_ids": list(seen_outcome_ids),
        "opportunity_counts": dict(opportunity_counts),
        "native_scores": dict(native_scores),
        "learner": _serialise_learner(learner),
    }
    return json.dumps(payload, sort_keys=True)


def _json_to_rng_state(obj: Any) -> Any:
    if isinstance(obj, list):
        return tuple(_json_to_rng_state(x) for x in obj)
    return obj


def unpack_state(blob: str) -> dict[str, Any]:
    data = json.loads(blob)
    if int(data.get("version", 0)) != _STATE_VERSION:
        raise ValueError("unsupported state version")
    learner = _deserialise_learner(data["learner"])
    rng_state = _json_to_rng_state(data["action_rng_state"])
    return {**data, "learner": learner, "action_rng_state": rng_state}