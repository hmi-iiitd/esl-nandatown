# SPDX-License-Identifier: Apache-2.0
from esl_town.town.schedule import (
    blended_emission_probs,
    emission_type_rows,
    seller_age_at_round,
)


def test_ramp_blends_from_uniform():
    p0 = blended_emission_probs(0, 0, emission_ramp=80, catalogue_peak=None)
    assert all(abs(x - 1 / 3) < 1e-12 for x in p0)
    p40 = blended_emission_probs(0, 40, emission_ramp=80, catalogue_peak=None)
    assert abs(p40[0] - (0.5 * (1 / 3) + 0.5 * 0.8)) < 1e-12
    p80 = blended_emission_probs(0, 80, emission_ramp=80, catalogue_peak=None)
    assert abs(p80[0] - 0.8) < 1e-12
    p120 = blended_emission_probs(0, 120, emission_ramp=80, catalogue_peak=None)
    assert abs(p120[0] - 0.8) < 1e-12


def test_switch_resets_age():
    sw = [(5, 0, 1)]
    assert seller_age_at_round(sw, round_idx=4) == 3
    assert seller_age_at_round(sw, round_idx=5) == 0


def test_catalogue_blurred_rows():
    rows = emission_type_rows(0.6)
    assert rows[0][0] == 0.6