# SPDX-License-Identifier: Apache-2.0
"""Euclidean projection onto the δ-floored simplex Δ_K^δ."""

from __future__ import annotations


def project_to_simplex_with_floor(x: list[float], delta: float) -> list[float]:
    """
    Euclidean projection onto Δ_K^δ = { b : sum_k b_k = 1, b_k ≥ δ }.
    Sort-based algorithm; when K*delta == 1 returns [δ, …, δ].
    """
    k = len(x)
    if k == 0:
        raise ValueError("empty belief vector")
    kd = float(k * delta)
    if kd > 1.0 + 1e-14:
        raise ValueError("infeasible: K * delta must be <= 1")
    tau = 1.0 - kd
    if tau == 0.0:
        return [float(delta)] * k

    z = [float(v) - delta for v in x]
    order = sorted(range(k), key=lambda i: z[i], reverse=True)
    u = [z[i] for i in order]
    cssv: list[float] = []
    s = 0.0
    for v in u:
        s += v
        cssv.append(s)

    rho = -1
    for j in range(1, k + 1):
        uj = u[j - 1]
        threshold = (cssv[j - 1] - tau) / float(j)
        if uj > threshold:
            rho = j - 1

    if rho < 0:
        y = [0.0] * k
    else:
        theta = (cssv[rho] - tau) / float(rho + 1)
        y = [max(zi - theta, 0.0) for zi in z]
    return [yi + delta for yi in y]