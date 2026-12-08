"""Status evaluation, curated data loading, and daily snapshot storage."""

from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from gateway_hf8_tracker.fetch import (
    DEFAULT_CACHE_TTL_SECONDS,
    FetchError,
    HeightObservation,
    TransportFn,
    fetch_github_data,
    fetch_live_height,
)

WIB_TZ = timezone(timedelta(hours=7))

BASELINE_RELEASE_PUBLISHED_AT = "2026-11-16T15:27:14Z"
BASELINE_MASTER_COMMIT_AT = "2026-11-16T15:28:13Z"

GITHUB_RELEASES_PAGE = "https://github.com/hyle-team/zano/releases"
GITHUB_COMMITS_PAGE = "https://github.com/hyle-team/zano/commits/master"
DOCS_URL = "https://docs.zano.org"
BLOG_URL = "https://blog.zano.org"

SIDE_ORDER = ("releases", "activation", "node_adoption", "audit", "thorchain")
VALID_STATUSES = {"READY", "WAITING", "BLOCKED", "UNKNOWN"}
SNAPSHOT_FILENAME_RE = re.compile(r"^\d{4}-\d{2}-\d{2}\.json$")


class DegradedRunError(RuntimeError):
    """Raised when one or more required live sources fail (exit code 1)."""

    def __init__(self, errors: list[str]) -> None:
        self.errors = errors
        super().__init__("DEGRADED: " + "; ".join(errors))


def format_timestamps(now_utc: datetime | None = None) -> tuple[str, str, str]:
    """Return (checked_at_utc, checked_at_wib, wib_date_str)."""
    current = datetime.now(timezone.utc) if now_utc is None else now_utc.astimezone(timezone.utc)
    wib = current.astimezone(WIB_TZ)
    return (
        current.strftime("%Y-%m-%dT%H:%M:%SZ"),
        wib.strftime("%Y-%m-%d %H:%M WIB"),
        wib.strftime("%Y-%m-%d"),
    )


def default_curated_status() -> dict[str, Any]:
    """Return safe fallback curated defaults when no curated file is supplied."""
    return {
        "hf8_activation_height": None,
        "hf8_activation_source": DOCS_URL,
        "releases_override": None,
        "activation_override": None,
        "node_adoption": {
            "status": "UNKNOWN",
            "percentage": None,
            "threshold": None,
            "evidence": "No public node-version source found",
            "source": None,
            "source_date": None,
        },
        "sides": {
            "audit": {
                "status": "WAITING",
                "evidence": "No published Gateway audit report yet",
                "source": BLOG_URL,
                "source_date": "2026-12-08",
            },
            "thorchain": {
                "status": "WAITING",
                "evidence": "THORChain integration gated on Gateway return",
                "source": BLOG_URL,
                "source_date": "2026-12-08",
            },
        },
    }


def load_curated_status(curated_path: Path) -> dict[str, Any]:
    """Load curated status JSON file, validating required structure."""
    if not curated_path.exists():
        return default_curated_status()
    data = json.loads(curated_path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"Curated status must be a JSON object: {curated_path}")
    return data


def _make_side(status: str, evidence: str, source: str | None, source_date: str) -> dict[str, Any]:
    if status not in VALID_STATUSES:
        raise ValueError(f"Invalid side status: {status!r}")
    return {
        "status": status,
        "evidence": evidence,
        "source": source,
        "source_date": source_date,
    }


def evaluate_releases(
    releases: list[dict[str, Any]],
    commits: list[dict[str, Any]],
    curated: dict[str, Any],
    check_date: str,
) -> dict[str, Any]:
    """Evaluate release/code readiness while avoiding false positives on HF7 baseline."""
    override = curated.get("releases_override")
    if isinstance(override, dict) and override.get("status") == "BLOCKED":
        return _make_side(
            "BLOCKED",
            str(override.get("evidence") or "Public source announced delay or cancellation"),
            override.get("source") or GITHUB_RELEASES_PAGE,
            str(override.get("source_date") or check_date),
        )

    for rel in releases:
        published_at = rel.get("published_at", "")
        is_post_baseline = published_at > BASELINE_RELEASE_PUBLISHED_AT
        has_signal = rel.get("mentions_gateway") or rel.get("mentions_hf8")
        if is_post_baseline and has_signal and not rel.get("carries_hf7_rollback"):
            return _make_side(
                "READY",
                f"Release {rel['tag']} ({rel['date']}) references Gateway or HF8 activation",
                rel.get("html_url") or GITHUB_RELEASES_PAGE,
                rel.get("date") or check_date,
            )

    for commit in commits:
        committed_at = commit.get("committed_at", "")
        is_post_baseline = committed_at > BASELINE_MASTER_COMMIT_AT
        has_signal = commit.get("mentions_gateway") or commit.get("mentions_hf8")
        if is_post_baseline and has_signal:
            return _make_side(
                "READY",
                f"Master commit {commit['sha']} ({commit['date']}) references Gateway or HF8: {commit.get('title', '')}",
                commit.get("html_url") or GITHUB_COMMITS_PAGE,
                commit.get("date") or check_date,
            )

    if releases:
        latest = releases[0]
        date_str = latest.get("date") or "unknown date"
        tag_str = latest.get("tag") or "unknown"
        if latest.get("carries_hf7_rollback"):
            evidence = f"No release after {tag_str} ({date_str}); HF7 rollback remains active with HF8 marked upcoming"
        else:
            evidence = f"No Gateway or HF8 release after {tag_str} ({date_str})"
    else:
        evidence = "No releases returned from repository"

    return _make_side("WAITING", evidence, GITHUB_RELEASES_PAGE, check_date)


