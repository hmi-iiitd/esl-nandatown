# SPDX-License-Identifier: Apache-2.0
"""PRD §6 primary pseudo-regret, implemented from the PRD text alone.

Resolutions of ambiguous sentences, fixed here so M4 recomputation has one reading:

1. A triple exists only for a recorded switch of seller j at round t*. The rounds
   before j's first switch are cold start. They are not a primary triple.
2. The switch is applied at the start of t*, before matching, so round t* is in
   the window. The next switch round is not. With rounds numbered 1..T, a seller
   with no later switch keeps rounds t*..T. The exclusive end is the next switch
   round, or T+1 when the regime lasts through the horizon. Reading the
   parenthetical "or T" as an exclusive end would drop round T.
3. Mode C credits the same slate loss to every offered seller. The oracle is the
   best of the three candidates under the direct-payoff row and those sellers'
   true types. The drawn action is the picked seller.
4. The primary loss is the expected payoff of the oracle action minus the
   expected payoff of the action actually drawn, both under the true signal
   distributions. It is not the realized signal's payoff. A second number,
   ``policy_run_value``, replaces the drawn action with the mixture in
   ``action_probs``. That mixture is the expectation of the primary loss given
   the draw. The PRD names the drawn action, so ``run_value`` is the primary.
"""

from __future__ import annotations

from typing import Any, Mapping

# PRD §4. Signal order (good, poor, defect). Types: reliable, sloppy, defector.
EMISSIONS: tuple[tuple[float, float, float], ...] = (
    (0.8, 0.1, 0.1),
    (0.1, 0.8, 0.1),
    (0.1, 0.1, 0.8),
)
# PREREG §6.11. Used only when catalogue_peak is set. The registered value is 0.6.
BLURRED: tuple[tuple[float, float, float], ...] = (
    (0.6, 0.2, 0.2),
    (0.2, 0.6, 0.2),
    (0.2, 0.2, 0.6),
)
# Mode X actions: direct, escrow, decline.
PAYOFF_X: tuple[tuple[float, float, float], ...] = (
    (1.0, -0.4, -1.0),
    (0.2, 0.6, -0.5),
    (0.0, 0.0, 0.0),
)
PAYOFF_DIRECT: tuple[float, float, float] = PAYOFF_X[0]
MIN_OPPORTUNITIES = 5


def _eu(payoff_row: tuple[float, float, float], emission: tuple[float, float, float]) -> float:
    return payoff_row[0] * emission[0] + payoff_row[1] * emission[1] + payoff_row[2] * emission[2]


def _kind(event: Any) -> str:
    if isinstance(event, dict):
        return str(event.get("kind", ""))
    return str(getattr(event, "kind", ""))


def _detail(event: Any) -> dict:
    if isinstance(event, dict):
        detail = event.get("detail")
        if isinstance(detail, dict):
            return detail
        return event
    detail = getattr(event, "detail", {})
    return dict(detail or {})


def _observer(event: Any) -> str:
    if isinstance(event, dict):
        return str(event.get("observer", event.get("subject", "")))
    return str(getattr(event, "observer", ""))


def _subject(event: Any) -> str:
    if isinstance(event, dict):
        return str(event.get("subject", ""))
    return str(getattr(event, "subject", ""))


def _mean(values: list[float]) -> float:
    return sum(values) / len(values)


