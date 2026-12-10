# SPDX-License-Identifier: Apache-2.0
"""Build self-contained HTML reports from manifest-verified traces (D4)."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import html
import json
import re
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from esl_deploy.config import SHARING_LABEL_OFF, SHARING_LABEL_UNTESTED

from demos.esl_native.types_table import ILLUSTRATIVE_TYPES
from demos.report.recovery_windows import (
    LAMBDA_DEFAULT,
    per_seller_series,
    window_table,
)

REPO = Path(__file__).resolve().parents[2]
CLAIMS_PATH = REPO / "reports" / "CLAIMS.md"
DISC_D2 = REPO / "demos" / "esl_native" / "disclosure.md"
DISC_D3 = REPO / "demos" / "esl_process" / "disclosure.md"
DEFAULT_OUT = REPO / "runs" / "report"

DEMO_SENTENCE = (
    "This is a small demonstration run. It is not the J=30 result, "
    "and it is not evidence about ESL's performance."
)

LABEL_OFF_TITLE = "Default: sharing off"
LABEL_UNTESTED_TITLE = "Labelled override"
ILLUSTRATIVE_HORIZON_LABEL = "illustrative, non-evaluated, not evidence"
RECOVERY_SELLERS = ("seller-1", "seller-2", "seller-3", "seller-4")


@dataclass
class PanelData:
    sharing: str
    sharing_label: str
    events: list[dict[str, Any]]
    tx_rows: list[dict[str, Any]] = field(default_factory=list)
    beliefs: dict[str, list[tuple[int, list[float]]]] = field(default_factory=dict)
    reputation: dict[str, list[tuple[int, int]]] = field(default_factory=dict)
    picks: list[dict[str, Any]] = field(default_factory=list)
    pick_before: dict[str, int] = field(default_factory=dict)
    pick_after: dict[str, int] = field(default_factory=dict)
    switch_round: int = 60


def _read_manifest(manifest_path: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    for line in manifest_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        digest, name = line.split(None, 1)
        out[name.strip()] = digest.strip()
    return out


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify_manifest_file(path: Path, manifest: dict[str, str], manifest_key: str | None = None) -> None:
    key = manifest_key or path.name
    if key not in manifest:
        raise ValueError(f"{key} not listed in manifest")
    got = _sha256_file(path)
    want = manifest[key]
    if got != want:
        raise ValueError(f"manifest mismatch for {key}: expected {want[:12]}… got {got[:12]}…")


def load_jsonl_gz(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    with gzip.open(path, "rt", encoding="utf-8") as f:
        for line in f:
            if line.strip():
                rows.append(json.loads(line))
    return rows


def _event_rows(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Normalize D2 sim events and D3 trace rows to {kind, observer, detail}."""
    out = []
    for ev in events:
        if "detail" in ev and "kind" in ev:
            out.append(ev)
        else:
            out.append({"kind": ev.get("kind"), "observer": ev.get("observer"), "detail": ev.get("detail", {})})
    return out


