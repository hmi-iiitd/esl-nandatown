# SPDX-License-Identifier: Apache-2.0
"""Hand-built traces for experiments/M3/metrics.py."""

import math

from experiments.M3.metrics import (
    all_encounter_regret,
    all_encounter_regret_policy,
    cold_start_regret,
    log_loss,
    primary_pseudo_regret,
)


class E:
    def __init__(self, kind, observer, detail):
        self.kind = kind
        self.observer = observer
        self.detail = detail


def test_primary_regret_drops_short_window():
    events = []
    buyers = ["b1"]
    sellers = ["s1"]
    sidx = {"s1": 1}
    for r in range(1, 4):
        events.append(
            E(
                "esl_matching",
                "town",
                {
                    "round": r,
                    "assignments": {"b1": {"mode": "X", "assigned": "s1"}},
                },
            )
        )
        events.append(
            E(
                "esl_action_draw",
                "b1",
                {
                    "round": r,
                    "action": 0,
                    "action_probs": [1.0, 0.0, 0.0],
                    "mode": "X",
                },
            )
        )
    m = primary_pseudo_regret(
        events=events,
        mode="X",
        buyers=buyers,
        sellers=sellers,
        seller_indices=sidx,
        seed=1,
        t=3,
        interval_i=3,
        hazard_h=0.0,
        min_ops=5,
    )
    assert m["triples_kept"] == 0
    assert m["triples_dropped"] >= 1  # post-switch window at t*=3 has only one round


def test_primary_regret_window_stops_before_next_switch():
    """Losses after the next switch must not enter the triple window."""
    events = []
    buyers = ["b1"]
    sellers = ["s1"]
    sidx = {"s1": 1}
    # hazard 0, I=2 → first switch at round 2; window [2,4) is rounds 2–3 only.
    for r in range(1, 5):
        events.append(
            E(
                "esl_matching",
                "town",
                {
                    "round": r,
                    "assignments": {"b1": {"mode": "X", "assigned": "s1"}},
                },
            )
        )
        events.append(
            E(
                "esl_action_draw",
                "b1",
                {
                    "round": r,
                    "action": 1,
                    "action_probs": [0.0, 1.0, 0.0],
                    "mode": "X",
                },
            )
        )
    m = primary_pseudo_regret(
        events=events,
        mode="X",
        buyers=buyers,
        sellers=sellers,
        seller_indices=sidx,
        seed=99,
        t=4,
        interval_i=2,
        hazard_h=0.0,
        min_ops=2,
    )
    assert m["triples_kept"] >= 1


def test_pre_first_switch_segment_excluded():
    """Rounds before the seller's first switch must not form a PRD §6 triple."""
    events = []
    buyers = ["b1"]
    sellers = ["s1"]
    sidx = {"s1": 1}
    # First switch at round 3 (hazard 0, I=3); only rounds >=3 count toward t*=3 window.
    for r in range(1, 12):
        events.append(
            E(
                "esl_matching",
                "town",
                {
                    "round": r,
                    "assignments": {"b1": {"mode": "X", "assigned": "s1"}},
                },
            )
        )
        events.append(
            E(
                "esl_action_draw",
                "b1",
                {
                    "round": r,
                    "action": 0,
                    "action_probs": [1.0, 0.0, 0.0],
                    "mode": "X",
                },
            )
        )
    m = primary_pseudo_regret(
        events=events,
        mode="X",
        buyers=buyers,
        sellers=sellers,
        seller_indices=sidx,
        seed=1,
        t=11,
        interval_i=3,
        hazard_h=0.0,
        min_ops=2,
    )
    early = []
    for r in range(1, 3):
        early.append(
            E(
                "esl_matching",
                "town",
                {"round": r, "assignments": {"b1": {"mode": "X", "assigned": "s1"}}},
            )
        )
        early.append(
            E(
                "esl_action_draw",
                "b1",
                {"round": r, "action": 0, "action_probs": [1.0, 0.0, 0.0], "mode": "X"},
            )
        )
    m_early = primary_pseudo_regret(
        events=early,
        mode="X",
        buyers=buyers,
        sellers=sellers,
        seller_indices=sidx,
        seed=1,
        t=2,
        interval_i=3,
        hazard_h=0.0,
        min_ops=2,
    )
    assert m_early["triples_kept"] == 0
    assert m["triples_kept"] >= 1


def test_all_encounter_uses_drawn_not_mixture():
    buyers = ["b1"]
    sellers = ["s1"]
    events = []
    for r in range(1, 6):
        events.append(
            E(
                "esl_matching",
                "town",
                {"round": r, "assignments": {"b1": {"mode": "X", "assigned": "s1"}}},
            )
        )
        events.append(
            E(
                "esl_action_draw",
                "b1",
                {
                    "round": r,
                    "mode": "X",
                    "action": 2,
                    "action_probs": [1.0, 0.0, 0.0],
                },
            )
        )
    drawn = all_encounter_regret(
        events=events,
        mode="X",
        buyers=buyers,
        sellers=sellers,
        seller_indices={"s1": 1},
        seed=7,
        t=5,
        interval_i=5,
        hazard_h=0.0,
    )
    pol = all_encounter_regret_policy(
        events=events,
        mode="X",
        buyers=buyers,
        sellers=sellers,
        seller_indices={"s1": 1},
        seed=7,
        t=5,
        interval_i=5,
        hazard_h=0.0,
    )
    assert drawn > pol + 1e-12


def test_log_loss_uses_signal_pred_on_action_draw():
    events = [
        E(
            "esl_action_draw",
            "b1",
            {
                "round": 1,
                "mode": "X",
                "learner": "Dirichlet",
                "pred": [0.8, 0.1, 0.1],
            },
        ),
        E(
            "esl_trade_outcome",
            "b1",
            {
                "round": 1,
                "buyer": "b1",
                "seller": "s1",
                "W": 1,
                "signal": 0,
            },
        ),
    ]
    ll = log_loss(events)
    assert abs(ll - (-math.log(0.8))) < 1e-9