def evaluate_activation(
    height: int,
    hf_flags: list[bool],
    curated: dict[str, Any],
    check_date: str,
) -> dict[str, Any]:
    """Evaluate HF8 activation height readiness."""
    override = curated.get("activation_override")
    if isinstance(override, dict) and override.get("status") == "BLOCKED":
        return _make_side(
            "BLOCKED",
            str(override.get("evidence") or "HF8 activation cancelled by public announcement"),
            override.get("source") or DOCS_URL,
            str(override.get("source_date") or check_date),
        )

    if len(hf_flags) >= 9 and hf_flags[8] is True:
        return _make_side(
            "READY",
            f"HF8 is active on-chain at height {height:,} (is_hardfok_active[8] = true)",
            DOCS_URL,
            check_date,
        )

    hf8_height = curated.get("hf8_activation_height")
    source = curated.get("hf8_activation_source") or DOCS_URL
    if isinstance(hf8_height, int) and hf8_height > 0:
        if height >= hf8_height:
            return _make_side(
                "READY",
                f"HF8 activation height {hf8_height:,} reached (current height {height:,})",
                source,
                check_date,
            )
        remaining = hf8_height - height
        return _make_side(
            "WAITING",
            f"HF8 height {hf8_height:,} announced; {remaining:,} blocks remaining (current {height:,})",
            source,
            check_date,
        )

    return _make_side("UNKNOWN", "HF8 height not published yet", source, check_date)


def evaluate_node_adoption(curated: dict[str, Any], check_date: str) -> dict[str, Any]:
    """Evaluate public node-version adoption; UNKNOWN when no public source exists."""
    node_info = curated.get("node_adoption")
    if isinstance(node_info, dict):
        pct = node_info.get("percentage")
        threshold = node_info.get("threshold")
        src = node_info.get("source")
        src_date = str(node_info.get("source_date") or check_date)
        if isinstance(pct, (int, float)) and isinstance(threshold, (int, float)) and src:
            if pct >= threshold:
                return _make_side(
                    "READY",
                    f"Node adoption {pct:.1f}% meets threshold {threshold:.1f}%",
                    str(src),
                    src_date,
                )
            return _make_side(
                "WAITING",
                f"Node adoption {pct:.1f}% below threshold {threshold:.1f}%",
                str(src),
                src_date,
            )

    return _make_side("UNKNOWN", "No public node-version source found", None, check_date)


def evaluate_curated_side(side_name: str, curated: dict[str, Any], check_date: str) -> dict[str, Any]:
    """Evaluate a curated-only side (audit or thorchain) uniformly."""
    sides = curated.get("sides") or {}
    entry = sides.get(side_name) or {}
    status = str(entry.get("status") or "WAITING").upper()
    if status not in {"READY", "WAITING", "BLOCKED", "UNKNOWN"}:
        status = "WAITING"
    evidence = str(entry.get("evidence") or f"Curated status for {side_name}")
    source = entry.get("source")
    source_date = str(entry.get("source_date") or check_date)
    return _make_side(status, evidence, source, source_date)


