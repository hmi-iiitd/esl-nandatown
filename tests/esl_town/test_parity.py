# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import numpy as np
import pytest

from esl.res import ablation_a3 as A
from esl.experiments.figure1_dynamic_adaptation import DynamicScheduleStep, ESLUpdateConfig, SA_FP_DEFAULT_P_STAY
from esl.res.categorical_cell import _method_state, _update
from esl_town.core import ESLLearner, FixedKLearner, NoSharingCleanLearner

K, A_DIM = 3, 3
GAMMA = 0.9
DELTA = 1e-4


def _hand_theta() -> list[list[float]]:
    return [
        [0.2, -0.1, 0.0],
        [-0.3, 0.4, 0.1],
        [0.0, 0.2, -0.2],
    ]


def _theta_to_np(theta: list[list[float]]) -> np.ndarray:
    return np.asarray(theta, dtype=np.float64)


def _max_abs_beliefs(learner_b: dict, ref_b: dict, partners) -> float:
    err = 0.0
    for p in partners:
        err = max(err, float(np.max(np.abs(np.asarray(learner_b[p]) - ref_b[p]))))
    return err


def _run_esl_parity_sequence(batch_size: int) -> float:
    theta0 = _hand_theta()
    partners = (1, 2, 3)
    steps = [
        (1, 0),
        (2, 1),
        (1, 2),
        (3, 0),
        (2, 2),
        (3, 1),
    ]
    learner = ESLLearner(K, A_DIM, theta0, delta=DELTA, M=batch_size, gamma=GAMMA, eta=0.0)
    for p in partners:
        learner.get_belief(p)

    state = A.AblationState(method="ESL", rng=np.random.default_rng(0), num_actions=A_DIM)
    state.logits = _theta_to_np(theta0)
    state.beliefs = {p: np.full(K, 1.0 / K) for p in partners}

    max_err = 0.0
    for opp, signal in steps:
        learner.observe(opp, signal)
        A._update_ablation(
            state, opponent_id=opp, opponent_action=signal, gamma=GAMMA, batch_size=batch_size
        )
        beliefs = {p: learner.get_belief(p) for p in partners}
        err_b = _max_abs_beliefs(beliefs, state.beliefs, partners)
        err_t = float(np.max(np.abs(_theta_to_np(learner.get_theta()) - state.logits)))
        max_err = max(max_err, err_b, err_t)
    return max_err


@pytest.mark.parametrize("batch_size", [1, 2, 5])
def test_esl_parity_ablation_a3(batch_size: int):
    err = _run_esl_parity_sequence(batch_size)
    assert err <= 1e-8, f"max abs error {err}"


def test_fixed_k_parity():
    theta0 = _hand_theta()
    partners = (1, 2)
    steps = [(1, 0), (2, 1), (1, 1)]
    learner = FixedKLearner(K, A_DIM, theta0, delta=DELTA)
    state = A.AblationState(method="Fixed-K", rng=np.random.default_rng(1), num_actions=A_DIM)
    state.logits = _theta_to_np(theta0)
    state.beliefs = {p: np.full(K, 1.0 / K) for p in partners}
    max_err = 0.0
    for opp, signal in steps:
        learner.observe(opp, signal)
        A._update_ablation(state, opponent_id=opp, opponent_action=signal, gamma=GAMMA, batch_size=2)
        err_b = _max_abs_beliefs(
            {p: learner.get_belief(p) for p in partners}, state.beliefs, partners
        )
        err_t = float(np.max(np.abs(_theta_to_np(learner.get_theta()) - state.logits)))
        max_err = max(max_err, err_b, err_t)
    assert max_err <= 1e-8


