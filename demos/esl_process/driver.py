# SPDX-License-Identifier: Apache-2.0
"""D3 driver: coordinator child, market-1 participant, round clock (E1)."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
import resource
import secrets
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import httpx

from demos.esl_native.types_table import ILLUSTRATIVE_TYPES
from demos.esl_process.loopback import assert_loopback_listeners
from demos.esl_process.persist import load_trace
from demos.esl_process.security import (
    assert_admin_token_absent_from_files,
    assert_participants_no_admin_token,
)
from demos.esl_process.profile import EVALUATOR_ID, build_profile
from demos.esl_process.protocol import (
    KIND_DELIVERY,
    KIND_SET_TYPE,
    KIND_SLATE,
    KIND_TYPED_SELLER_SWITCH,
)

_ROOT = Path(__file__).resolve().parents[2]

if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from nandatown.client import TownClient  # noqa: E402


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _wait_health(base_url: str, timeout: float = 15.0) -> None:
    deadline = time.time() + timeout
    client = httpx.Client(base_url=base_url, timeout=5.0)
    while time.time() < deadline:
        try:
            if client.get("/health").status_code == 200:
                return
        except httpx.TransportError:
            pass
        time.sleep(0.1)
    raise RuntimeError("coordinator health timeout")


def _spawn(
    cmd: list[str],
    *,
    env: dict[str, str],
) -> subprocess.Popen:
    return subprocess.Popen(
        cmd,
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=(os.name == "posix"),
    )


def _terminate_all(procs: list[subprocess.Popen]) -> None:
    for p in procs:
        if p.poll() is None:
            try:
                os.killpg(os.getpgid(p.pid), signal.SIGTERM)
            except ProcessLookupError:
                p.terminate()
    deadline = time.time() + 8.0
    while time.time() < deadline:
        if all(p.poll() is not None for p in procs):
            return
        time.sleep(0.1)
    for p in procs:
        if p.poll() is None:
            try:
                os.killpg(os.getpgid(p.pid), signal.SIGKILL)
            except ProcessLookupError:
                p.kill()
    for p in procs:
        try:
            p.wait(timeout=3)
        except subprocess.TimeoutExpired:
            p.kill()


def _wait_round_complete(
    admin: httpx.Client,
    run_id: str,
    round_idx: int,
    timeout: float,
    *,
    buyer_holder: list[subprocess.Popen] | None = None,
    lease_seconds: float = 5.0,
    crash_restart: bool = False,
    start_buyer: Any = None,
) -> bool:
    """E5: decline rounds end on processed SLATE ack; pick rounds on DELIVERY ack."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        if buyer_holder and buyer_holder[0].poll() is not None:
            if crash_restart and start_buyer is not None:
                time.sleep(lease_seconds * 2.5)
                buyer_holder[0] = start_buyer(after_crash=True)
                time.sleep(0.2)
            else:
                return False
        events = admin.get(f"/runs/{run_id}/events").json()["events"]
        for ev in reversed(events):
            if ev.get("observer") != "buyer-1" or ev.get("kind") != "ack_recorded":
                continue
            if (ev.get("detail") or {}).get("status") != "processed":
                continue
            note = (ev.get("detail") or {}).get("note") or {}
            if int(note.get("round", -1)) != round_idx:
                continue
            if note.get("kind") == KIND_SLATE and note.get("stage") == "cold":
                return True
            if note.get("kind") == KIND_DELIVERY:
                return True
        time.sleep(0.05)
    return False