def primary_pseudo_regret(
    events: list[Any],
    *,
    horizon: int,
    mode: str,
    buyers: list[str],
    sellers: list[str],
    seller_index: Mapping[str, int],
    emission_ramp: int | None = None,
    catalogue_peak: float | None = None,
    triples: list | None = None,
) -> dict[str, Any]:
    """Run-level primary metric and the kept / dropped triple counts.

    ``seller_index`` uses the scenario's 1-based index. Initial type is
    ``(index - 1) mod 3``. Switch events must carry ``old_type`` equal to the
    type in force on the previous round.
    """
    mode = mode.upper()
    if mode not in ("X", "C"):
        raise ValueError(f"mode must be X or C, got {mode!r}")
    horizon = int(horizon)
    if horizon < 1:
        raise ValueError("horizon must be positive")

    switches: dict[str, list[tuple[int, int, int]]] = {s: [] for s in sellers}
    draws: dict[tuple[str, int], dict] = {}
    for event in events:
        kind = _kind(event)
        detail = _detail(event)
        if kind == "esl_seller_switch":
            seller = str(detail.get("seller", _subject(event)))
            if seller not in switches:
                continue
            switches[seller].append(
                (int(detail["round"]), int(detail["old_type"]), int(detail["new_type"]))
            )
        elif kind == "esl_action_draw":
            buyer = str(detail.get("buyer", _observer(event)))
            draws[(buyer, int(detail["round"]))] = detail

    for seller, rows in switches.items():
        rows.sort(key=lambda item: item[0])
        expected = (int(seller_index[seller]) - 1) % 3
        cleaned: list[tuple[int, int, int]] = []
        for round_idx, old_type, new_type in rows:
            if old_type != expected:
                raise ValueError(
                    f"{seller} switch at {round_idx} records old_type {old_type}, "
                    f"type in force was {expected}"
                )
            cleaned.append((round_idx, old_type, new_type))
            expected = new_type
        switches[seller] = cleaned

    catalogue = EMISSIONS
    if catalogue_peak is not None:
        if abs(float(catalogue_peak) - 0.6) > 1e-12:
            raise ValueError("the held-out catalogue peak is 0.6")
        catalogue = BLURRED
    ramp = None if emission_ramp is None else int(emission_ramp)
    ages = _ages_at_trade(switches, sellers, horizon)

    def type_at(seller: str, round_idx: int) -> int:
        current = (int(seller_index[seller]) - 1) % 3
        for round_sw, _old, new_type in switches[seller]:
            if round_sw <= round_idx:
                current = new_type
            else:
                break
        return current

    def emission_of(seller: str, round_idx: int) -> tuple[float, float, float]:
        mature = catalogue[type_at(seller, round_idx)]
        if ramp is None:
            return mature
        # Age 0 on a switch round, before the trade, then +1 at the end of every round.
        blend = min(ages[seller][round_idx] / ramp, 1.0) if ramp > 0 else 1.0
        return tuple((1.0 - blend) / 3.0 + blend * value for value in mature)

    kept: list[float] = []
    kept_policy: list[float] = []
    n_dropped = 0
    probs_support_draw = True

    for seller in sellers:
        starts = [row[0] for row in switches[seller]]
        for idx, t_star in enumerate(starts):
            t_next = starts[idx + 1] if idx + 1 < len(starts) else horizon + 1
            for buyer in buyers:
                losses: list[float] = []
                policy_losses: list[float] = []
                for round_idx in range(t_star, t_next):
                    detail = draws.get((buyer, round_idx))
                    if detail is None:
                        continue
                    if str(detail.get("mode", mode)).upper() != mode:
                        raise ValueError(
                            f"draw at round {round_idx} is mode {detail.get('mode')}, expected {mode}"
                        )
                    scored = _score_draw(detail, seller, mode, emission_of, round_idx)
                    if scored is None:
                        continue
                    drawn_loss, policy_loss, supported = scored
                    losses.append(drawn_loss)
                    policy_losses.append(policy_loss)
                    if not supported:
                        probs_support_draw = False
                if len(losses) >= MIN_OPPORTUNITIES:
                    value = _mean(losses)
                    kept.append(value)
                    kept_policy.append(_mean(policy_losses))
                    if triples is not None:
                        triples.append(
                            {
                                "seller": seller,
                                "buyer": buyer,
                                "t_star": t_star,
                                "length": t_next - t_star,
                                "n_opp": len(losses),
                                "loss": value,
                            }
                        )
                else:
                    n_dropped += 1

    return {
        "run_value": _mean(kept) if kept else None,
        "policy_run_value": _mean(kept_policy) if kept_policy else None,
        "n_kept": len(kept),
        "n_dropped": n_dropped,
        "probs_support_draw": probs_support_draw,
    }