def _adr004_fixture_events(*, action: int, probs: list[float]) -> list:
    buyers = ["b1"]
    events = []
    for r in range(1, 16):
        events.append(
            E(
                "esl_matching",
                "town",
                {"round": r, "assignments": {"b1": {"mode": "X", "assigned": "s1"}}},
            )
        )
        events.append(
            E(
                "esl_action_draw",
                "b1",
                {"round": r, "mode": "X", "action": action, "action_probs": probs},
            )
        )
    return events


def _adr004_metrics(events):
    return primary_pseudo_regret(
        events=events,
        mode="X",
        buyers=["b1"],
        sellers=["s1"],
        seller_indices={"s1": 1},
        seed=7,
        t=15,
        interval_i=5,
        hazard_h=0.0,
        min_ops=5,
    )


def test_adr004_drawn_primary_uses_action_not_mixture():
    """Rounds 5–9: oracle action is escrow; draw direct while policy targets escrow."""
    m = _adr004_metrics(_adr004_fixture_events(action=0, probs=[0.0, 1.0, 0.0]))
    assert m["triples_kept"] >= 1
    assert m["primary_pseudo_regret"] > m["policy_pseudo_regret"] + 1e-12


def test_adr004_policy_pseudo_regret_is_mixture():
    """When draw matches the mixture support, primary equals policy."""
    m = _adr004_metrics(_adr004_fixture_events(action=1, probs=[0.0, 1.0, 0.0]))
    assert m["triples_kept"] >= 1
    assert abs(m["primary_pseudo_regret"] - m["policy_pseudo_regret"]) < 1e-12


def test_adr004_floor_excess_regret():
    """Suboptimal draw regret exceeds the known-type λ=2 logit floor."""
    m = _adr004_metrics(_adr004_fixture_events(action=0, probs=[0.0, 1.0, 0.0]))
    assert m["triples_kept"] >= 1
    assert m["floor_excess_regret"] > 1e-12


def test_oracle_ramp_age_zero_uniform_drawn_loss_zero():
    """Reliable type at age 0: uniform emissions → equal EUs → zero drawn loss."""
    from experiments.M3.metrics import _drawn_loss_at, build_schedules

    sellers = ["seller-1"]
    sidx = {"seller-1": 1}
    switches = build_schedules(
        seed=11,
        sellers=sellers,
        seller_indices=sidx,
        t=200,
        interval_i=200,
        hazard_h=0.0,
    )
    d = {"action": 1, "action_probs": [0.2, 0.5, 0.3], "mode": "X"}
    assign = {"mode": "X", "assigned": "seller-1"}
    loss = _drawn_loss_at(
        d=d,
        assign=assign,
        mode="X",
        seller_indices=sidx,
        switches=switches,
        r=200,
        emission_ramp=80,
        catalogue_peak=None,
    )
    assert loss is not None
    assert abs(loss) < 1e-12


def test_oracle_blurred_catalogue_hand_trace():
    """Peak 0.6 row for type 0 at mature age matches payoff-oracle loss for one draw."""
    from esl_town.town.constants import PAYOFF_MODE_X
    from esl_town.town.schedule import blended_emission_probs

    from experiments.M3.metrics import _drawn_loss_at, build_schedules

    tp = blended_emission_probs(0, 80, emission_ramp=None, catalogue_peak=0.6)
    assert tp == (0.6, 0.2, 0.2)
    pay_x = PAYOFF_MODE_X
    utils = [sum(tp[s] * pay_x[a][s] for s in range(3)) for a in range(3)]
    oracle = max(utils)
    want = oracle - utils[0]
    sellers = ["seller-1"]
    sidx = {"seller-1": 1}
    switches = build_schedules(
        seed=5,
        sellers=sellers,
        seller_indices=sidx,
        t=200,
        interval_i=200,
        hazard_h=0.0,
    )
    loss = _drawn_loss_at(
        d={"action": 0, "action_probs": [1.0, 0.0, 0.0], "mode": "X"},
        assign={"mode": "X", "assigned": "seller-1"},
        mode="X",
        seller_indices=sidx,
        switches=switches,
        r=50,
        emission_ramp=None,
        catalogue_peak=0.6,
    )
    assert loss is not None
    assert abs(loss - want) < 1e-12


def test_b12b_primary_unchanged_with_emission_options_off():
    """One dev cell per mode: primary matches ee4fa98 dev_sweep.csv."""
    import csv
    from pathlib import Path

    from nandatown.sim.runner import load_plugin_files

    from experiments.M3.run_cell import run_m3_cell

    csv_path = Path(__file__).resolve().parents[2] / "experiments/M3/results/dev_sweep.csv"
    refs = {}
    for row in csv.DictReader(csv_path.open()):
        key = (row["mode"], row["row"], int(row["seed"]), int(row["J"]), int(row["T"]), int(row["I"]), float(row["h"]))
        refs[key] = float(row["primary_pseudo_regret"])
    plugin = "scenarios/esl_market_plugins.py"
    load_plugin_files([plugin])
    for mode, row in (("X", "ESL"), ("C", "No-Sharing-clean")):
        k = (mode, row, 0, 10, 500, 50, 0.01)
        rec = run_m3_cell(
            mode=mode,
            row=row,
            seed=0,
            j=10,
            t=500,
            interval_i=50,
            hazard_h=0.01,
            rho=0.9,
            plugin=plugin,
            plugins_loaded=True,
        )
        assert abs(rec["primary_pseudo_regret"] - refs[k]) < 1e-12