def extract_panel(
    events: list[dict[str, Any]],
    *,
    sharing: str,
    sharing_label: str,
    switch_round: int,
    include_reputation: bool,
) -> PanelData:
    evs = _event_rows(events)
    panel = PanelData(sharing=sharing, sharing_label=sharing_label, events=evs, switch_round=switch_round)

    ratings_by_round: dict[int, str] = {}
    ratings_by_order: dict[str, str] = {}
    for ev in evs:
        if ev.get("kind") == "esl_native_rating":
            d = ev["detail"]
            outcome = str(d.get("rate_outcome", ""))
            if "round" in d:
                ratings_by_round[int(d["round"])] = outcome
            oid = str(d.get("order_id", ""))
            if oid:
                ratings_by_order[oid] = outcome

    for ev in evs:
        if ev.get("kind") != "esl_native_partner_choice" or ev.get("observer") != "buyer-1":
            continue
        d = ev["detail"]
        r = int(d.get("round", 0))
        panel.picks.append(
            {
                "round": r,
                "picked_seller": d.get("picked_seller"),
                "marker": d.get("marker"),
                "candidates": d.get("candidates", []),
            }
        )
        marker = d.get("marker")
        seller = str(d.get("picked_seller", ""))
        if marker != "fallback: cold_start" and seller:
            if r < switch_round:
                panel.pick_before[seller] = panel.pick_before.get(seller, 0) + 1
            else:
                panel.pick_after[seller] = panel.pick_after.get(seller, 0) + 1

    belief_by_round: dict[int, dict[str, Any]] = {}
    for ev in evs:
        if ev.get("kind") != "esl_native_belief_update":
            continue
        d = ev["detail"]
        if str(d.get("buyer", "buyer-1")) != "buyer-1":
            continue
        r = int(d.get("round", 0))
        seller = str(d["seller"])
        post = list(d.get("posterior", []))
        panel.beliefs.setdefault(seller, []).append((r, post))
        belief_by_round[r] = d

    for ev in evs:
        if include_reputation and ev.get("kind") == "reputation_updated":
            d = ev["detail"]
            seller = str(ev.get("subject", ""))
            score = int(d.get("score", 0))
            rep_round = len(panel.reputation.get(seller, [])) + 1
            panel.reputation.setdefault(seller, []).append((rep_round, score))

    for pick in panel.picks:
        r = int(pick["round"])
        bel = belief_by_round.get(r, {})
        panel.tx_rows.append(
            {
                "round": r,
                "candidates": ", ".join(pick.get("candidates") or []),
                "pick": pick.get("picked_seller"),
                "marker": pick.get("marker") or "",
                "label": bel.get("label", ""),
                "signal": bel.get("signal", ""),
                "rating": (
                    ratings_by_round.get(r)
                    or ratings_by_order.get(str(bel.get("outcome_id", "")), "")
                    if include_reputation
                    else "n/a — no reputation in D3 (E6)"
                ),
            }
        )

    return panel


def _svg_beliefs(beliefs: dict[str, list[tuple[int, list[float]]]], switch_round: int) -> str:
    if not beliefs:
        return "<p>No belief updates in trace.</p>"
    parts = []
    w, h = 320, 100
    for seller, series in sorted(beliefs.items()):
        if not series:
            continue
        series = sorted(series, key=lambda x: x[0])
        rounds = [s[0] for s in series]
        max_r = max(rounds) if rounds else 1
        colors = ("#1f77b4", "#ff7f0e", "#2ca02c")
        lines = []
        for ki in range(3):
            pts = []
            for r, post in series:
                if len(post) > ki:
                    y = h - 10 - (post[ki] * (h - 20))
                    x = 10 + (r / max(max_r, 1)) * (w - 20)
                    pts.append(f"{x:.1f},{y:.1f}")
            if pts:
                lines.append(
                    f'<polyline fill="none" stroke="{colors[ki % 3]}" stroke-width="1.5" points="{" ".join(pts)}"/>'
                )
        sw = 10 + (switch_round / max(max_r, 1)) * (w - 20)
        parts.append(
            f'<div class="chart"><h4>{html.escape(seller)} ESL posterior (K=3)</h4>'
            f'<svg width="{w}" height="{h}" xmlns="http://www.w3.org/2000/svg">'
            f'<line x1="{sw:.1f}" y1="0" x2="{sw:.1f}" y2="{h}" stroke="#999" stroke-dasharray="4"/>'
            + "".join(lines)
            + "</svg></div>"
        )
    return "".join(parts)


def _svg_reputation(reputation: dict[str, list[tuple[int, int]]], switch_round: int) -> str:
    if not reputation:
        return ""
    parts = ['<h4>Town\'s public reputation score (reputation.v1); ESL does not read it</h4>']
    w, h = 320, 90
    max_idx = max((len(v) for v in reputation.values()), default=1)
    for seller, series in sorted(reputation.items()):
        pts = []
        for i, (_t, score) in enumerate(series, start=1):
            x = 10 + (i / max(max_idx, 1)) * (w - 20)
            y = h / 2 - score * 3
            pts.append(f"{x:.1f},{y:.1f}")
        parts.append(
            f'<div class="chart"><h5>{html.escape(seller)}</h5>'
            f'<svg width="{w}" height="{h}" xmlns="http://www.w3.org/2000/svg">'
            f'<polyline fill="none" stroke="#9467bd" stroke-width="1.5" points="{" ".join(pts)}"/>'
            "</svg></div>"
        )
    return "".join(parts)