def _ages_at_trade(
    switches: dict[str, list[tuple[int, int, int]]],
    sellers: list[str],
    horizon: int,
) -> dict[str, list[int]]:
    """Age in force at the trade in each round. Index 0 is unused."""
    ages: dict[str, list[int]] = {}
    for seller in sellers:
        switch_rounds = {row[0] for row in switches[seller]}
        row = [0] * (horizon + 1)
        age = 0
        for round_idx in range(1, horizon + 1):
            if round_idx in switch_rounds:
                age = 0
            row[round_idx] = age
            age += 1
        ages[seller] = row
    return ages


def _score_draw(
    detail: dict,
    seller: str,
    mode: str,
    emission_of,
    round_idx: int,
) -> tuple[float, float, bool] | None:
    if mode == "X":
        if str(detail.get("seller", "")) != seller:
            return None
        emission = emission_of(seller, round_idx)
        action_eus = [_eu(row, emission) for row in PAYOFF_X]
        oracle = max(action_eus)
        action = int(detail["action"])
        probs = [float(p) for p in detail.get("action_probs", [])]
        supported = len(probs) == 3 and probs[action] > 0.0
        policy_eu = (
            sum(probs[i] * action_eus[i] for i in range(3)) if len(probs) == 3 else action_eus[action]
        )
        return oracle - action_eus[action], oracle - policy_eu, supported

    candidates = [str(c) for c in detail.get("candidates", [])]
    if seller not in candidates:
        return None
    seller_eus = [_eu(PAYOFF_DIRECT, emission_of(name, round_idx)) for name in candidates]
    oracle = max(seller_eus)
    picked = str(detail["picked_seller"])
    if "picked_index" in detail:
        recorded = candidates[int(detail["picked_index"])]
        if recorded != picked:
            raise ValueError(f"picked_index {detail['picked_index']} is {recorded}, not {picked}")
    if picked not in candidates:
        raise ValueError(f"picked seller {picked} is not in the slate {candidates}")
    drawn_eu = seller_eus[candidates.index(picked)]
    probs = [float(p) for p in detail.get("action_probs", [])]
    supported = len(probs) == len(candidates) and probs[candidates.index(picked)] > 0.0
    if len(probs) == len(candidates):
        policy_eu = sum(probs[i] * seller_eus[i] for i in range(len(candidates)))
    else:
        policy_eu = drawn_eu
    return oracle - drawn_eu, oracle - policy_eu, supported


