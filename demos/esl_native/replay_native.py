# SPDX-License-Identifier: Apache-2.0
"""Validator replay for esl_native traces (B8 / D1 parity standard)."""

from __future__ import annotations

from typing import Any

from esl_deploy.config import SharingMode
from esl_deploy.replay import DECISION_TOL, ReplayStats, _close, _max_abs, _theta_max_abs
from esl_deploy.selector import PartnerSelector
from esl_town.core import ESLLearner, NoSharingCleanLearner


def _buyer_cfg(spec, buyer: str) -> dict:
    for a in spec.agents:
        if a.name == buyer and a.role == "esl_native_buyer":
            return dict(a.config)
    raise KeyError(buyer)


def _sharing_from_cfg(cfg: dict) -> SharingMode:
    raw = str(cfg.get("sharing", "off")).lower()
    if raw == "untested":
        return SharingMode.UNTESTED
    return SharingMode.OFF


def replay_native_buyer(
    events: list[Any],
    *,
    spec,
    buyer: str,
    stats: ReplayStats | None = None,
) -> tuple[bool, list[str]]:
    st = stats if stats is not None else ReplayStats()
    failures: list[str] = []
    cfg = _buyer_cfg(spec, buyer)
    seed = int(cfg.get("market_seed", spec.seed))
    sharing = _sharing_from_cfg(cfg)

    evs = []
    for ev in events:
        evs.append(ev.model_dump() if hasattr(ev, "model_dump") else ev)

    log_choices = [e for e in evs if e.get("kind") == "esl_native_partner_choice" and e.get("observer") == buyer]
    log_beliefs = [e for e in evs if e.get("kind") == "esl_native_belief_update" and e["detail"].get("buyer") == buyer]
    log_flushes = [e for e in evs if e.get("kind") == "esl_native_prototype_flush" and e.get("observer") == buyer]

    sel = PartnerSelector(
        seed=seed,
        buyer_name=buyer,
        sharing=sharing,
        cold_start_n=int(cfg.get("cold_start_n", 5)),
        mode="C",
    )

    for ev in evs:
        if ev.get("kind") == "esl_native_theta_init" and ev.get("observer") == buyer:
            logged = ev["detail"]["theta"]
            got = sel._learner.get_theta() if isinstance(sel._learner, ESLLearner) else sel._learner.get_shared_theta()
            if isinstance(sel._learner, NoSharingCleanLearner):
                got = sel._learner.get_shared_theta()
            md = _theta_max_abs(got, logged)
            st.max_theta_diff = max(st.max_theta_diff, md)
            if md > DECISION_TOL:
                failures.append(f"theta_init max={md}")
            break

    timeline: list[tuple[int, str, dict]] = []
    for i, ev in enumerate(evs):
        k = ev.get("kind")
        if k == "esl_native_partner_choice" and ev.get("observer") == buyer:
            timeline.append((i, "choice", ev))
        elif k == "esl_native_belief_update" and ev["detail"].get("buyer") == buyer:
            timeline.append((i, "belief", ev))
        elif k == "esl_native_prototype_flush" and ev.get("observer") == buyer:
            timeline.append((i, "flush", ev))
    timeline.sort(key=lambda x: x[0])

    for _i, kind, ev in timeline:
        d = ev["detail"]
        if kind == "choice":
            st.draws_compared += 1
            cands = [str(c) for c in d["candidates"]]
            sel.register_opportunities(cands)
            fb = str(d["fallback_partner"])
            seller, tr = sel.choose_partner(cands, fb)
            marker = d.get("marker") or tr.get("marker")
            if marker == "fallback: cold_start":
                if tr.get("marker") != "fallback: cold_start":
                    failures.append(f"round {d.get('round')} fallback marker")
            else:
                if tr.get("draw") != "logit":
                    failures.append(f"round {d.get('round')} expected logit draw")
                pi = tr.get("picked_index")
                if pi is not None and int(d["picked_index"]) != int(pi):
                    failures.append(f"round {d.get('round')} pick mismatch")
                if not d.get("action_probs") or tr.get("action_probs") is None:
                    failures.append(f"round {d.get('round')} missing action_probs")
                elif d.get("action_probs") and tr.get("action_probs"):
                    md = _max_abs(d["action_probs"], tr["action_probs"])
                    st.max_action_probs_diff = max(st.max_action_probs_diff, md)
                    if md > DECISION_TOL:
                        failures.append(f"action_probs max={md}")
            cmap = d.get("candidate_pred", {})
            for c in cands:
                rec = cmap.get(c)
                if rec is not None:
                    pred = list(sel._learner.predict(c))
                    md = _max_abs(list(rec), pred)
                    st.max_pred_diff = max(st.max_pred_diff, md)
                    if md > DECISION_TOL:
                        failures.append(f"cand_pred {c} max={md}")
            if str(d.get("picked_seller")) != seller:
                failures.append(f"picked seller mismatch")
        elif kind == "belief":
            st.beliefs_compared += 1
            seller = str(d["seller"])
            oid = str(d["outcome_id"])
            sel.observe(seller, int(d["signal"]), oid)
            post = list(sel._learner.get_belief(seller))
            md = _max_abs(post, list(d["posterior"]))
            st.max_posterior_diff = max(st.max_posterior_diff, md)
            if md > DECISION_TOL:
                failures.append(f"posterior max={md}")
        elif kind == "flush":
            st.flushes_compared += 1
            learner = sel._learner
            if isinstance(learner, ESLLearner):
                md = _theta_max_abs(learner.get_theta(), d["theta_after"])
            else:
                md = 0.0
                for partner, logged_th in d["theta_after"].items():
                    got = learner.get_theta(partner)
                    md = max(md, _theta_max_abs(got, logged_th))
            st.max_theta_diff = max(st.max_theta_diff, md)
            if md > DECISION_TOL:
                failures.append(f"flush theta max={md}")

    if st.draws_compared != len(log_choices):
        failures.append(f"vacuity draws {st.draws_compared} != {len(log_choices)}")
    if st.beliefs_compared != len(log_beliefs):
        failures.append(f"vacuity beliefs {st.beliefs_compared} != {len(log_beliefs)}")
    if log_flushes and st.flushes_compared != len(log_flushes):
        failures.append(f"vacuity flushes {st.flushes_compared} != {len(log_flushes)}")
    if st.draws_compared <= 0:
        failures.append("vacuity zero choices")

    return len(failures) == 0, failures