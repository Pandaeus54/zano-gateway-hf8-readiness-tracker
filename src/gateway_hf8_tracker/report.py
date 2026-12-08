"""Self-contained static HTML report generator (no server or external assets)."""

from __future__ import annotations

import html
import json
from pathlib import Path
from typing import Any

from gateway_hf8_tracker.status import SIDE_ORDER, build_honest_warnings, snapshot_wib_date

SIDE_LABELS = {
    "releases": "Releases & Code",
    "activation": "Height & Activation",
    "node_adoption": "Node Adoption",
    "audit": "Gateway Audit",
    "thorchain": "THORChain Gating",
}

STATUS_CLASSES = {
    "READY": "badge-ready",
    "WAITING": "badge-waiting",
    "BLOCKED": "badge-blocked",
    "UNKNOWN": "badge-unknown",
}


def _esc(value: Any) -> str:
    return html.escape(str(value), quote=True)


def _badge_html(status: str) -> str:
    normalized = status if status in STATUS_CLASSES else "UNKNOWN"
    cls = STATUS_CLASSES[normalized]
    return f'<span class="badge {cls}">{_esc(normalized)}</span>'


def _format_height(height: int | None) -> str:
    if height is None:
        return "TBD (not published)"
    return f"{height:,}"


def _render_side_card(side_key: str, side_data: dict[str, Any]) -> str:
    label = SIDE_LABELS.get(side_key, side_key)
    status = str(side_data.get("status") or "UNKNOWN")
    evidence = str(side_data.get("evidence") or "No evidence available")
    source = side_data.get("source")
    source_date = str(side_data.get("source_date") or "unknown")

    if source:
        source_html = f'<a href="{_esc(source)}" target="_blank" rel="noopener noreferrer">{_esc(source)}</a>'
    else:
        source_html = '<span class="muted">null (no public source)</span>'

    return (
        '<article class="card side-card">\n'
        '  <div class="side-head">\n'
        f'    <h3>{_esc(label)}</h3>\n'
        f'    {_badge_html(status)}\n'
        '  </div>\n'
        f'  <p class="evidence">{_esc(evidence)}</p>\n'
        '  <dl class="meta-list">\n'
        f'    <div><dt>Source</dt><dd>{source_html}</dd></div>\n'
        f'    <div><dt>Checked / Source Date</dt><dd>{_esc(source_date)}</dd></div>\n'
        '  </dl>\n'
        '</article>'
    )


def _render_timeline_rows(snapshots: list[dict[str, Any]]) -> str:
    if not snapshots:
        return '<tr><td colspan="8" class="muted">No historical snapshots recorded yet.</td></tr>'

    rows: list[str] = []
    for snap in reversed(snapshots):
        day = snapshot_wib_date(snap)
        height = _format_height(snap.get("height"))
        rel_tag = (snap.get("latest_release") or {}).get("tag") or "unknown"
        sides = snap.get("sides") or {}
        cells = "".join(f"<td>{_badge_html((sides.get(k) or {}).get('status', 'UNKNOWN'))}</td>" for k in SIDE_ORDER)
        rows.append(
            "<tr>"
            f"<td>{_esc(day)}</td>"
            f"<td class=\"mono\">{_esc(height)}</td>"
            f"<td class=\"mono\">{_esc(rel_tag)}</td>"
            f"{cells}"
            "</tr>"
        )
    return "\n".join(rows)