def build_readiness_snapshot(
    *,
    height_obs: HeightObservation,
    releases: list[dict[str, Any]],
    commits: list[dict[str, Any]],
    curated: dict[str, Any],
    now_utc: datetime | None = None,
) -> dict[str, Any]:
    """Assemble the canonical JSON readiness snapshot."""
    checked_at_utc, checked_at_wib, wib_date = format_timestamps(now_utc)
    latest_rel = releases[0] if releases else {"tag": "unknown", "date": "", "commit": None}
    latest_commit = commits[0] if commits else {"sha": "unknown", "date": ""}
    hf8_height = curated.get("hf8_activation_height")
    if not isinstance(hf8_height, int):
        hf8_height = None

    sides = {
        "releases": evaluate_releases(releases, commits, curated, wib_date),
        "activation": evaluate_activation(height_obs.height, height_obs.is_hardfork_active, curated, wib_date),
        "node_adoption": evaluate_node_adoption(curated, wib_date),
        "audit": evaluate_curated_side("audit", curated, wib_date),
        "thorchain": evaluate_curated_side("thorchain", curated, wib_date),
    }

    return {
        "checked_at_utc": checked_at_utc,
        "checked_at_wib": checked_at_wib,
        "height": height_obs.height,
        "height_source": height_obs.source,
        "latest_release": {
            "tag": latest_rel["tag"],
            "date": latest_rel["date"],
            "commit": latest_rel.get("commit"),
        },
        "master_commit": {
            "sha": latest_commit["sha"],
            "date": latest_commit["date"],
        },
        "hf8_activation_height": hf8_height,
        "sides": sides,
    }


def collect_live_snapshot(
    *,
    data_dir: Path,
    refresh: bool = False,
    ttl_seconds: int = DEFAULT_CACHE_TTL_SECONDS,
    transport: TransportFn | None = None,
    now_utc: datetime | None = None,
) -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]]]:
    """Fetch all required live sources and build the readiness snapshot.

    Raises DegradedRunError if GitHub data or height cannot be fetched live.
    """
    errors: list[str] = []
    releases: list[dict[str, Any]] = []
    commits: list[dict[str, Any]] = []
    height_obs: HeightObservation | None = None

    cache_dir = data_dir / "cache"
    try:
        releases, commits, _ = fetch_github_data(
            cache_dir=cache_dir,
            ttl_seconds=ttl_seconds,
            refresh=refresh,
            transport=transport,
        )
    except FetchError as exc:
        errors.append(f"github ({exc.source}): {exc.reason}")

    try:
        height_obs = fetch_live_height(transport=transport)
    except FetchError as exc:
        errors.append(f"height ({exc.source}): {exc.reason}")

    if errors or height_obs is None:
        raise DegradedRunError(errors)

    curated = load_curated_status(data_dir / "curated-status.json")
    snapshot = build_readiness_snapshot(
        height_obs=height_obs,
        releases=releases,
        commits=commits,
        curated=curated,
        now_utc=now_utc,
    )
    return snapshot, releases, commits


def snapshot_wib_date(snapshot: dict[str, Any]) -> str:
    """Extract YYYY-MM-DD WIB date string from a snapshot dict."""
    wib_str = str(snapshot.get("checked_at_wib") or "")
    if len(wib_str) >= 10 and re.match(r"^\d{4}-\d{2}-\d{2}", wib_str):
        return wib_str[:10]
    utc_str = str(snapshot.get("checked_at_utc") or "")
    if len(utc_str) >= 10:
        return utc_str[:10]
    return datetime.now(WIB_TZ).strftime("%Y-%m-%d")


def save_snapshot(snapshot: dict[str, Any], snapshots_dir: Path) -> Path:
    """Save snapshot to data/snapshots/YYYY-MM-DD.json, overwriting same-day runs."""
    snapshots_dir.mkdir(parents=True, exist_ok=True)
    day = snapshot_wib_date(snapshot)
    target = snapshots_dir / f"{day}.json"
    target.write_text(json.dumps(snapshot, indent=2) + "\n", encoding="utf-8")
    return target


def load_snapshots(snapshots_dir: Path) -> list[dict[str, Any]]:
    """Load daily snapshot files sorted chronologically by date."""
    if not snapshots_dir.exists():
        return []
    snapshots: list[dict[str, Any]] = []
    for path in sorted(snapshots_dir.iterdir()):
        if not path.is_file() or not SNAPSHOT_FILENAME_RE.match(path.name):
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if isinstance(data, dict) and "sides" in data:
            snapshots.append(data)
    return snapshots


def build_honest_warnings(snapshot: dict[str, Any]) -> list[str]:
    """Generate honest disclosure warnings for UNKNOWN/TBD fields and curated dates."""
    warnings: list[str] = []
    if snapshot.get("hf8_activation_height") is None:
        warnings.append("hf8_activation_height is TBD (null): distance in blocks cannot be computed yet.")
    sides = snapshot.get("sides") or {}
    for side_name in SIDE_ORDER:
        side = sides.get(side_name) or {}
        if side.get("status") == "UNKNOWN":
            warnings.append(f"{side_name} is UNKNOWN: {side.get('evidence', 'no public source')}.")
    for curated_side in ("audit", "thorchain"):
        side = sides.get(curated_side) or {}
        if side.get("source_date"):
            warnings.append(f"{curated_side} is curated manually (source_date: {side['source_date']}).")
    return warnings
