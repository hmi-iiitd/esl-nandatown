# SPDX-License-Identifier: Apache-2.0
"""B2: first cold_start_n opportunities fall back; next draws (boundary)."""

from __future__ import annotations

from esl_deploy.config import SharingMode
from esl_deploy.selector import PartnerSelector
from esl_town.town.constants import ACTION_DECLINE


def test_choose_action_five_then_logit():
    sel = PartnerSelector(seed=0, buyer_name="b", cold_start_n=5, mode="X")
    for _ in range(5):
        sel.register_opportunities(["s1"])
        action, tr = sel.choose_action("s1")
        assert action == ACTION_DECLINE
        assert tr.get("marker") == "fallback: cold_start"
    sel.register_opportunities(["s1"])
    _, tr6 = sel.choose_action("s1")
    assert tr6.get("draw") == "logit"


def test_choose_partner_slate_cold_boundary():
    sel = PartnerSelector(seed=1, buyer_name="b", cold_start_n=5, mode="C")
    for _ in range(4):
        sel.register_opportunities(["s2"])
        sel.register_opportunities(["s1"])
        sel.choose_partner(["s1", "s2"], "s9")
    sel.register_opportunities(["s2"])
    sel.register_opportunities(["s1"])
    _, tr5 = sel.choose_partner(["s1", "s2"], "s9")
    assert tr5.get("marker") == "fallback: cold_start"
    sel.register_opportunities(["s2"])
    sel.register_opportunities(["s1"])
    _, tr6 = sel.choose_partner(["s1", "s2"], "s9")
    assert tr6.get("draw") == "logit"


def test_mode_c_slate_fallback_mature_partner_decline_not_direct():
    """B1: mature fallback still gets decline/native, not ACTION_DIRECT."""
    sel = PartnerSelector(seed=2, buyer_name="b", cold_start_n=5, mode="C")
    for _ in range(6):
        sel.register_opportunities(["s9"])
        sel.choose_partner(["s9"], "s9")
    sel.register_opportunities(["s2"])
    sel.register_opportunities(["s9"])
    partner, tr = sel.choose_partner(["s2", "s3"], "s9")
    assert partner == "s9"
    assert tr.get("marker") == "fallback: cold_start"
    assert tr.get("mode_c_action") == ACTION_DECLINE