def run_hand_traces() -> None:
    """Window rules on a constructed trace. Payoffs are checked against PRD §4."""
    reliable = _eu(PAYOFF_DIRECT, EMISSIONS[0])
    sloppy_direct = _eu(PAYOFF_DIRECT, EMISSIONS[1])
    sloppy_escrow = _eu(PAYOFF_X[1], EMISSIONS[1])
    if abs(reliable - 0.66) > 1e-12:
        raise AssertionError(f"reliable direct EU {reliable}")
    if abs(sloppy_direct - (-0.32)) > 1e-12:
        raise AssertionError(f"sloppy direct EU {sloppy_direct}")
    if abs(sloppy_escrow - 0.45) > 1e-12:
        raise AssertionError(f"sloppy escrow EU {sloppy_escrow}")
    drawn_x = 0.45 - sloppy_direct  # direct against a sloppy seller
    policy_x = 0.45 - (0.5 * sloppy_direct + 0.5 * sloppy_escrow)

    def draw_x(buyer: str, round_idx: int, action: int, probs: list[float]) -> dict:
        return {
            "kind": "esl_action_draw",
            "observer": buyer,
            "subject": buyer,
            "detail": {
                "round": round_idx,
                "mode": "X",
                "seller": "seller-1",
                "action": action,
                "action_probs": probs,
            },
        }

    events: list[dict] = [
        {
            "kind": "esl_seller_switch",
            "observer": "town",
            "subject": "seller-1",
            "detail": {"round": 10, "seller": "seller-1", "old_type": 0, "new_type": 1},
        }
    ]
    # Before the switch: must not enter the triple.
    for round_idx in (1, 2, 3):
        events.append(draw_x("buyer-1", round_idx, 2, [0.0, 0.0, 1.0]))
    for round_idx in range(10, 15):
        events.append(draw_x("buyer-1", round_idx, 0, [0.5, 0.5, 0.0]))
    # Four meetings: dropped.
    for round_idx in range(10, 14):
        events.append(draw_x("buyer-2", round_idx, 1, [0.0, 1.0, 0.0]))

    out = primary_pseudo_regret(
        events,
        horizon=20,
        mode="X",
        buyers=["buyer-1", "buyer-2"],
        sellers=["seller-1"],
        seller_index={"seller-1": 1},
    )
    if out["n_kept"] != 1 or out["n_dropped"] != 1:
        raise AssertionError(out)
    if abs(out["run_value"] - drawn_x) > 1e-12:
        raise AssertionError((out["run_value"], drawn_x))
    if abs(out["policy_run_value"] - policy_x) > 1e-12:
        raise AssertionError((out["policy_run_value"], policy_x))
    if out["probs_support_draw"] is not True:
        raise AssertionError(out)

    # Mode C. seller-1 becomes sloppy, seller-2 becomes reliable, seller-3 stays a defector.
    events_c: list[dict] = [
        {
            "kind": "esl_seller_switch",
            "observer": "town",
            "subject": "seller-1",
            "detail": {"round": 5, "seller": "seller-1", "old_type": 0, "new_type": 1},
        },
        {
            "kind": "esl_seller_switch",
            "observer": "town",
            "subject": "seller-2",
            "detail": {"round": 5, "seller": "seller-2", "old_type": 1, "new_type": 0},
        }
    ]
    slate = ["seller-1", "seller-2", "seller-3"]
    # Round 2 is before both switches.
    events_c.append(
        {
            "kind": "esl_action_draw",
            "observer": "buyer-1",
            "subject": "buyer-1",
            "detail": {
                "round": 2,
                "mode": "C",
                "candidates": slate,
                "picked_seller": "seller-3",
                "action_probs": [0.0, 0.0, 1.0],
            },
        }
    )
    for round_idx in range(5, 10):
        events_c.append(
            {
                "kind": "esl_action_draw",
                "observer": "buyer-1",
                "subject": "buyer-1",
                "detail": {
                    "round": round_idx,
                    "mode": "C",
                    "candidates": slate,
                    "picked_seller": "seller-1",
                    "action_probs": [1.0, 0.0, 0.0],
                },
            }
        )
    eus = {
        "seller-1": _eu(PAYOFF_DIRECT, EMISSIONS[1]),
        "seller-2": _eu(PAYOFF_DIRECT, EMISSIONS[0]),
        "seller-3": _eu(PAYOFF_DIRECT, EMISSIONS[2]),
    }
    loss_c = max(eus.values()) - eus["seller-1"]
    out_c = primary_pseudo_regret(
        events_c,
        horizon=12,
        mode="C",
        buyers=["buyer-1"],
        sellers=slate,
        seller_index={"seller-1": 1, "seller-2": 2, "seller-3": 3},
    )
    # seller-3 never switches, so only the two switched sellers have triples.
    if out_c["n_kept"] != 2 or out_c["n_dropped"] != 0:
        raise AssertionError(out_c)
    if abs(out_c["run_value"] - loss_c) > 1e-12:
        raise AssertionError((out_c["run_value"], loss_c))

    # No switches: no primary triples, including a long cold start.
    cold = primary_pseudo_regret(
        [draw_x("buyer-1", r, 0, [1.0, 0.0, 0.0]) for r in range(1, 11)],
        horizon=10,
        mode="X",
        buyers=["buyer-1"],
        sellers=["seller-1"],
        seller_index={"seller-1": 1},
    )
    if cold["n_kept"] != 0 or cold["n_dropped"] != 0 or cold["run_value"] is not None:
        raise AssertionError(cold)


if __name__ == "__main__":
    run_hand_traces()
    print("hand traces ok")
