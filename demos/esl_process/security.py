# SPDX-License-Identifier: Apache-2.0
"""Participant environ and output-file checks (G1, G4). Never log secrets."""

from __future__ import annotations

from pathlib import Path

_ADMIN_ENV = b"TOWN_ADMIN_TOKEN"


def _read_environ(pid: int) -> bytes:
    return Path(f"/proc/{pid}/environ").read_bytes()


def participant_environ_has_admin_token(pid: int) -> bool:
    try:
        blob = _read_environ(pid)
    except OSError:
        return False
    prefix = _ADMIN_ENV + b"="
    return any(entry.startswith(prefix) for entry in blob.split(b"\0") if entry)


def assert_participants_no_admin_token(pids: list[int]) -> None:
    for pid in pids:
        if participant_environ_has_admin_token(pid):
            raise RuntimeError(f"TOWN_ADMIN_TOKEN present in /proc/{pid}/environ")


def admin_token_absent_from_files(paths: list[Path], token: str) -> bool:
    if not token:
        return True
    needle = token.encode("utf-8")
    for path in paths:
        try:
            if needle in path.read_bytes():
                return False
        except OSError:
            continue
    return True


def assert_admin_token_absent_from_files(paths: list[Path], token: str) -> str:
    if admin_token_absent_from_files(paths, token):
        return "absent"
    raise RuntimeError("admin token value present in a written output file")