def _recovery_html(
    events: list[dict[str, Any]],
    *,
    t_max: int,
    switch_round: int,
) -> str:
    ref_label = f"λ={LAMBDA_DEFAULT:g} choice rule with known types, for reference"
    parts = [
        "<h3>Accepted-learner view (per seller)</h3>",
        "<p class=\"note\">Per-round direct-trade EU and pick probability from the trace; "
        "20-round window means shown below. Switch round and cold-start rounds apply. "
        f"Dashed line: {html.escape(ref_label)} (not a target).</p>",
    ]
    for seller in RECOVERY_SELLERS:
        series = per_seller_series(events, seller)
        wins = window_table(events, seller=seller, t_max=t_max, switch_round=switch_round)
        rows = ""
        for w in wins:
            oracle = (
                f"{w['mean_oracle_pick_prob']:.3f}"
                if w["mean_oracle_pick_prob"] is not None
                else "—"
            )
            rows += (
                "<tr>"
                f"<td>{html.escape(w['rounds'])}</td>"
                f"<td>{w['mean_p_full']:.3f}</td>"
                f"<td>{w['mean_eu_direct']:.3f}</td>"
                f"<td>{w['mean_pick_prob']:.3f}</td>"
                f"<td>{oracle}</td>"
                f"<td>{html.escape(str(w['picks']))}</td>"
                "</tr>"
            )
        parts.append(f"<h4>{html.escape(seller)}</h4>")
        parts.append(
            "<table class=\"trace\"><thead><tr>"
            "<th>rounds</th><th>mean P(full)</th><th>mean EU(direct)</th>"
            "<th>mean pick prob</th><th>post-switch reference (mean oracle pick prob)</th><th>picks</th>"
            "</tr></thead><tbody>"
            f"{rows}</tbody></table>"
        )
        if not series:
            continue
        w, h = 360, 110
        max_r = max(r["round"] for r in series)
        pts_pick = []
        pts_eu = []
        oracle_y = None
        for r in series:
            x = 10 + (r["round"] / max(max_r, 1)) * (w - 20)
            pts_pick.append(f"{x:.1f},{h - 10 - r['pick_prob'] * (h - 20):.1f}")
            pts_eu.append(f"{x:.1f},{h - 10 - (r['eu_direct'] + 1) / 2 * (h - 20):.1f}")
            if r["round"] >= switch_round and oracle_y is None and r.get("pick_prob") is not None:
                post_oracle = [
                    ww["mean_oracle_pick_prob"]
                    for ww in wins
                    if ww["mean_oracle_pick_prob"] is not None
                ]
                if post_oracle:
                    oracle_y = h - 10 - float(post_oracle[0]) * (h - 20)
        sw = 10 + (switch_round / max(max_r, 1)) * (w - 20)
        ref_line = ""
        if oracle_y is not None:
            ref_line = (
                f'<line x1="10" y1="{oracle_y:.1f}" x2="{w - 10}" y2="{oracle_y:.1f}" '
                f'stroke="#2ca02c" stroke-dasharray="6" stroke-width="1"/>'
                f'<text x="12" y="{oracle_y - 4:.1f}" font-size="9" fill="#2ca02c">'
                f"{html.escape(ref_label)}</text>"
            )
        parts.append(
            f'<svg width="{w}" height="{h}" xmlns="http://www.w3.org/2000/svg">'
            f'<line x1="{sw:.1f}" y1="0" x2="{sw:.1f}" y2="{h}" stroke="#c00" stroke-dasharray="4"/>'
            f"{ref_line}"
            f'<polyline fill="none" stroke="#1f77b4" stroke-width="1.5" points="{" ".join(pts_pick)}"/>'
            f'<polyline fill="none" stroke="#ff7f0e" stroke-width="1.2" points="{" ".join(pts_eu)}"/>'
            "</svg>"
            "<p class=\"note\">Blue: pick probability; orange: direct EU (rescaled).</p>"
        )
    return "\n".join(parts)


def _svg_picks(picks: list[dict[str, Any]], sellers: list[str], switch_round: int) -> str:
    if not picks:
        return ""
    sellers = sorted(set(sellers) | {str(p.get("picked_seller")) for p in picks})
    idx = {s: i for i, s in enumerate(sellers)}
    w, h = 360, 120
    max_r = max(int(p["round"]) for p in picks)
    dots = []
    for p in picks:
        r = int(p["round"])
        s = str(p.get("picked_seller", ""))
        if s not in idx:
            continue
        x = 10 + (r / max(max_r, 1)) * (w - 20)
        y = 15 + idx[s] * ((h - 30) / max(len(sellers), 1))
        fill = "#aaa" if p.get("marker") == "fallback: cold_start" else "#333"
        dots.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3" fill="{fill}"/>')
    sw = 10 + (switch_round / max(max_r, 1)) * (w - 20)
    return (
        f'<svg width="{w}" height="{h}" xmlns="http://www.w3.org/2000/svg">'
        f'<line x1="{sw:.1f}" y1="0" x2="{sw:.1f}" y2="{h}" stroke="#c00" stroke-dasharray="4"/>'
        + "".join(dots)
        + '</svg><p class="note">Grey dots: cold-start fallback rounds.</p>'
    )


