# SPDX-License-Identifier: Apache-2.0
"""TestProfile for Track coordinator runs (placeholder quote task)."""

from __future__ import annotations

from nandatown.records import QuoteTask, TestProfile

_PLACEHOLDER_TASK = QuoteTask(
    kind="quote",
    sku="widget",
    quantity=1,
    unit_price_cents=2000,
    expected_total_cents=2000,
)

EVALUATOR_ID = "esl-process-local"


def build_profile(*, j: int, lease_seconds: float) -> TestProfile:
    roles: dict[str, str] = {"market-1": "market", "buyer-1": "buyer"}
    for i in range(1, j + 1):
        roles[f"seller-{i}"] = "seller"
    capabilities = {name: [] for name in roles}
    return TestProfile(
        name="esl-process-local",
        task=_PLACEHOLDER_TASK,
        roles=roles,
        capabilities=capabilities,
        fault="none",
        lease_seconds=lease_seconds,
        evaluator=EVALUATOR_ID,
    )