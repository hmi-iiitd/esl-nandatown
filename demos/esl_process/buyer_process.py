# SPDX-License-Identifier: Apache-2.0
"""ESL buyer over Town mailbox (persist before ack, E3)."""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path
from typing import Any

from nandatown.client import TownClient
from nandatown.participants.base import Journal, run_loop

from esl_deploy.config import SHARING_LABEL_OFF, SHARING_LABEL_UNTESTED, SharingMode
from esl_deploy.selector import PartnerSelector
from esl_deploy.trace import learner_snapshot
from esl_town.core import ESLLearner, NoSharingCleanLearner

from demos.esl_native.plugins import _emit_flush  # noqa: PLC2701 — reuse flush shape
from demos.esl_native.types_table import LABEL_TO_SIGNAL
from demos.esl_process.persist import append_trace, read_selector_state, write_selector_state
from demos.esl_process.protocol import (
    KIND_DELIVERY,
    KIND_ORDER,
    KIND_SLATE,
    KIND_TYPED_SELLER_SWITCH,
)

PREFERRED_FILE = "preferred_seller.txt"


def _sharing_from_env() -> tuple[SharingMode, str]:
    raw = str(os.environ.get("ESL_SHARING", "off")).lower()
    if raw == "untested":
        return SharingMode.UNTESTED, SHARING_LABEL_UNTESTED
    return SharingMode.OFF, SHARING_LABEL_OFF


def _trace(
    state_dir: str,
    kind: str,
    observer: str,
    detail: dict[str, Any],
    *,
    sharing_label: str | None = None,
) -> None:
    d = dict(detail)
    if kind.startswith("esl_native_") and sharing_label is not None:
        d.setdefault("sharing_label", sharing_label)
    subj = observer if kind.startswith("esl_native_") else str(d.get("seller", observer))
    append_trace(state_dir, {"kind": kind, "observer": observer, "subject": subj, "detail": d})


def _stock_fallback(state_dir: str, slate: list[str], sellers_cfg: list[str]) -> tuple[str, str]:
    pref_path = Path(state_dir) / PREFERRED_FILE
    if pref_path.is_file():
        pref = pref_path.read_text(encoding="utf-8").strip()
        if pref and pref in slate:
            return pref, "preferred_memory"
    if slate:
        return min(slate), "name_tiebreak"
    return sellers_cfg[0], "empty_slate"


