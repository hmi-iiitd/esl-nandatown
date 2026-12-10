# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import random

import numpy as np
import pytest

from esl.utils.simplex import project_to_simplex_with_floor as ref_project
from esl_town.simplex import project_to_simplex_with_floor


def test_projection_sums_and_floor():
    x = [0.9, 0.05, 0.05]
    b = project_to_simplex_with_floor(x, 0.1)
    assert abs(sum(b) - 1.0) < 1e-12
    assert all(v >= 0.1 - 1e-12 for v in b)


def test_projection_tau_zero():
    k = 3
    delta = 1.0 / k
    b = project_to_simplex_with_floor([0.2, 0.5, 0.3], delta)
    assert b == pytest.approx([delta, delta, delta], abs=1e-12)


def test_projection_idempotent():
    rng = random.Random(42)
    delta = 0.03
    for _ in range(200):
        x = [rng.uniform(-0.5, 1.5) for _ in range(6)]
        b = project_to_simplex_with_floor(x, delta)
        b2 = project_to_simplex_with_floor(b, delta)
        assert b == pytest.approx(b2, abs=1e-14)


def test_matches_reference_implementation():
    rng = np.random.default_rng(99)
    delta = 1e-4
    for _ in range(200):
        k = rng.integers(2, 8)
        x = rng.random(k) * 2.0 - 0.2
        got = project_to_simplex_with_floor(x.tolist(), delta)
        want = ref_project(np.asarray(x), delta)
        assert got == pytest.approx(want.tolist(), abs=1e-12)