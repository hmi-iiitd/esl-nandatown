# SPDX-License-Identifier: Apache-2.0
from esl_town.baselines import DirichletLearner, NativeReputationLearner, RecencyLearner, StockMemoryLock
import random


def test_dirichlet_uniform_start():
    d = DirichletLearner()
    p = d.predict("s1")
    assert abs(sum(p) - 1) < 1e-9
    d.observe("s1", 0)
    assert d.predict("s1")[0] > p[0]


def test_recency_discount():
    r = RecencyLearner(rho=0.5)
    r.observe("s", 0)
    r.observe("s", 0)
    assert r._obs["s"][0] == 1.5


def test_native_mode_x():
    n = NativeReputationLearner()
    n.observe("s", 0)
    act, probs = n.mode_x_action("s")
    assert act == 0
    assert probs[0] == 1.0


def test_stock_lock():
    st = StockMemoryLock()
    rng = random.Random(0)
    pick, _ = st.pick(["a", "b"], rng)
    st.observe("a", 0)
    pick2, probs = st.pick(["a", "b"], rng)
    assert pick2 == 0
    assert probs[0] == 1.0


def test_stock_lock_stays_on_first_fulfil_good():
    st = StockMemoryLock()
    st.observe("a", 0)
    st.observe("b", 0)
    rng = random.Random(0)
    pick, probs = st.pick(["a", "b"], rng)
    assert pick == 0
    assert probs == [1.0, 0.0]