def _panel_html(
    panel: PanelData,
    title: str,
    *,
    show_reputation: bool,
    raw_events: list[dict[str, Any]] | None = None,
    t_max: int = 120,
    horizon_banner: str | None = None,
) -> str:
    sellers = sorted(panel.beliefs.keys())
    type_table = "<table><tr><th>type_idx</th><th>full</th><th>partial</th><th>failed</th></tr>"
    for i, probs in enumerate(ILLUSTRATIVE_TYPES):
        type_table += f"<tr><td>{i}</td><td>{probs[0]}</td><td>{probs[1]}</td><td>{probs[2]}</td></tr>"
    type_table += "</table>"

    rows = ""
    for row in panel.tx_rows[:200]:
        rows += (
            "<tr>"
            f"<td>{row['round']}</td>"
            f"<td>{html.escape(str(row['candidates']))}</td>"
            f"<td>{html.escape(str(row['pick']))}</td>"
            f"<td>{html.escape(str(row['marker']))}</td>"
            f"<td>{html.escape(str(row['label']))}</td>"
            f"<td>{html.escape(str(row['signal']))}</td>"
            f"<td>{html.escape(str(row['rating']))}</td>"
            "</tr>"
        )
    if len(panel.tx_rows) > 200:
        rows += f"<tr><td colspan='7'>… {len(panel.tx_rows) - 200} more rows</td></tr>"

    rep_block = _svg_reputation(panel.reputation, panel.switch_round) if show_reputation else ""

    after_counts = dict(Counter(panel.pick_after))
    before_counts = dict(Counter(panel.pick_before))
    pick_stmt = (
        f"<p><strong>Post-switch logit pick counts</strong> (rounds ≥ {panel.switch_round}): "
        f"{html.escape(str(after_counts))}. "
        f"Pre-switch (logit picks, rounds &lt; {panel.switch_round}): "
        f"{html.escape(str(before_counts))}.</p>"
    )

    recovery = ""
    if raw_events is not None:
        recovery = _recovery_html(
            raw_events, t_max=t_max, switch_round=panel.switch_round
        )
    banner = ""
    if horizon_banner:
        banner = f'<p class="warn"><strong>{html.escape(horizon_banner)}</strong></p>'

    return f"""
<section class="panel">
  <h2>{html.escape(title)}</h2>
  <p class="sharing-label">{html.escape(panel.sharing_label)}</p>
  {banner}
  <h3>Transaction trace (sample of {min(200, len(panel.tx_rows))} of {len(panel.tx_rows)} rows)</h3>
  <table class="trace"><thead><tr>
    <th>round</th><th>candidates</th><th>pick</th><th>marker</th><th>label</th><th>signal</th><th>rating</th>
  </tr></thead><tbody>{rows}</tbody></table>
  <h3>Belief evolution</h3>
  {_svg_beliefs(panel.beliefs, panel.switch_round)}
  {rep_block}
  <h3>Partner choice over time</h3>
  {_svg_picks(panel.picks, sellers, panel.switch_round)}
  <h3>Switch round {panel.switch_round}</h3>
  <p>Disclosed illustrative type emission table (not M4 catalogue):</p>
  {type_table}
  <h3>Post-switch picks</h3>
  {pick_stmt}
  {recovery}
</section>
"""


