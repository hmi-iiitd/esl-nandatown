# SPDX-License-Identifier: Apache-2.0

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

pytest.importorskip("nandatown")

from demos.esl_process.driver import run_esl_process
from demos.esl_process.security import participant_environ_has_admin_token


def test_participants_never_have_admin_token_in_environ():
    with tempfile.TemporaryDirectory() as td:
        res = run_esl_process(
            out_dir=Path(td),
            sharing="off",
            j=3,
            t_rounds=3,
            switch_round=9,
            market_seed=0,
            lease_seconds=3.0,
            cold_start_n=2,
            deadline_seconds=45.0,
        )
        assert res["admin_token_in_participant_environ"] == "absent"
        assert res["admin_token_in_written_files"] == "absent"
        for pid in res["participant_pids"]:
            assert not participant_environ_has_admin_token(pid)