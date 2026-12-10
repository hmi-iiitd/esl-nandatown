# SPDX-License-Identifier: Apache-2.0
"""Cold-start opportunity counts and native receipt fallback."""

from __future__ import annotations

from esl_town.baselines import NativeReputationLearner
from esl_town.town.constants import ACTION_DECLINE

def is_cold(count: int, cold_start_n: int) -> bool:
    """True when this is among the first cold_start_n opportunities (1-based count)."""
    return cold_start_n > 0 and count <= cold_start_n


class ColdStartTracker:
    def __init__(self) -> None:
        self.opportunity_counts: dict[str, int] = {}
        self._native = NativeReputationLearner()

    def register(self, partners: list[str]) -> None:
        for p in partners:
            self.opportunity_counts[p] = self.opportunity_counts.get(p, 0) + 1

    def count(self, partner: str) -> int:
        return self.opportunity_counts.get(partner, 0)

    def observe(self, partner: str, signal: int) -> None:
        self._native.observe(partner, signal)

    def decline_or_native_action(self, partner: str, *, fallback_action: str) -> int:
        if fallback_action == "native":
            action, _ = self._native.mode_x_action(partner)
            return int(action)
        return ACTION_DECLINE