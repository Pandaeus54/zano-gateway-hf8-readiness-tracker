"""Command-line interface for Zano Gateway Address & HF8 Readiness Tracker."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from gateway_hf8_tracker import __version__
from gateway_hf8_tracker.fetch import DEFAULT_CACHE_TTL_SECONDS, FetchError, TransportFn, fetch_github_data
from gateway_hf8_tracker.report import write_report_html
from gateway_hf8_tracker.status import (
    SIDE_ORDER,
    DegradedRunError,
    build_honest_warnings,
    collect_live_snapshot,
    load_snapshots,
    save_snapshot,
    snapshot_wib_date,
)


def resolve_data_dir(explicit: str | None) -> Path:
    """Resolve the data directory from explicit flag, CWD, or repository root."""
    if explicit:
        return Path(explicit)
    cwd_data = Path.cwd() / "data"
    if (cwd_data / "curated-status.json").exists():
        return cwd_data
    repo_data = Path(__file__).resolve().parents[2] / "data"
    if (repo_data / "curated-status.json").exists():
        return repo_data
    return cwd_data


def _format_height_text(height: int | None) -> str:
    if height is None:
        return "TBD (not published)"
    return f"{height:,}"


def render_status_text(snapshot: dict[str, Any], saved_path: Path | None = None) -> str:
    """Format a readiness snapshot for human-readable terminal output."""
    latest_rel = snapshot.get("latest_release") or {}
    master = snapshot.get("master_commit") or {}
    lines = [
        "Zano Gateway Address & HF8 Readiness Tracker",
        f"Checked UTC : {snapshot.get('checked_at_utc', '')}",
        f"Checked WIB : {snapshot.get('checked_at_wib', '')}",
        f"Height      : {_format_height_text(snapshot.get('height'))} (source: {snapshot.get('height_source')})",
        f"Release     : {latest_rel.get('tag', 'unknown')} ({latest_rel.get('date', 'n/a')}, commit {latest_rel.get('commit') or 'n/a'})",
        f"Master      : {master.get('sha', 'unknown')} ({master.get('date', 'n/a')})",
        f"HF8 Height  : {_format_height_text(snapshot.get('hf8_activation_height'))}",
        "",
        "Readiness Sides:",
    ]

    sides = snapshot.get("sides") or {}
    for side_name in SIDE_ORDER:
        side = sides.get(side_name) or {}
        st = side.get("status", "UNKNOWN")
        ev = side.get("evidence", "")
        src = side.get("source") or "null"
        sdate = side.get("source_date") or "n/a"
        lines.append(f"  - {side_name:<13} [{st:<7}] {ev}")
        lines.append(f"    source: {src} | source_date: {sdate}")

    warnings = build_honest_warnings(snapshot)
    if warnings:
        lines.append("")
        lines.append("Warnings:")
        for w in warnings:
            lines.append(f"  ! {w}")

    if saved_path is not None:
        lines.append("")
        lines.append(f"Snapshot saved: {saved_path}")

    return "\n".join(lines)


def render_releases_text(
    releases: list[dict[str, Any]],
    commits: list[dict[str, Any]],
    *,
    limit: int,
    relevant_only: bool,
) -> str:
    """Format GitHub releases and commits for terminal output."""
    filtered_rels = [r for r in releases if not relevant_only or r["mentions_gateway"] or r["mentions_hf8"]]
    filtered_commits = [c for c in commits if not relevant_only or c["mentions_gateway"] or c["mentions_hf8"]]

    lines = ["Zano Core Releases (hyle-team/zano):"]
    if not filtered_rels:
        lines.append("  (none matching filter)")
    for rel in filtered_rels[:limit]:
        flags = []
        if rel["mentions_gateway"]:
            flags.append("gateway")
        if rel["mentions_hf8"]:
            flags.append("hf8")
        if rel["carries_hf7_rollback"]:
            flags.append("hf7-rollback")
        flag_str = f" [{', '.join(flags)}]" if flags else ""
        lines.append(f"  - {rel['tag']} | {rel['date']} | commit {rel.get('commit') or 'n/a'}{flag_str}")

    lines.append("")
    lines.append("Recent Master Commits:")
    if not filtered_commits:
        lines.append("  (none matching filter)")
    for com in filtered_commits[:limit]:
        flags = []
        if com["mentions_gateway"]:
            flags.append("gateway")
        if com["mentions_hf8"]:
            flags.append("hf8")
        flag_str = f" [{', '.join(flags)}]" if flags else ""
        lines.append(f"  - {com['sha']} | {com['date']} | {com['title']}{flag_str}")

    return "\n".join(lines)


def render_history_text(snapshots: list[dict[str, Any]], limit: int) -> str:
    """Format stored daily snapshots as a text timeline."""
    if not snapshots:
        return "No saved daily snapshots found."
    rows = snapshots[-limit:]
    lines = [f"Saved Daily Snapshots ({len(rows)} of {len(snapshots)}):"]
    for snap in rows:
        day = snapshot_wib_date(snap)
        height = _format_height_text(snap.get("height"))
        rel = (snap.get("latest_release") or {}).get("tag", "unknown")
        sides = snap.get("sides") or {}
        summary = " ".join(f"{k}={(sides.get(k) or {}).get('status', 'UNKNOWN')}" for k in SIDE_ORDER)
        lines.append(f"  {day} | height={height} | rel={rel} | {summary}")
    return "\n".join(lines)


def _handle_status(args: argparse.Namespace, data_dir: Path, transport: TransportFn | None) -> int:
    try:
        snapshot, _, _ = collect_live_snapshot(
            data_dir=data_dir,
            refresh=args.refresh,
            ttl_seconds=DEFAULT_CACHE_TTL_SECONDS,
            transport=transport,
        )
    except DegradedRunError as exc:
        if args.json:
            print(json.dumps({"status": "DEGRADED", "errors": exc.errors}, indent=2))
        else:
            print("STATUS: DEGRADED", file=sys.stderr)
            for err in exc.errors:
                print(f"  - {err}", file=sys.stderr)
        return 1

    saved_path: Path | None = None
    if not args.no_save:
        saved_path = save_snapshot(snapshot, data_dir / "snapshots")

    if args.json:
        print(json.dumps(snapshot, indent=2))
    else:
        print(render_status_text(snapshot, saved_path=saved_path))
    return 0


def _handle_releases(args: argparse.Namespace, data_dir: Path, transport: TransportFn | None) -> int:
    try:
        releases, commits, used_cache = fetch_github_data(
            cache_dir=data_dir / "cache",
            ttl_seconds=DEFAULT_CACHE_TTL_SECONDS,
            refresh=args.refresh,
            transport=transport,
        )
    except FetchError as exc:
        if args.json:
            print(json.dumps({"status": "DEGRADED", "errors": [str(exc)]}, indent=2))
        else:
            print(f"STATUS: DEGRADED - {exc}", file=sys.stderr)
        return 1

    if args.json:
        out_rels = [
            {
                "tag": r["tag"],
                "date": r["date"],
                "commit": r["commit"],
                "mentions_gateway": r["mentions_gateway"],
                "mentions_hf8": r["mentions_hf8"],
                "carries_hf7_rollback": r["carries_hf7_rollback"],
                "html_url": r["html_url"],
            }
            for r in releases
            if not args.relevant_only or r["mentions_gateway"] or r["mentions_hf8"]
        ][: args.limit]
        out_coms = [
            {
                "sha": c["sha"],
                "date": c["date"],
                "title": c["title"],
                "mentions_gateway": c["mentions_gateway"],
                "mentions_hf8": c["mentions_hf8"],
                "html_url": c["html_url"],
            }
            for c in commits
            if not args.relevant_only or c["mentions_gateway"] or c["mentions_hf8"]
        ][: args.limit]
        print(json.dumps({"used_cache": used_cache, "releases": out_rels, "commits": out_coms}, indent=2))
    else:
        print(render_releases_text(releases, commits, limit=args.limit, relevant_only=args.relevant_only))
    return 0


def _handle_history(args: argparse.Namespace, data_dir: Path) -> int:
    snapshots = load_snapshots(data_dir / "snapshots")
    if args.json:
        print(json.dumps(snapshots[-args.limit :], indent=2))
    else:
        print(render_history_text(snapshots, limit=args.limit))
    return 0


def _handle_report(args: argparse.Namespace, data_dir: Path, transport: TransportFn | None) -> int:
    snapshots_dir = data_dir / "snapshots"
    history = load_snapshots(snapshots_dir)

    if args.live or args.refresh or not history:
        try:
            snapshot, _, _ = collect_live_snapshot(
                data_dir=data_dir,
                refresh=args.refresh,
                ttl_seconds=DEFAULT_CACHE_TTL_SECONDS,
                transport=transport,
            )
        except DegradedRunError as exc:
            print(f"STATUS: DEGRADED - {'; '.join(exc.errors)}", file=sys.stderr)
            return 1
        save_snapshot(snapshot, snapshots_dir)
        history = load_snapshots(snapshots_dir)
    else:
        snapshot = history[-1]

    out_path = Path(args.output) if args.output else (data_dir / "report.html")
    written = write_report_html(snapshot, out_path, history=history)
    print(f"Report written: {written}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    """Create the CLI argument parser."""
    parser = argparse.ArgumentParser(
        prog="gateway-hf8",
        description="Read-only Zano Gateway Address & HF8 Readiness Tracker",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")

    subparsers = parser.add_subparsers(dest="command", required=True)

    p_status = subparsers.add_parser("status", help="Fetch live readiness snapshot across five sides")
    p_status.add_argument("--json", action="store_true", help="Print JSON snapshot to stdout")
    p_status.add_argument("--no-save", action="store_true", help="Do not save snapshot to data/snapshots/")
    p_status.add_argument("--refresh", action="store_true", help="Bypass local GitHub cache")
    p_status.add_argument("--data-dir", help="Override data directory path")

    p_rel = subparsers.add_parser("releases", help="List Zano core releases and relevant commits")
    p_rel.add_argument("--limit", type=int, default=5, help="Max items to show per section (default: 5)")
    p_rel.add_argument("--relevant-only", action="store_true", help="Only show items mentioning gateway or HF8")
    p_rel.add_argument("--json", action="store_true", help="Print JSON output")
    p_rel.add_argument("--refresh", action="store_true", help="Bypass local GitHub cache")
    p_rel.add_argument("--data-dir", help="Override data directory path")

    p_hist = subparsers.add_parser("history", help="Show saved daily snapshot timeline")
    p_hist.add_argument("--limit", type=int, default=30, help="Max recent snapshots to show (default: 30)")
    p_hist.add_argument("--json", action="store_true", help="Print JSON output")
    p_hist.add_argument("--data-dir", help="Override data directory path")

    p_rep = subparsers.add_parser("report", help="Generate self-contained static HTML report")
    p_rep.add_argument("--output", help="Output HTML path (default: <data-dir>/report.html)")
    p_rep.add_argument("--live", action="store_true", help="Fetch live snapshot before rendering HTML")
    p_rep.add_argument("--refresh", action="store_true", help="Bypass local GitHub cache when fetching live")
    p_rep.add_argument("--data-dir", help="Override data directory path")

    return parser


def main(argv: list[str] | None = None, *, transport: TransportFn | None = None) -> int:
    """CLI entry point returning POSIX exit code."""
    parser = build_parser()
    args = parser.parse_args(argv)
    data_dir = resolve_data_dir(getattr(args, "data_dir", None))

    if args.command == "status":
        return _handle_status(args, data_dir, transport)
    if args.command == "releases":
        return _handle_releases(args, data_dir, transport)
    if args.command == "history":
        return _handle_history(args, data_dir)
    if args.command == "report":
        return _handle_report(args, data_dir, transport)

    parser.print_help()
    return 2
