# SPDX-License-Identifier: Apache-2.0
"""esl_native Lab roles and validator (D2)."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from nandatown.sim.agents import SimAgent, role
from nandatown.sim.validators import Trace, _check, _missing, validator

from esl_deploy.config import SHARING_LABEL_OFF, SHARING_LABEL_UNTESTED, SharingMode
from esl_deploy.selector import PartnerSelector
from esl_deploy.trace import learner_snapshot
from esl_town.core import ESLLearner, NoSharingCleanLearner

from demos.esl_native.replay_native import replay_native_buyer
from demos.esl_native.rng import delivery_rng
from demos.esl_native.types_table import ILLUSTRATIVE_TYPES, LABEL_TO_SIGNAL, sample_label

SKU_DEFAULT = "widget"


def _emit_flush(api, learner, buyer: str, round_idx: int, *, sharing_label: str) -> None:
    flush = getattr(learner, "last_prototype_flush", None)
    if not flush:
        return
    detail = {"round": round_idx, "buyer": buyer, "sharing_label": sharing_label, **flush}
    api.observe("esl_native_prototype_flush", buyer, detail)


@role("esl_native_coordinator")
class ESLNativeCoordinator(SimAgent):
    def on_start(self) -> None:
        self._seed = int(self.config.get("market_seed", self.api._engine.spec.seed))
        self._t = int(self.config["T"])
        self._switch = int(self.config["switch_round"])
        self._sku = self.config.get("sku", SKU_DEFAULT)
        self._sellers = list(self.config.get("sellers", []))
        self.api.later(0.2, lambda: self._kick(1))

    def _kick(self, round_idx: int) -> None:
        if round_idx > self._t:
            return
        if round_idx == self._switch:
            for i, name in enumerate(self._sellers):
                new_type = (i + 1) % len(ILLUSTRATIVE_TYPES)
                self.api.send(name, "esl_native_set_type", {"type_idx": new_type, "round": round_idx})
                self.api.observe(
                    "typed_seller_switch",
                    name,
                    {"round": round_idx, "seller": name, "new_type_idx": new_type},
                )
        buyer = str(self.config.get("buyer_name", "buyer-1"))
        self.api.send(buyer, "esl_native_round", {"round": round_idx, "sku": self._sku})
        self.api.later(0.3, lambda r=round_idx + 1: self._kick(r))


@role("typed_seller")
class TypedSeller(SimAgent):
    def on_start(self) -> None:
        c = self.config
        self._seed = int(c.get("market_seed", self.api._engine.spec.seed))
        self.stock = int(c.get("stock", 50))
        self.type_idx = int(c.get("initial_type", 0))
        sku = c.get("sku", SKU_DEFAULT)
        self.api.register([f"sell.{sku}"], {"sku": sku, "ask_cents": c["ask_cents"]})

    def handle_esl_native_set_type(self, msg: dict[str, Any]) -> None:
        self.type_idx = int(msg["body"]["type_idx"])

    def handle_quote_request(self, msg: dict[str, Any]) -> None:
        self.api.reply(
            msg,
            "quote_response",
            {"sku": self.config.get("sku", SKU_DEFAULT), "unit_cents": self.config["ask_cents"]},
        )

    def handle_nego_offer(self, msg: dict[str, Any]) -> None:
        nid = msg["body"]["nid"]
        offered = msg["body"]["cents"]
        floor = int(self.config["floor_cents"])
        neg = self.api._engine.layers["negotiation"]
        if offered >= floor:
            cents = neg.accept(nid, self.name)
            self.api.reply(msg, "nego_accepted", {"nid": nid, "cents": cents})
        else:
            counter = max(floor, (offered + int(self.config["ask_cents"])) // 2)
            neg.offer(nid, self.name, counter)
            self.api.reply(msg, "nego_counter", {"nid": nid, "cents": counter})

    def handle_purchase_order(self, msg: dict[str, Any]) -> None:
        body = msg["body"]
        if self.stock < int(body["quantity"]):
            self.api.reply(msg, "order_rejected", {"order_id": body["order_id"], "reason": "out of stock"})
            return
        self.stock -= int(body["quantity"])
        round_idx = int(body.get("round", 0))
        rng = delivery_rng(self._seed, self.name, round_idx)
        probs = ILLUSTRATIVE_TYPES[self.type_idx % len(ILLUSTRATIVE_TYPES)]
        label = sample_label(rng, probs)
        self.api.reply(
            msg,
            "delivery",
            {
                "order_id": body["order_id"],
                "sku": body["sku"],
                "quantity": body["quantity"],
                "label": label,
                "round": round_idx,
            },
        )


@role("esl_native_buyer")
class ESLNativeBuyer(SimAgent):
    def on_start(self) -> None:
        c = self.config
        self._seed = int(c.get("market_seed", self.api._engine.spec.seed))
        sharing = SharingMode.UNTESTED if str(c.get("sharing", "off")).lower() == "untested" else SharingMode.OFF
        self._sharing_label = SHARING_LABEL_UNTESTED if sharing is SharingMode.UNTESTED else SHARING_LABEL_OFF
        self._sellers_cfg = [str(s) for s in c["sellers"]]
        self._sku = c.get("sku", SKU_DEFAULT)
        self._cap = int(c["cap_cents"])
        self._qty = int(c.get("quantity", 1))
        self._ask = int(c.get("ask_cents", 2000))
        self._selector = PartnerSelector(
            seed=self._seed,
            buyer_name=self.name,
            sharing=sharing,
            cold_start_n=int(c.get("cold_start_n", 5)),
            mode="C",
            fallback_action="decline",
        )
        self._quotes: dict[str, int] = {}
        self._completed: set[str] = set()
        self._rated: set[str] = set()
        self._await_quote: str | None = None
        self._round_idx = 0
        self.api.register(["buy"])
        self._emit_theta_init()
        self._emit_selector_config()

    def _emit_selector_config(self) -> None:
        learner = self._selector._learner
        self.api.observe(
            "esl_native_selector_config",
            self.name,
            {
                "K": int(learner.K),
                "A": int(learner.A),
                "M": int(learner.M),
                "gamma": float(learner.gamma),
                "eta": float(learner.eta),
                "delta": float(learner.delta),
                "lambda": float(self._selector._lam),
                "mode": self._selector._mode,
                "sharing_label": self._sharing_label,
            },
        )

    def _emit_theta_init(self) -> None:
        learner = self._selector._learner
        if isinstance(learner, NoSharingCleanLearner):
            th = learner.get_shared_theta()
            payload = {"theta": th, "shared_initial": th, "sharing_label": self._sharing_label}
        else:
            payload = {"theta": learner.get_theta(), "sharing_label": self._sharing_label}
        self.api.observe("esl_native_theta_init", self.name, payload)

    def _build_slate(self) -> tuple[list[str], list[str]]:
        cap = f"sell.{self._sku}"
        cards = self.api.lookup(cap)
        found = {c["name"] for c in cards}
        slate = [s for s in self._sellers_cfg if s in found]
        dropped = [s for s in self._sellers_cfg if s not in found]
        return slate, dropped

    def _stock_fallback(self, slate: list[str]) -> tuple[str, str]:
        """Disclosed tie-break only; no whole-slate quote (flat asks, quote-after-pick)."""
        pref = self.api.recall("preferred_seller")
        if pref and pref in slate:
            return str(pref), "preferred_memory"
        if slate:
            return min(slate), "name_tiebreak"
        return self._sellers_cfg[0], "empty_slate"

    def handle_esl_native_round(self, msg: dict[str, Any]) -> None:
        round_idx = int(msg["body"]["round"])
        self._quotes = {}
        slate, dropped = self._build_slate()
        if dropped:
            self.api.observe(
                "esl_native_slate",
                self.name,
                {"round": round_idx, "dropped_from_lookup": dropped, "sharing_label": self._sharing_label},
            )
        self._selector.register_opportunities(slate)
        fallback, fb_reason = self._stock_fallback(slate)
        picked, tr = self._selector.choose_partner(slate, fallback)
        choice_detail: dict[str, Any] = {
            "round": round_idx,
            "candidates": slate,
            "fallback_partner": fallback,
            "picked_index": tr.get("picked_index"),
            "stock_fallback_reason": fb_reason,
            "picked_seller": picked,
            "sharing_label": self._sharing_label,
            **{k: v for k, v in tr.items() if k not in ("sharing_label",)},
        }
        if tr.get("marker"):
            choice_detail["marker"] = tr["marker"]
        if tr.get("action_probs") is not None:
            choice_detail["action_probs"] = tr["action_probs"]
        self.api.observe("esl_native_partner_choice", self.name, choice_detail)

        if tr.get("marker") == "fallback: cold_start":
            self.api.observe(
                "esl_native_cold_round",
                self.name,
                {
                    "round": round_idx,
                    "opportunities": dict(self._selector._cold.opportunity_counts),
                    "sharing_label": self._sharing_label,
                    "stock_fallback_reason": fb_reason,
                },
            )
            return

        self._round_idx = round_idx
        self._await_quote = picked
        self.api.send(picked, "quote_request", {"sku": self._sku})

    def handle_quote_response(self, msg: dict[str, Any]) -> None:
        self._quotes[msg["sender"]] = int(msg["body"]["unit_cents"])
        if self._await_quote and msg["sender"] == self._await_quote:
            self._continue_trade(self._round_idx, self._await_quote)
            self._await_quote = None

    def _continue_trade(self, round_idx: int, seller: str) -> None:
        if seller not in self._quotes:
            return
        ask = self._quotes[seller]
        nid = self.api.negotiation_start(seller, self._sku)
        offer = min(ask, self._cap)
        self.api.negotiation_offer(nid, offer)
        self.api.send(seller, "nego_offer", {"nid": nid, "cents": offer})
        self._pending = (round_idx, seller, nid, offer)

    def handle_nego_accepted(self, msg: dict[str, Any]) -> None:
        if not hasattr(self, "_pending"):
            return
        round_idx, seller, nid, offer = self._pending
        order_id = f"order-{self.name}-{round_idx}"
        total = offer * self._qty
        self.api.pay(seller, total, memo=order_id)
        self.api.send(
            seller,
            "purchase_order",
            {"nid": nid, "order_id": order_id, "sku": self._sku, "quantity": self._qty, "unit_cents": offer, "round": round_idx},
        )

    def handle_delivery(self, msg: dict[str, Any]) -> None:
        body = msg["body"]
        order_id = str(body["order_id"])
        seller = msg["sender"]
        label = str(body.get("label", "partial"))
        signal = int(LABEL_TO_SIGNAL.get(label, 1))
        if order_id in self._completed:
            self.api.observe("duplicate_recognized", order_id, {"kind": "delivery"})
            tr_dup = self._selector.observe(seller, signal, order_id)
            tr_dup["outcome_id"] = order_id
            tr_dup["round"] = int(body.get("round", 0))
            self.api.observe("esl_native_observe", self.name, tr_dup)
            return
        self._completed.add(order_id)
        learner = self._selector._learner
        b_snap = list(learner.get_belief(seller))
        tr_obs = self._selector.observe(seller, signal, order_id)
        tr_obs["round"] = int(body.get("round", 0))
        tr_obs["buyer"] = self.name
        tr_obs["seller"] = seller
        tr_obs["outcome_id"] = order_id
        self.api.observe("esl_native_observe", self.name, tr_obs)
        detail: dict[str, Any] = {
            "round": int(body.get("round", 0)),
            "buyer": self.name,
            "seller": seller,
            "signal": signal,
            "label": label,
            "b_snap": b_snap,
            "outcome_id": order_id,
            "posterior": list(learner.get_belief(seller)),
            "sharing_label": self._sharing_label,
        }
        self.api.observe("esl_native_belief_update", self.name, detail)
        _emit_flush(
            self.api,
            learner,
            self.name,
            int(body.get("round", 0)),
            sharing_label=self._sharing_label,
        )

        if order_id not in self._rated:
            outcome = "good" if label == "full" else "bad"
            self.api.rate(seller, outcome)
            self._rated.add(order_id)
            self.api.observe(
                "esl_native_rating",
                self.name,
                {
                    "round": int(body.get("round", 0)),
                    "order_id": order_id,
                    "seller": seller,
                    "label": label,
                    "rate_outcome": outcome,
                    "signal": signal,
                    "sharing_label": self._sharing_label,
                },
            )
        self.api.remember("preferred_seller", seller)


def _buyer_names(spec) -> list[str]:
    return [a.name for a in spec.agents if a.role == "esl_native_buyer"]


@validator("esl_native")
def esl_native_validator(spec, trace: Trace) -> list:
    buyers = _buyer_names(spec)
    if not buyers:
        return [_missing("esl_native_buyer", "no esl_native_buyer in spec")]

    stages = []
    ok_all = True
    ev_fail: list[str] = []
    for buyer in buyers:
        ok, fails = replay_native_buyer(trace.events, spec=spec, buyer=buyer)
        ok_all = ok_all and ok
        ev_fail.extend(fails[:4])

    stages.append(
        _check(
            "esl_native_d1_replay",
            ok_all,
            trace.ids("esl_native_partner_choice")[:8],
            "; ".join(ev_fail[:4]) or "replay mismatch",
        )
    )

    switches = trace.find("typed_seller_switch")
    stages.append(
        _check(
            "typed_seller_switch",
            len(switches) >= 1,
            [e.event_id for e in switches[:8]],
            "need at least one type switch",
        )
    )

    cold = trace.find("esl_native_cold_round")
    stages.append(
        _check(
            "esl_native_cold_start",
            len(cold) >= 5,
            [e.event_id for e in cold[:8]],
            "expected cold-start rounds traced (>=5)",
        )
    )

    choices = trace.find("esl_native_partner_choice")
    choice_ok = True
    for ev in choices:
        d = ev.detail
        if d.get("marker") == "fallback: cold_start":
            continue
        if d.get("draw") != "logit" and d.get("picked_index") is None:
            choice_ok = False
    stages.append(
        _check(
            "esl_native_choice_shape",
            choice_ok,
            [e.event_id for e in choices[:8]],
            "non-fallback choices must be logit draws",
        )
    )

    rep = trace.find("reputation_updated")
    stages.append(
        _check(
            "esl_native_reputation",
            len(rep) >= 1,
            [e.event_id for e in rep[:8]],
            "need reputation_updated from rate()",
        )
    )

    return stages