def run(client: TownClient, name: str, token: str, state_dir: str,
        deadline_seconds: float = 120.0) -> int:
    seed = int(os.environ["ESL_MARKET_SEED"])
    sellers_cfg = [s.strip() for s in os.environ["ESL_SELLERS"].split(",") if s.strip()]
    sharing, sharing_label = _sharing_from_env()
    cold_start_n = int(os.environ.get("ESL_COLD_START_N", "5"))
    crash_after = int(os.environ.get("ESL_CRASH_AFTER_PERSIST_BEFORE_ACK", "0"))
    delivery_seq = {"n": 0}

    blob = read_selector_state(state_dir)
    if blob:
        selector = PartnerSelector.from_state(blob)
    else:
        selector = PartnerSelector(
            seed=seed,
            buyer_name=name,
            sharing=sharing,
            cold_start_n=cold_start_n,
            mode="C",
            fallback_action="decline",
        )
        learner = selector._learner
        if isinstance(learner, NoSharingCleanLearner):
            payload = {"theta": learner.get_shared_theta(), "sharing_label": sharing_label}
        else:
            payload = {"theta": learner.get_theta(), "sharing_label": sharing_label}
        _trace(state_dir, "esl_native_theta_init", name, payload, sharing_label=sharing_label)
        learner = selector._learner
        _trace(
            state_dir,
            "esl_native_selector_config",
            name,
            {
                "K": int(learner.K),
                "A": int(learner.A),
                "M": int(learner.M),
                "gamma": float(learner.gamma),
                "eta": float(learner.eta),
                "delta": float(learner.delta),
                "lambda": float(selector._lam),
                "mode": selector._mode,
                "sharing_label": sharing_label,
            },
            sharing_label=sharing_label,
        )

    journal = Journal(os.path.join(state_dir, "journal.db"))
    client.join_auto(name, token, os.environ.get("TOWN_GRANT"))

    def persist_selector() -> None:
        write_selector_state(state_dir, selector.to_state())

    def handler(claim: dict[str, Any]):
        mid = claim["message_id"]
        kind = claim["kind"]
        if kind == KIND_SLATE:
            if journal.seen(mid):
                return "processed", {"duplicate": True, "kind": KIND_SLATE}, []
            body = claim["body"]
            round_idx = int(body["round"])
            slate = [str(c) for c in body["candidates"]]
            dropped = body.get("dropped_from_lookup") or []
            if dropped:
                _trace(
                    state_dir,
                    "esl_native_slate",
                    name,
                    {"round": round_idx, "dropped_from_lookup": dropped},
                    sharing_label=sharing_label,
                )
            selector.register_opportunities(slate)
            fallback, fb_reason = _stock_fallback(state_dir, slate, sellers_cfg)
            picked, tr = selector.choose_partner(slate, fallback)
            choice_detail: dict[str, Any] = {
                "round": round_idx,
                "candidates": slate,
                "fallback_partner": fallback,
                "picked_index": tr.get("picked_index"),
                "stock_fallback_reason": fb_reason,
                "picked_seller": picked,
                "sharing_label": sharing_label,
                **{k: v for k, v in tr.items() if k not in ("sharing_label",)},
            }
            if tr.get("marker"):
                choice_detail["marker"] = tr["marker"]
            if tr.get("action_probs") is not None:
                choice_detail["action_probs"] = tr["action_probs"]
            _trace(state_dir, "esl_native_partner_choice", name, choice_detail, sharing_label=sharing_label)
            journal.record(mid, {"round": round_idx, "stage": "slate"})
            if tr.get("marker") == "fallback: cold_start":
                _trace(
                    state_dir,
                    "esl_native_cold_round",
                    name,
                    {
                        "round": round_idx,
                        "opportunities": dict(selector._cold.opportunity_counts),
                        "stock_fallback_reason": fb_reason,
                    },
                    sharing_label=sharing_label,
                )
                persist_selector()
                return "processed", {"round": round_idx, "kind": KIND_SLATE, "stage": "cold"}, []
            order_id = f"order-{name}-{round_idx}"
            replies = [
                {
                    "message_id": f"order-{order_id}",
                    "to": picked,
                    "kind": KIND_ORDER,
                    "body": {"round": round_idx, "order_id": order_id, "buyer": name},
                }
            ]
            persist_selector()
            return "processed", {"round": round_idx, "kind": KIND_SLATE, "stage": "ordered"}, replies

        if kind == KIND_TYPED_SELLER_SWITCH:
            if journal.seen(mid):
                return "processed", {"duplicate": True, "kind": KIND_TYPED_SELLER_SWITCH}, []
            body = claim["body"]
            seller = str(body["seller"])
            _trace(state_dir, "typed_seller_switch", seller, dict(body))
            journal.record(mid, {"switch": seller})
            return "processed", {"round": int(body["round"]), "kind": KIND_TYPED_SELLER_SWITCH}, []

        if kind == KIND_DELIVERY:
            body = claim["body"]
            round_idx = int(body["round"])
            order_id = str(body["order_id"])
            seller = str(body.get("seller", claim.get("from", "")))
            label = str(body.get("label", "partial"))
            signal = int(LABEL_TO_SIGNAL.get(label, 1))

            if journal.seen(mid):
                return "processed", {"duplicate": True, "round": round_idx, "kind": KIND_DELIVERY}, []

            learner = selector._learner
            b_snap = list(learner.get_belief(seller))
            tr_obs = selector.observe(seller, signal, order_id)
            tr_obs["round"] = round_idx
            tr_obs["buyer"] = name
            tr_obs["seller"] = seller
            tr_obs["outcome_id"] = order_id
            _trace(state_dir, "esl_native_observe", name, tr_obs, sharing_label=sharing_label)
            if tr_obs.get("marker") == "duplicate_ignored":
                persist_selector()
                journal.record(mid, {"order_id": order_id, "round": round_idx, "dup": True})
                return "processed", {"round": round_idx, "kind": KIND_DELIVERY, "duplicate_ignored": True}, []
            _trace(
                state_dir,
                "esl_native_belief_update",
                name,
                {
                    "round": round_idx,
                    "buyer": name,
                    "seller": seller,
                    "signal": signal,
                    "label": label,
                    "b_snap": b_snap,
                    "outcome_id": order_id,
                    "posterior": list(learner.get_belief(seller)),
                },
                sharing_label=sharing_label,
            )

            class _Api:
                def observe(self, k, obs, detail):
                    _trace(state_dir, k, obs, detail)

            _emit_flush(_Api(), learner, name, round_idx, sharing_label=sharing_label)
            persist_selector()
            delivery_seq["n"] += 1
            if crash_after and delivery_seq["n"] == crash_after:
                os._exit(94)
            journal.record(mid, {"order_id": order_id, "round": round_idx})
            Path(state_dir, PREFERRED_FILE).write_text(seller, encoding="utf-8")
            return "processed", {"round": round_idx, "kind": KIND_DELIVERY, "order_id": order_id}, []

        return "rejected", {"reason": f"unknown kind {kind}"}, []

    deadline = time.time() + deadline_seconds
    run_loop(client, handler, until=lambda: time.time() > deadline)
    return 0


def main() -> None:
    env = os.environ
    client = TownClient(env["TOWN_URL"], env["RUN_ID"])
    code = run(
        client,
        env["NAME"],
        env["TOKEN"],
        env["STATE_DIR"],
        deadline_seconds=float(env.get("DEADLINE", "120")),
    )
    sys.exit(code)


if __name__ == "__main__":
    main()