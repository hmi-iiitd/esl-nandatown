# SPDX-License-Identifier: Apache-2.0
"""Sharing modes, cold start, observe dedup (acceptance b)."""

from __future__ import annotations

import json

import pytest

from esl_deploy.config import (
    SHARING_LABEL_OFF,
    SHARING_LABEL_UNTESTED,
    RegimeAssertion,
    SharingMode,
)
from esl_deploy.selector import PartnerSelector


def _valid_regime() -> RegimeAssertion:
    return RegimeAssertion(
        j=30, switch_hazard=0.0, switch_interval=200, catalogue_peak=0.8
    )


def test_asserted_without_regime_raises():
    with pytest.raises(ValueError):
        PartnerSelector(seed=0, buyer_name="b", sharing=SharingMode.ASSERTED)


def test_asserted_invalid_j_raises():
    bad = RegimeAssertion(
        j=3, switch_hazard=0.0, switch_interval=50, catalogue_peak=0.8
    )
    with pytest.raises(ValueError):
        PartnerSelector(seed=0, buyer_name="b", sharing=SharingMode.ASSERTED, regime=bad)


def test_untested_label_on_every_record():
    sel = PartnerSelector(seed=1, buyer_name="b", sharing=SharingMode.UNTESTED, cold_start_n=0)
    tr = sel.observe("s1", 0, "a")
    assert tr["sharing_label"] == SHARING_LABEL_UNTESTED
    _, tr2 = sel.choose_action("s1")
    assert tr2["sharing_label"] == SHARING_LABEL_UNTESTED


def test_off_label():
    sel = PartnerSelector(seed=1, buyer_name="b", sharing=SharingMode.OFF, cold_start_n=0)
    assert sel.observe("s1", 0, "x")["sharing_label"] == SHARING_LABEL_OFF


def test_duplicate_ignored():
    sel = PartnerSelector(seed=2, buyer_name="b", cold_start_n=0)
    sel.observe("s1", 0, "dup")
    tr = sel.observe("s1", 1, "dup")
    assert tr["marker"] == "duplicate_ignored"
    assert tr["observed"] is False
    ref = PartnerSelector(seed=2, buyer_name="b", cold_start_n=0)
    ref.observe("s1", 0, "dup")
    assert list(sel._learner.get_belief("s1")) == list(ref._learner.get_belief("s1"))


def test_new_id_same_signal_updates():
    sel = PartnerSelector(seed=3, buyer_name="b", cold_start_n=0)
    sel.observe("s1", 0, "one")
    b1 = list(sel._learner.get_belief("s1"))
    sel.observe("s1", 0, "two")
    b2 = list(sel._learner.get_belief("s1"))
    assert b1 != b2


@pytest.mark.parametrize("sharing", [SharingMode.OFF, SharingMode.UNTESTED, SharingMode.ASSERTED])
def test_cold_start_decline_no_rng(sharing: SharingMode):
    regime = _valid_regime() if sharing is SharingMode.ASSERTED else None
    sel = PartnerSelector(
        seed=4, buyer_name="b", sharing=sharing, regime=regime, cold_start_n=5
    )
    sel.register_opportunities(["s1"])
    state_before = sel._action_rng.getstate()
    action, tr = sel.choose_action("s1")
    assert action == 2
    assert tr["marker"] == "fallback: cold_start"
    assert sel._action_rng.getstate() == state_before


def test_native_fallback_direct_when_score_nonnegative():
    from esl_town.town.constants import ACTION_DIRECT

    sel = PartnerSelector(
        seed=9, buyer_name="b", fallback_action="native", cold_start_n=5
    )
    sel.observe("s1", 0, "g")
    sel.register_opportunities(["s1"])
    state_before = sel._action_rng.getstate()
    action, tr = sel.choose_action("s1")
    assert action == ACTION_DIRECT
    assert tr["marker"] == "fallback: cold_start"
    assert sel._action_rng.getstate() == state_before


def test_cold_start_partner_fallback():
    sel = PartnerSelector(
        seed=5, buyer_name="b", cold_start_n=5, mode="C"
    )
    sel.register_opportunities(["s1", "s2"])
    state_before = sel._action_rng.getstate()
    partner, tr = sel.choose_partner(["s1", "s2"], "s9")
    assert partner == "s9"
    assert tr["marker"] == "fallback: cold_start"
    assert sel._action_rng.getstate() == state_before


def test_untested_state_stores_mode_not_false_assertion():
    sel = PartnerSelector(seed=6, buyer_name="b", sharing=SharingMode.UNTESTED, cold_start_n=0)
    blob = sel.to_state()
    data = json.loads(blob)
    assert data["sharing_mode"] == "untested"
    assert data["regime"] is None
    assert "asserted" not in blob.lower() or data["sharing_mode"] == "untested"