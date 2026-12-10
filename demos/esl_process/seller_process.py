# SPDX-License-Identifier: Apache-2.0
"""Scripted typed seller for esl_process."""

from __future__ import annotations

import os
import sys
import time
from typing import Any

from nandatown.client import TownClient
from nandatown.participants.base import Journal, run_loop

from demos.esl_native.rng import delivery_rng
from demos.esl_native.types_table import ILLUSTRATIVE_TYPES, sample_label
from demos.esl_process.protocol import KIND_DELIVERY, KIND_ORDER, KIND_SET_TYPE


def run(client: TownClient, name: str, token: str, state_dir: str,
        deadline_seconds: float = 120.0) -> int:
    seed = int(os.environ["ESL_MARKET_SEED"])
    st = {"type_idx": int(os.environ.get("ESL_TYPE_IDX", "0"))}
    journal = Journal(os.path.join(state_dir, "journal.db"))

    client.join_auto(name, token, os.environ.get("TOWN_GRANT"))

    def handler(claim: dict[str, Any]):
        kind = claim["kind"]
        mid = claim["message_id"]
        if journal.seen(mid):
            return "processed", {"duplicate": True}, []
        if kind == KIND_SET_TYPE:
            st["type_idx"] = int(claim["body"]["type_idx"])
            journal.record(mid, {"set_type": st["type_idx"]})
            return "processed", {"type_idx": st["type_idx"]}, []
        if kind == KIND_ORDER:
            body = claim["body"]
            round_idx = int(body["round"])
            order_id = str(body["order_id"])
            idx = st["type_idx"]
            rng = delivery_rng(seed, name, round_idx)
            probs = ILLUSTRATIVE_TYPES[idx % len(ILLUSTRATIVE_TYPES)]
            label = sample_label(rng, probs)
            journal.record(mid, {"order_id": order_id, "label": label})
            reply = {
                "message_id": f"deliver-{order_id}",
                "to": body["buyer"],
                "kind": KIND_DELIVERY,
                "body": {
                    "round": round_idx,
                    "order_id": order_id,
                    "label": label,
                    "seller": name,
                    "buyer": body["buyer"],
                },
            }
            return "processed", {"order_id": order_id, "label": label}, [reply]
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