def _apply_clean_step(
    per_theta: dict[int, np.ndarray],
    beliefs: dict[int, np.ndarray],
    buffer: list,
    opp: int,
    signal: int,
    *,
    gamma: float,
    batch_size: int,
    delta: float,
) -> list:
    from esl.prototypes import batch_weighted_prototype_gradient

    logits = per_theta[opp]
    belief_before = beliefs[opp].copy()
    beliefs[opp] = A._bayes_step(beliefs[opp], logits, signal)
    buffer.append((opp, signal, belief_before))
    if len(buffer) >= batch_size:
        n = len(buffer)
        grads: dict[int, np.ndarray] = {}
        for o, sig, belief in buffer:
            g = batch_weighted_prototype_gradient(per_theta[o], belief, sig)
            grads[o] = grads.get(o, 0.0) + g
        for o, g in grads.items():
            per_theta[o] = per_theta[o] + gamma * (g / n)
        buffer.clear()
    return buffer


def test_no_sharing_clean_parity_formula(batch_size: int = 2):
    theta0 = _hand_theta()
    partners = (1, 2)
    steps = [(1, 0), (2, 1)]
    learner = NoSharingCleanLearner(
        K, A_DIM, theta0, delta=DELTA, M=batch_size, gamma=GAMMA, eta=0.0
    )
    per_theta = {p: _theta_to_np(theta0) for p in partners}
    beliefs = {p: np.full(K, 1.0 / K) for p in partners}
    buffer: list = []
    max_err = 0.0
    for opp, signal in steps:
        learner.observe(opp, signal)
        buffer = _apply_clean_step(
            per_theta, beliefs, buffer, opp, signal, gamma=GAMMA, batch_size=batch_size, delta=DELTA
        )
        for p in partners:
            err = float(
                np.max(np.abs(_theta_to_np(learner.get_theta(p)) - per_theta[p]))
            )
            err_b = float(np.max(np.abs(np.asarray(learner.get_belief(p)) - beliefs[p])))
            max_err = max(max_err, err, err_b)
    assert max_err <= 1e-8


def test_no_sharing_clean_differs_from_esl_when_batch_mixed():
    theta0 = _hand_theta()
    esl = ESLLearner(K, A_DIM, theta0, delta=DELTA, M=2, gamma=GAMMA, eta=0.0)
    clean = NoSharingCleanLearner(K, A_DIM, theta0, delta=DELTA, M=2, gamma=GAMMA, eta=0.0)
    esl.observe(1, 0)
    clean.observe(1, 0)
    esl.observe(2, 1)
    clean.observe(2, 1)
    assert not np.allclose(esl.get_theta(), clean.get_theta(1))
    assert not np.allclose(esl.get_theta(), clean.get_theta(2))


def test_categorical_cell_one_step_esl():
    """One ESL update step vs categorical_cell._update when state construction is lightweight."""
    theta0 = _hand_theta()
    logits = _theta_to_np(theta0)
    opp = 1
    signal = 0
    esl_cfg = ESLUpdateConfig(gamma=GAMMA, batch_size=2, eta_reg=0.0)

    state = _method_state(
        "ESL",
        seed=5,
        num_actions=A_DIM,
        num_opponents=3,
        p_stay=SA_FP_DEFAULT_P_STAY,
        prototype_init="default",
    )
    state.logits = logits.copy()
    state.beliefs = {i: np.full(K, 1.0 / K) for i in (1, 2, 3)}
    state.esl_batch.clear()
    step = DynamicScheduleStep(
        round=0,
        opponent_id=opp,
        true_type=0,
        type_age=80,
        rounds_since_switch=0,
        switch_id=0,
        switch_round=0,
        old_type=0,
        new_type=0,
        random_u=0.5,
        true_action_probs=np.ones(A_DIM) / A_DIM,
    )
    _update(
        state,
        step=step,
        focal_action=0,
        opponent_action=signal,
        esl_update=esl_cfg,
    )

    learner = ESLLearner(K, A_DIM, theta0, delta=DELTA, M=2, gamma=GAMMA, eta=0.0)
    learner.observe(opp, signal)

    err_b = float(np.max(np.abs(np.asarray(learner.get_belief(opp)) - state.beliefs[opp])))
    err_t = float(np.max(np.abs(_theta_to_np(learner.get_theta()) - state.logits)))
    assert max(err_b, err_t) <= 1e-8