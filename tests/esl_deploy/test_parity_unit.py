# SPDX-License-Identifier: Apache-2.0
"""Unit parity vs reference learners (acceptance a)."""

from __future__ import annotations

from esl_deploy.config import SharingMode
from esl_deploy.learner_factory import build_learner
from esl_deploy.selector import PartnerSelector
from esl_town.core import expected_utilities, logit_draw
from esl_town.town.constants import PAYOFF_MODE_X
from esl_town.town.rng import derive_rng


def _reference_choose_x(learner, seed: int, buyer: str, partner: str) -> int:
    rng = derive_rng(seed, "buyer_action", buyer)
    pred = learner.predict(partner)
    utils = expected_utilities(pred, PAYOFF_MODE_X)
    return logit_draw(utils, 2.0, rng)


def test_sharing_off_matches_no_sharing_learner():
    buyer = "buyer-1"
    seed = 7
    partner = "seller-1"
    ref = build_learner(seed=seed, buyer_name=buyer, sharing=SharingMode.OFF)
    sel = PartnerSelector(seed=seed, buyer_name=buyer, sharing=SharingMode.OFF, cold_start_n=0)
    sel.observe(partner, 0, "o1")
    sel.observe(partner, 1, "o2")
    ref.observe(partner, 0)
    ref.observe(partner, 1)
    a_sel, _ = sel.choose_action(partner)
    a_ref = _reference_choose_x(ref, seed, buyer, partner)
    assert a_sel == a_ref
    assert list(sel._learner.get_belief(partner)) == list(ref.get_belief(partner))


def test_sharing_on_matches_esl_learner():
    buyer = "buyer-2"
    seed = 8
    partner = "seller-2"
    ref = build_learner(seed=seed, buyer_name=buyer, sharing=SharingMode.UNTESTED)
    sel = PartnerSelector(
        seed=seed, buyer_name=buyer, sharing=SharingMode.UNTESTED, cold_start_n=0
    )
    for i, sig in enumerate((0, 2, 1)):
        sel.observe(partner, sig, f"id{i}")
        ref.observe(partner, sig)
    a_sel, _ = sel.choose_action(partner)
    a_ref = _reference_choose_x(ref, seed, buyer, partner)
    assert a_sel == a_ref