def render_report_html(snapshot: dict[str, Any], history: list[dict[str, Any]] | None = None) -> str:
    """Render a self-contained static HTML report from a readiness snapshot and history."""
    timeline = list(history) if history else [snapshot]
    sides = snapshot.get("sides") or {}
    counts = {s: 0 for s in ("READY", "WAITING", "BLOCKED", "UNKNOWN")}
    for key in SIDE_ORDER:
        st = str((sides.get(key) or {}).get("status") or "UNKNOWN")
        counts[st if st in counts else "UNKNOWN"] += 1

    latest_rel = snapshot.get("latest_release") or {}
    master_commit = snapshot.get("master_commit") or {}
    hf8_height = snapshot.get("hf8_activation_height")
    warnings = build_honest_warnings(snapshot)

    side_cards_html = "\n".join(_render_side_card(k, sides.get(k) or {}) for k in SIDE_ORDER)
    warnings_html = "".join(f"<li>{_esc(w)}</li>" for w in warnings) if warnings else "<li>No missing fields.</li>"
    timeline_rows_html = _render_timeline_rows(timeline)

    safe_json = json.dumps({"latest": snapshot, "history": timeline}, indent=2).replace("</", "<\\/")
    rel_commit = latest_rel.get("commit") or "n/a"

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Zano Gateway Address &amp; HF8 Readiness Tracker</title>
  <style>
    :root {{
      --bg: #0b101b;
      --panel: #131b2e;
      --panel-2: #19233b;
      --border: #263452;
      --text: #e6edf7;
      --muted: #98a6c3;
      --accent: #38bdf8;
      --ready-bg: #0f3d2e;
      --ready-fg: #5eead4;
      --waiting-bg: #3b2d12;
      --waiting-fg: #fcd34d;
      --blocked-bg: #451822;
      --blocked-fg: #fda4af;
      --unknown-bg: #242f45;
      --unknown-fg: #cbd5e1;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
      background: var(--bg);
      color: var(--text);
      line-height: 1.5;
      padding: 28px 18px 48px;
    }}
    .container {{ max-width: 1120px; margin: 0 auto; }}
    header {{
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      align-items: flex-start;
      gap: 16px;
      padding-bottom: 20px;
      border-bottom: 1px solid var(--border);
      margin-bottom: 24px;
    }}
    h1 {{ margin: 0 0 6px; font-size: 1.65rem; letter-spacing: -0.01em; }}
    .subtitle {{ margin: 0; color: var(--muted); font-size: 0.95rem; }}
    .pill {{
      display: inline-block;
      padding: 4px 10px;
      border-radius: 999px;
      background: var(--panel-2);
      border: 1px solid var(--border);
      color: var(--accent);
      font-size: 0.8rem;
      font-weight: 600;
    }}
    .kpis {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
      gap: 14px;
      margin-bottom: 20px;
    }}
    .card {{
      background: var(--panel);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 16px 18px;
    }}
    .kpi-label {{ color: var(--muted); font-size: 0.8rem; text-transform: uppercase; letter-spacing: 0.04em; }}
    .kpi-value {{ font-size: 1.35rem; font-weight: 700; margin: 6px 0 4px; }}
    .kpi-sub {{ color: var(--muted); font-size: 0.82rem; word-break: break-word; }}
    .mono {{ font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; }}
    .warnings {{
      background: var(--panel-2);
      border: 1px solid var(--border);
      border-left: 4px solid var(--waiting-fg);
      border-radius: 10px;
      padding: 14px 18px;
      margin-bottom: 24px;
    }}
    .warnings h2 {{ margin: 0 0 8px; font-size: 1rem; }}
    .warnings ul {{ margin: 0; padding-left: 20px; color: var(--muted); font-size: 0.9rem; }}
    .summary-strip {{
      display: flex;
      flex-wrap: wrap;
      gap: 10px;
      margin-bottom: 18px;
      align-items: center;
    }}
    .sides-grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(300px, 1fr));
      gap: 14px;
      margin-bottom: 28px;
    }}
    .side-head {{
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 10px;
      margin-bottom: 10px;
    }}
    .side-head h3 {{ margin: 0; font-size: 1.05rem; }}
    .evidence {{ margin: 0 0 12px; color: var(--text); font-size: 0.94rem; }}
    .meta-list {{ margin: 0; font-size: 0.83rem; }}
    .meta-list div {{ display: flex; gap: 8px; margin-top: 4px; }}
    .meta-list dt {{ color: var(--muted); min-width: 135px; }}
    .meta-list dd {{ margin: 0; word-break: break-all; }}
    a {{ color: var(--accent); text-decoration: none; }}
    a:hover {{ text-decoration: underline; }}
    .muted {{ color: var(--muted); }}
    .badge {{
      display: inline-block;
      padding: 3px 10px;
      border-radius: 999px;
      font-size: 0.75rem;
      font-weight: 700;
      letter-spacing: 0.04em;
    }}
    .badge-ready {{ background: var(--ready-bg); color: var(--ready-fg); }}
    .badge-waiting {{ background: var(--waiting-bg); color: var(--waiting-fg); }}
    .badge-blocked {{ background: var(--blocked-bg); color: var(--blocked-fg); }}
    .badge-unknown {{ background: var(--unknown-bg); color: var(--unknown-fg); }}
    table {{
      width: 100%;
      border-collapse: collapse;
      font-size: 0.86rem;
    }}
    th, td {{
      text-align: left;
      padding: 10px 10px;
      border-bottom: 1px solid var(--border);
    }}
    th {{ color: var(--muted); font-weight: 600; font-size: 0.78rem; text-transform: uppercase; }}
    .table-wrap {{ overflow-x: auto; }}
    footer {{ margin-top: 28px; color: var(--muted); font-size: 0.82rem; text-align: center; }}
  </style>
