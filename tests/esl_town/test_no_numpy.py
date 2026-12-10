# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import subprocess
import sys


def test_core_import_does_not_load_numpy():
    code = """
import sys
before = set(sys.modules)
import esl_town
after = set(sys.modules)
new = after - before
bad = [m for m in new if m == "numpy" or m.startswith("numpy.")]
if bad:
    raise SystemExit("numpy loaded: " + ",".join(bad))
"""
    proc = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        cwd=__import__("pathlib").Path(__file__).resolve().parents[2],
    )
    assert proc.returncode == 0, proc.stderr or proc.stdout