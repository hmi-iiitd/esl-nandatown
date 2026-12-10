# SPDX-License-Identifier: Apache-2.0
"""Loopback-only listen check for this job's process tree (E4)."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Iterable

_LOOPBACK4 = {"0100007F"}  # 127.0.0.1 little-endian hex in /proc/net/tcp
_LOOPBACK6 = {"00000000000000000000000001000000"}  # ::1


def descendant_pids(root_pid: int) -> set[int]:
    found: set[int] = {root_pid}
    queue = [root_pid]
    while queue:
        pid = queue.pop()
        proc = Path(f"/proc/{pid}")
        if not proc.is_dir():
            continue
        for child in proc.glob("task/*/children"):
            try:
                for c in child.read_text().split():
                    cpid = int(c)
                    if cpid not in found:
                        found.add(cpid)
                        queue.append(cpid)
            except (OSError, ValueError):
                continue
    return found


def _inode_to_endpoints(proc_net_tcp: str) -> dict[str, tuple[str, str]]:
    """Map socket inode -> (local_addr_hex, state)."""
    mapping: dict[str, tuple[str, str]] = {}
    for line in proc_net_tcp.strip().splitlines()[1:]:
        parts = line.split()
        if len(parts) < 10:
            continue
        local = parts[1]
        state = parts[3]
        inode = parts[9]
        addr_hex = local.split(":")[0]
        mapping[inode] = (addr_hex, state)
    return mapping


def listen_sockets_for_pids(pids: Iterable[int]) -> list[tuple[int, str, str]]:
    """Return (pid, addr_hex, state) for LISTEN sockets owned by pids."""
    tcp4 = Path("/proc/net/tcp")
    tcp6 = Path("/proc/net/tcp6")
    tables: list[tuple[str, dict[str, tuple[str, str]]]] = []
    if tcp4.is_file():
        tables.append(("tcp4", _inode_to_endpoints(tcp4.read_text())))
    if tcp6.is_file():
        tables.append(("tcp6", _inode_to_endpoints(tcp6.read_text())))
    out: list[tuple[int, str, str]] = []
    for pid in pids:
        fd_dir = Path(f"/proc/{pid}/fd")
        if not fd_dir.is_dir():
            continue
        for link in fd_dir.iterdir():
            try:
                target = os.readlink(link)
            except OSError:
                continue
            if not target.startswith("socket:["):
                continue
            inode = target[8:-1]
            for _name, table in tables:
                if inode not in table:
                    continue
                addr_hex, state = table[inode]
                if state == "0A":  # LISTEN
                    out.append((pid, addr_hex, state))
    return out


def assert_loopback_listeners(root_pid: int) -> str:
    """Raise ValueError if any listener in the tree is not loopback. Return report text."""
    pids = descendant_pids(root_pid)
    listeners = listen_sockets_for_pids(pids)
    if not listeners:
        return f"pids={sorted(pids)} listeners=none"
    bad = []
    for pid, addr_hex, _state in listeners:
        ok = addr_hex in _LOOPBACK4 or addr_hex in _LOOPBACK6
        if not ok:
            bad.append((pid, addr_hex))
    if bad:
        raise ValueError(f"non-loopback LISTEN sockets in job tree: {bad}")
    lines = [f"pids={sorted(pids)}"]
    for pid, addr_hex, _ in listeners:
        lines.append(f"listen pid={pid} addr={addr_hex}")
    return "\n".join(lines)