def run_esl_process(
    *,
    out_dir: Path,
    sharing: str,
    j: int = 4,
    t_rounds: int = 120,
    switch_round: int = 60,
    market_seed: int = 0,
    lease_seconds: float = 5.0,
    cold_start_n: int = 5,
    kill_round: int | None = None,
    crash_after_persist_before_ack: int = 0,
    deadline_seconds: float = 180.0,
) -> dict[str, Any]:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    scratch = out_dir / f"scratch-{secrets.token_hex(3)}"
    scratch.mkdir(parents=True, exist_ok=True)
    db_path = scratch / "town.db"
    admin_token = secrets.token_hex(16)
    port = _free_port()
    url = f"http://127.0.0.1:{port}"

    sellers = [f"seller-{i}" for i in range(1, j + 1)]
    sellers_csv = ",".join(sellers)
    profile = build_profile(j=j, lease_seconds=lease_seconds)

    participant_os_env = dict(os.environ)
    coord_env = {**participant_os_env, "TOWN_ADMIN_TOKEN": admin_token}
    py = sys.executable

    coordinator_cmd = [py, "-m", "nandatown.coordinator", "--db", str(db_path), "--port", str(port)]
    procs: list[subprocess.Popen] = []
    seller_procs: list[subprocess.Popen] = []
    loopback_report = ""
    wall0 = time.time()
    peak_rss = 0

    def _rss_tree() -> int:
        total = 0
        try:
            from demos.esl_process.loopback import descendant_pids

            for pid in descendant_pids(os.getpid()):
                statm = Path(f"/proc/{pid}/statm")
                if statm.is_file():
                    pages = int(statm.read_text().split()[1])
                    total += pages * os.sysconf("SC_PAGE_SIZE")
        except (OSError, ValueError):
            total = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
        return total

    try:
        coord = _spawn(coordinator_cmd, env=coord_env)
        procs.append(coord)
        _wait_health(url)
        admin = httpx.Client(
            base_url=url,
            timeout=30.0,
            headers={"X-Town-Admin": admin_token},
        )
        created = admin.post("/runs", json={"profile": profile.model_dump()})
        created.raise_for_status()
        body = created.json()
        run_id = body["run_id"]
        tokens = body["join_tokens"]

        market = TownClient(url, run_id)
        market.join("market-1", tokens["market-1"])

        common_env = {
            "TOWN_URL": url,
            "RUN_ID": run_id,
            "ESL_MARKET_SEED": str(market_seed),
            "ESL_SHARING": sharing,
            "ESL_SELLERS": sellers_csv,
            "ESL_COLD_START_N": str(cold_start_n),
            "DEADLINE": str(deadline_seconds),
        }

        buyer_state = scratch / "buyer"
        buyer_state.mkdir(parents=True, exist_ok=True)
        buyer_env = {
            **participant_os_env,
            **common_env,
            "NAME": "buyer-1",
            "TOKEN": tokens["buyer-1"],
            "STATE_DIR": str(buyer_state),
            "ESL_CRASH_AFTER_PERSIST_BEFORE_ACK": str(crash_after_persist_before_ack),
        }

        def start_buyer(*, after_crash: bool = False) -> subprocess.Popen:
            env = dict(buyer_env)
            if after_crash:
                env["ESL_CRASH_AFTER_PERSIST_BEFORE_ACK"] = "0"
            cmd = [py, "-m", "demos.esl_process.buyer_process"]
            p = _spawn(cmd, env=env)
            procs.append(p)
            return p

        buyer_proc = start_buyer()
        buyer_holder = [buyer_proc]

        for i, sname in enumerate(sellers, start=1):
            sdir = scratch / sname
            sdir.mkdir(parents=True, exist_ok=True)
            senv = {
                **participant_os_env,
                **common_env,
                "NAME": sname,
                "TOKEN": tokens[sname],
                "STATE_DIR": str(sdir),
                "ESL_TYPE_IDX": str((i - 1) % len(ILLUSTRATIVE_TYPES)),
            }
            cmd = [py, "-m", "demos.esl_process.seller_process"]
            seller = _spawn(cmd, env=senv)
            procs.append(seller)
            seller_procs.append(seller)

        time.sleep(0.3)
        participant_pids = [buyer_holder[0].pid] + [p.pid for p in seller_procs]
        assert_participants_no_admin_token(participant_pids)
        loopback_report = assert_loopback_listeners(os.getpid())
        peak_rss = max(peak_rss, _rss_tree())

        per_round_timeout = max(15.0, lease_seconds * 4 + 10.0)
        if crash_after_persist_before_ack:
            per_round_timeout += lease_seconds * 4 + 20.0

        for round_idx in range(1, t_rounds + 1):
            if kill_round and round_idx == kill_round + 1 and buyer_holder[0].poll() is None:
                try:
                    os.killpg(os.getpgid(buyer_holder[0].pid), signal.SIGKILL)
                except ProcessLookupError:
                    buyer_holder[0].kill()
                buyer_holder[0].wait(timeout=5)
                time.sleep(lease_seconds + 0.5)
                buyer_holder[0] = start_buyer()
                time.sleep(0.2)

            if round_idx == switch_round:
                for si, sname in enumerate(sellers):
                    new_type = (si + 1) % len(ILLUSTRATIVE_TYPES)
                    market.send(
                        f"set-type-{sname}-{round_idx}",
                        sname,
                        KIND_SET_TYPE,
                        {"type_idx": new_type, "round": round_idx},
                    )
                    market.send(
                        f"switch-world-{sname}-{round_idx}",
                        "buyer-1",
                        KIND_TYPED_SELLER_SWITCH,
                        {"round": round_idx, "seller": sname, "new_type_idx": new_type},
                    )

            market.send(
                f"slate-{round_idx}",
                "buyer-1",
                KIND_SLATE,
                {
                    "round": round_idx,
                    "candidates": sellers,
                    "market_seed": market_seed,
                },
            )
            peak_rss = max(peak_rss, _rss_tree())

            ok = _wait_round_complete(
                admin,
                run_id,
                round_idx,
                per_round_timeout,
                buyer_holder=buyer_holder,
                lease_seconds=lease_seconds,
                crash_restart=bool(crash_after_persist_before_ack),
                start_buyer=start_buyer,
            )
            buyer_proc = buyer_holder[0]
            if not ok:
                raise RuntimeError(f"round {round_idx} did not complete")

        admin.post(f"/runs/{run_id}/finish")
        events = admin.get(f"/runs/{run_id}/events").json()["events"]
        trace = load_trace(str(buyer_state))

        events_path = out_dir / f"events_{sharing}.json.gz"
        raw = json.dumps(events, sort_keys=True).encode("utf-8")
        with gzip.GzipFile(events_path, "wb", mtime=0) as gz:
            gz.write(raw)
        digest = hashlib.sha256(raw).hexdigest()
        manifest_path = out_dir / f"manifest_{sharing}.sha256"
        manifest_path.write_text(f"{digest}  events_{sharing}.json.gz\n", encoding="utf-8")

        trace_path = out_dir / f"trace_{sharing}.jsonl"
        with trace_path.open("w", encoding="utf-8") as f:
            for row in trace:
                f.write(json.dumps(row, sort_keys=True) + "\n")

        written_files = [p for p in out_dir.rglob("*") if p.is_file()]
        token_in_files = assert_admin_token_absent_from_files(written_files, admin_token)

        wall = time.time() - wall0
        return {
            "sharing": sharing,
            "run_id": run_id,
            "evaluator": EVALUATOR_ID,
            "wall_seconds": wall,
            "peak_rss_bytes": peak_rss,
            "loopback_report": loopback_report,
            "events_path": str(events_path),
            "trace_path": str(trace_path),
            "manifest_path": str(manifest_path),
            "events": events,
            "trace": trace,
            "port": port,
            "participant_pids": participant_pids,
            "admin_token_in_participant_environ": "absent",
            "admin_token_in_written_files": token_in_files,
        }
    finally:
        _terminate_all(procs)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run esl_process D3 demo")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--sharing", choices=("off", "untested"), default="off")
    parser.add_argument("--j", type=int, default=4)
    parser.add_argument("--T", type=int, default=120)
    parser.add_argument("--switch-round", type=int, default=60)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--lease", type=float, default=5.0)
    parser.add_argument("--cold-start-n", type=int, default=5)
    args = parser.parse_args()
    for sharing in ("off", "untested"):
        run_esl_process(
            out_dir=args.out / sharing,
            sharing=sharing,
            j=args.j,
            t_rounds=args.T,
            switch_round=args.switch_round,
            market_seed=args.seed,
            lease_seconds=args.lease,
            cold_start_n=args.cold_start_n,
        )


if __name__ == "__main__":
    main()