def build_html_page(
    *,
    demo_title: str,
    claims_text: str,
    config_block: str,
    disclosures: str,
    panel_off: PanelData,
    panel_un: PanelData,
    show_reputation: bool,
    raw_off: list[dict[str, Any]] | None = None,
    raw_un: list[dict[str, Any]] | None = None,
    t_max: int = 120,
    illustrative_panels: tuple[PanelData, PanelData, list[dict], list[dict], int] | None = None,
) -> str:
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8"/>
<title>{html.escape(demo_title)}</title>
<style>
body {{ font-family: system-ui, sans-serif; max-width: 1100px; margin: 1rem auto; padding: 0 1rem; }}
pre.claims {{ white-space: pre-wrap; background: #f6f6f6; border: 1px solid #ccc; padding: 1rem; }}
.panel {{ border: 1px solid #ddd; margin: 1.5rem 0; padding: 1rem; }}
.sharing-label {{ font-weight: 600; }}
table.trace {{ border-collapse: collapse; font-size: 0.85rem; width: 100%; }}
table.trace th, table.trace td {{ border: 1px solid #ddd; padding: 0.25rem 0.4rem; }}
.chart {{ display: inline-block; margin: 0.5rem; vertical-align: top; }}
.note {{ font-size: 0.85rem; color: #555; }}
.config {{ background: #fafafa; padding: 0.75rem; }}
.warn {{ border-left: 4px solid #c90; padding-left: 0.75rem; margin: 1rem 0; }}
</style>
</head>
<body>
<h1>{html.escape(demo_title)}</h1>
<div class="warn"><p>{html.escape(DEMO_SENTENCE)}</p></div>
<h2>Claims (verbatim from reports/CLAIMS.md)</h2>
<pre class="claims">{html.escape(claims_text)}</pre>
<h2>Run configuration</h2>
<pre class="config">{html.escape(config_block)}</pre>
<h2>Demonstration panels (not ranked against each other)</h2>
{_panel_html(panel_off, LABEL_OFF_TITLE, show_reputation=show_reputation, raw_events=raw_off, t_max=t_max)}
{_panel_html(panel_un, LABEL_UNTESTED_TITLE, show_reputation=show_reputation, raw_events=raw_un, t_max=t_max)}
{"" if illustrative_panels is None else f'<h2>T=300 illustrative horizon (not ranked against T=120 or each other)</h2><p class="warn"><strong>{html.escape(ILLUSTRATIVE_HORIZON_LABEL)}</strong></p>{_panel_html(illustrative_panels[0], LABEL_OFF_TITLE + " (T=300)", show_reputation=show_reputation, raw_events=illustrative_panels[2], t_max=illustrative_panels[4], horizon_banner=ILLUSTRATIVE_HORIZON_LABEL)}{_panel_html(illustrative_panels[1], LABEL_UNTESTED_TITLE + " (T=300)", show_reputation=show_reputation, raw_events=illustrative_panels[3], t_max=illustrative_panels[4], horizon_banner=ILLUSTRATIVE_HORIZON_LABEL)}'}
<h2>Disclosures</h2>
<pre>{html.escape(disclosures)}</pre>
</body>
</html>
"""


def _selector_config_from_events(events: list[dict[str, Any]]) -> dict[str, Any] | None:
    for ev in _event_rows(events):
        if ev.get("kind") == "esl_native_selector_config" and ev.get("observer") == "buyer-1":
            return dict(ev.get("detail") or {})
    return None


def _format_delta(delta: float) -> str:
    if abs(float(delta) - 1e-4) < 1e-12:
        return "1e-4"
    return str(delta)


def _config_text(
    *,
    seed: int,
    j: int,
    t: int,
    switch_round: int,
    cold_start_n: int,
    selector_cfg: dict[str, Any] | None,
) -> str:
    if selector_cfg:
        sc = selector_cfg
        param_line = (
            f"mode={sc.get('mode', 'C')}, "
            f"K={sc['K']} (latent types), A={sc['A']} (signals), M={sc['M']}, "
            f"γ={sc['gamma']}, η={sc['eta']}, δ={_format_delta(sc['delta'])}, λ={sc['lambda']}"
        )
    else:
        raise ValueError("missing esl_native_selector_config in trace; cannot render run configuration")
    return (
        f"seed={seed}, J={j}, T={t}, switch_round={switch_round}, cold_start_n={cold_start_n}\n"
        f"{param_line}\n"
        f"fallback: cold-start decline; stock fallback name tie-break (min seller name)\n"
        f"sharing off label: {SHARING_LABEL_OFF}\n"
        f"sharing untested label: {SHARING_LABEL_UNTESTED}\n"
    )


def _t_max_from_events(events: list[dict[str, Any]]) -> int:
    rounds = [
        int((ev.get("detail") or {}).get("round", 0))
        for ev in events
        if ev.get("kind") == "esl_native_partner_choice"
    ]
    return max(rounds) if rounds else 120


def _load_native_t300_panels(
    d2_dir: Path, *, seed: int, switch_round: int
) -> tuple[PanelData, PanelData, list[dict[str, Any]], list[dict[str, Any]], int] | None:
    off_name = f"seed{seed}_T300_off.jsonl.gz"
    un_name = f"seed{seed}_T300_untested.jsonl.gz"
    off_path = d2_dir / off_name
    un_path = d2_dir / un_name
    if not off_path.is_file() or not un_path.is_file():
        return None
    off_ev = load_jsonl_gz(off_path)
    un_ev = load_jsonl_gz(un_path)
    t_max = _t_max_from_events(off_ev)
    return (
        extract_panel(
            off_ev,
            sharing="off",
            sharing_label=SHARING_LABEL_OFF,
            switch_round=switch_round,
            include_reputation=True,
        ),
        extract_panel(
            un_ev,
            sharing="untested",
            sharing_label=SHARING_LABEL_UNTESTED,
            switch_round=switch_round,
            include_reputation=True,
        ),
        off_ev,
        un_ev,
        t_max,
    )


def build_esl_native_report(
    *,
    d2_dir: Path,
    manifest_path: Path,
    out_path: Path,
    seed: int = 0,
    switch_round: int = 60,
) -> Path:
    manifest = _read_manifest(manifest_path)
    off_name = f"seed{seed}_off.jsonl.gz"
    un_name = f"seed{seed}_untested.jsonl.gz"
    off_path = d2_dir / off_name
    un_path = d2_dir / un_name
    verify_manifest_file(off_path, manifest, off_name)
    verify_manifest_file(un_path, manifest, un_name)
    off_ev = load_jsonl_gz(off_path)
    un_ev = load_jsonl_gz(un_path)
    selector_cfg = _selector_config_from_events(off_ev) or _selector_config_from_events(un_ev)
    panel_off = extract_panel(
        off_ev, sharing="off", sharing_label=SHARING_LABEL_OFF,
        switch_round=switch_round, include_reputation=True,
    )
    panel_un = extract_panel(
        un_ev, sharing="untested", sharing_label=SHARING_LABEL_UNTESTED,
        switch_round=switch_round, include_reputation=True,
    )
    claims = CLAIMS_PATH.read_text(encoding="utf-8")
    disc = DISC_D2.read_text(encoding="utf-8")
    illustrative = _load_native_t300_panels(d2_dir, seed=seed, switch_round=switch_round)
    html_doc = build_html_page(
        demo_title="ESL native Lab demonstration (D2)",
        claims_text=claims,
        config_block=_config_text(
            seed=seed,
            j=4,
            t=120,
            switch_round=switch_round,
            cold_start_n=5,
            selector_cfg=selector_cfg,
        ),
        disclosures=disc,
        panel_off=panel_off,
        panel_un=panel_un,
        show_reputation=True,
        raw_off=off_ev,
        raw_un=un_ev,
        t_max=_t_max_from_events(off_ev),
        illustrative_panels=illustrative,
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(html_doc, encoding="utf-8")
    return out_path


def _load_process_t300_panels(
    d3_dir: Path, *, seed: int, switch_round: int
) -> tuple[PanelData, PanelData, list[dict[str, Any]], list[dict[str, Any]], int] | None:
    off_name = f"trace_seed{seed}_T300_off.jsonl.gz"
    un_name = f"trace_seed{seed}_T300_untested.jsonl.gz"
    off_path = d3_dir / off_name
    un_path = d3_dir / un_name
    if not off_path.is_file() or not un_path.is_file():
        return None
    off_ev = load_jsonl_gz(off_path)
    un_ev = load_jsonl_gz(un_path)
    t_max = _t_max_from_events(off_ev)
    return (
        extract_panel(
            off_ev,
            sharing="off",
            sharing_label=SHARING_LABEL_OFF,
            switch_round=switch_round,
            include_reputation=False,
        ),
        extract_panel(
            un_ev,
            sharing="untested",
            sharing_label=SHARING_LABEL_UNTESTED,
            switch_round=switch_round,
            include_reputation=False,
        ),
        off_ev,
        un_ev,
        t_max,
    )


def build_esl_process_report(
    *,
    d3_trace_dir: Path,
    manifest_path: Path,
    out_path: Path,
    seed: int = 0,
    switch_round: int = 60,
    d3_events_dir: Path | None = None,
    verify_events_manifest: bool = True,
    d3_events_manifest_path: Path | None = None,
) -> Path:
    """Re-verify D3 manifest entries before building HTML."""
    manifest = _read_manifest(manifest_path)
    off_name = f"trace_seed{seed}_off.jsonl.gz"
    un_name = f"trace_seed{seed}_untested.jsonl.gz"
    off_path = d3_trace_dir / off_name
    un_path = d3_trace_dir / un_name
    verify_manifest_file(off_path, manifest, off_name)
    verify_manifest_file(un_path, manifest, un_name)
    if verify_events_manifest:
        events_dir = d3_events_dir or (REPO / "demos" / "esl_process" / "results")
        events_manifest = _read_manifest(
            d3_events_manifest_path
            or (REPO / "demos" / "esl_process" / "results" / f"seed{seed}_manifest.sha256")
        )
        verify_manifest_file(
            events_dir / f"events_seed{seed}_off.json.gz",
            events_manifest,
            f"events_seed{seed}_off.json.gz",
        )
        verify_manifest_file(
            events_dir / f"events_seed{seed}_untested.json.gz",
            events_manifest,
            f"events_seed{seed}_untested.json.gz",
        )
    off_ev = load_jsonl_gz(off_path)
    un_ev = load_jsonl_gz(un_path)
    selector_cfg = _selector_config_from_events(off_ev) or _selector_config_from_events(un_ev)
    panel_off = extract_panel(
        off_ev, sharing="off", sharing_label=SHARING_LABEL_OFF,
        switch_round=switch_round, include_reputation=False,
    )
    panel_un = extract_panel(
        un_ev, sharing="untested", sharing_label=SHARING_LABEL_UNTESTED,
        switch_round=switch_round, include_reputation=False,
    )
    claims = CLAIMS_PATH.read_text(encoding="utf-8")
    disc = DISC_D3.read_text(encoding="utf-8")
    illustrative = _load_process_t300_panels(d3_trace_dir, seed=seed, switch_round=switch_round)
    html_doc = build_html_page(
        demo_title="ESL process Track demonstration (D3)",
        claims_text=claims,
        config_block=_config_text(
            seed=seed,
            j=4,
            t=120,
            switch_round=switch_round,
            cold_start_n=5,
            selector_cfg=selector_cfg,
        ),
        disclosures=disc,
        panel_off=panel_off,
        panel_un=panel_un,
        show_reputation=False,
        raw_off=off_ev,
        raw_un=un_ev,
        t_max=_t_max_from_events(off_ev),
        illustrative_panels=illustrative,
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(html_doc, encoding="utf-8")
    return out_path


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument(
        "--d2-dir",
        type=Path,
        default=None,
        help="Trace directory for repro (default: committed demos/esl_native/results)",
    )
    p.add_argument("--d2-fallback", type=Path, default=REPO / "demos" / "esl_native" / "results")
    p.add_argument(
        "--d3-trace-dir",
        type=Path,
        default=None,
        help="D3 trace directory for repro (default: committed demos/esl_process/results)",
    )
    p.add_argument("--d3-fallback", type=Path, default=REPO / "demos" / "esl_process" / "results")
    p.add_argument("--out-dir", type=Path, default=DEFAULT_OUT)
    p.add_argument("--d3-events-dir", type=Path, default=None)
    p.add_argument(
        "--d3-traces-only",
        action="store_true",
        help="Verify D3 buyer traces only (repro from scratch; skip events manifest)",
    )
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--only", choices=("all", "esl_native", "esl_process"), default="all")
    args = p.parse_args()

    d2_dir = args.d2_dir or args.d2_fallback
    d3_dir = args.d3_trace_dir or args.d3_fallback

    if args.only in ("all", "esl_native"):
        build_esl_native_report(
            d2_dir=d2_dir,
            manifest_path=REPO
            / "demos"
            / "esl_native"
            / "results"
            / f"seed{args.seed}_manifest_D4r1.sha256",
            out_path=args.out_dir / f"esl_native_seed{args.seed}.html",
            seed=args.seed,
        )
    if args.only in ("all", "esl_process"):
        build_esl_process_report(
            d3_trace_dir=d3_dir,
            manifest_path=REPO
            / "demos"
            / "esl_process"
            / "results"
            / f"seed{args.seed}_manifest_D4r2.sha256",
            out_path=args.out_dir / f"esl_process_seed{args.seed}.html",
            seed=args.seed,
            d3_events_dir=args.d3_events_dir,
            verify_events_manifest=not args.d3_traces_only,
        )


if __name__ == "__main__":
    main()