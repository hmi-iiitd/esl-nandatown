# SPDX-License-Identifier: Apache-2.0
"""State round-trip and mid-stream RNG restore (acceptance c)."""

from __future__ import annotations

from esl_deploy.config import SharingMode
from esl_deploy.selector import PartnerSelector


def test_roundtrip_identical_draws():
    sel = PartnerSelector(seed=10, buyer_name="buyer-1", cold_start_n=0)
    sel.observe("s1", 0, "r1")
    sel.observe("s2", 1, "r2")
    sel.register_opportunities(["s1"])
    sel.choose_action("s1")
    blob = sel.to_state()
    next_a, _ = sel.choose_action("s1")
    sel2 = PartnerSelector.from_state(blob)
    restored_a, _ = sel2.choose_action("s1")
    assert restored_a == next_a


def test_asserted_regime_revalidated_on_restore():
    from esl_deploy.config import RegimeAssertion

    regime = RegimeAssertion(
        j=30, switch_hazard=0.0, switch_interval=200, catalogue_peak=0.8
    )
    sel = PartnerSelector(
        seed=11,
        buyer_name="b",
        sharing=SharingMode.ASSERTED,
        regime=regime,
        cold_start_n=0,
    )
    blob = sel.to_state()
    restored = PartnerSelector.from_state(blob)
    assert restored.sharing_mode is SharingMode.ASSERTED