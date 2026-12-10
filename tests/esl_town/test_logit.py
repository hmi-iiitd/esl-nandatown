# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import random

import pytest

from esl_town.core import logit_draw, stable_softmax


def test_logit_draw_deterministic():
    rng1 = random.Random(7)
    rng2 = random.Random(7)
    utils = [0.3, -0.1, 0.2]
    seq1 = [logit_draw(utils, 2.0, rng1) for _ in range(20)]
    seq2 = [logit_draw(utils, 2.0, rng2) for _ in range(20)]
    assert seq1 == seq2


def test_logit_draw_lambda_zero_uniform():
    rng = random.Random(0)
    utils = [1.0, -5.0, 3.0]
    counts = [0, 0, 0]
    n = 3000
    for _ in range(n):
        counts[logit_draw(utils, 0.0, rng)] += 1
    for c in counts:
        assert abs(c / n - 1 / 3) < 0.05


def test_logit_draw_empirical_softmax():
    lam = 2.0
    utils = [0.49, -0.4, 0.0]
    target = stable_softmax([lam * u for u in utils])
    rng = random.Random(123)
    counts = [0, 0, 0]
    n = 10000
    for _ in range(n):
        counts[logit_draw(utils, lam, rng)] += 1
    emp = [c / n for c in counts]
    for e, t in zip(emp, target):
        assert abs(e - t) < 0.03