</head>
<body>
  <div class="container">
    <header>
      <div>
        <h1>Zano Gateway Address &amp; HF8 Readiness Tracker</h1>
        <p class="subtitle">Checked: <span class="mono">{_esc(snapshot.get("checked_at_wib", ""))}</span> (<span class="mono">{_esc(snapshot.get("checked_at_utc", ""))}</span>)</p>
      </div>
      <div class="pill">Read-Only | Public Data Only | No Wallet</div>
    </header>

    <section class="kpis">
      <div class="card">
        <div class="kpi-label">Chain Height</div>
        <div class="kpi-value mono">{_esc(_format_height(snapshot.get("height")))}</div>
        <div class="kpi-sub">Source: {_esc(snapshot.get("height_source") or "n/a")}</div>
      </div>
      <div class="card">
        <div class="kpi-label">Latest Core Release</div>
        <div class="kpi-value mono">{_esc(latest_rel.get("tag") or "unknown")}</div>
        <div class="kpi-sub">Date: {_esc(latest_rel.get("date") or "n/a")} | Build commit: <span class="mono">{_esc(rel_commit)}</span></div>
      </div>
      <div class="card">
        <div class="kpi-label">Master Commit</div>
        <div class="kpi-value mono">{_esc(master_commit.get("sha") or "unknown")}</div>
        <div class="kpi-sub">Date: {_esc(master_commit.get("date") or "n/a")}</div>
      </div>
      <div class="card">
        <div class="kpi-label">HF8 Activation Height</div>
        <div class="kpi-value mono">{_esc(_format_height(hf8_height))}</div>
        <div class="kpi-sub">Unpublished heights remain null / UNKNOWN</div>
      </div>
    </section>

    <section class="warnings">
      <h2>Honest Disclosure &amp; Gaps</h2>
      <ul>
        {warnings_html}
      </ul>
    </section>

    <section>
      <div class="summary-strip">
        <strong>Five Readiness Sides:</strong>
        <span>{_badge_html("READY")} {counts["READY"]}</span>
        <span>{_badge_html("WAITING")} {counts["WAITING"]}</span>
        <span>{_badge_html("BLOCKED")} {counts["BLOCKED"]}</span>
        <span>{_badge_html("UNKNOWN")} {counts["UNKNOWN"]}</span>
      </div>
      <div class="sides-grid">
        {side_cards_html}
      </div>
    </section>

    <section class="card">
      <h2 style="margin-top:0;font-size:1.1rem;">Daily Snapshot Timeline ({len(timeline)} entries)</h2>
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Date (WIB)</th>
              <th>Height</th>
              <th>Latest Release</th>
              <th>Releases</th>
              <th>Activation</th>
              <th>Node Adoption</th>
              <th>Audit</th>
              <th>THORChain</th>
            </tr>
          </thead>
          <tbody>
            {timeline_rows_html}
          </tbody>
        </table>
      </div>
    </section>

    <footer>
      Generated statically by zano-gateway-hf8-readiness-tracker (Python stdlib-only). Opens cleanly via file:// with zero network calls.
    </footer>
  </div>
  <script id="tracker-snapshot-data" type="application/json">{safe_json}</script>
</body>
</html>
"""


def write_report_html(
    snapshot: dict[str, Any],
    output_path: Path,
    history: list[dict[str, Any]] | None = None,
) -> Path:
    """Write static HTML report to `output_path` and return the path."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    html_doc = render_report_html(snapshot, history=history)
    output_path.write_text(html_doc, encoding="utf-8")
    return output_path
