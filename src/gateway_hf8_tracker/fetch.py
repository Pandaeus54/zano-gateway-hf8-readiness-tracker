"""HTTP transport, local cache, and parsers for public Zano readiness sources."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

GITHUB_RELEASES_URL = "https://api.github.com/repos/hyle-team/zano/releases?per_page=10"
GITHUB_COMMITS_URL = "https://api.github.com/repos/hyle-team/zano/commits?per_page=20"
EXPLORER_URL = "https://explorer.zano.org"
DAEMON_RPC_URL = "http://37.27.100.59:10500/json_rpc"
ZANOSTATS_URL = "https://zanostats.com"

USER_AGENT = "zano-gateway-hf8-readiness-tracker/0.1.0"
DEFAULT_TIMEOUT_SECONDS = 15
DEFAULT_RETRIES = 2
DEFAULT_CACHE_TTL_SECONDS = 900

GATEWAY_RE = re.compile(r"\bgateway(?:s|[-_ ]address(?:es)?)?\b", re.IGNORECASE)
HF8_RE = re.compile(r"\b(?:hf\s*8|hard\s*fork\s*8|zano_hardfork_08)\b", re.IGNORECASE)
HF7_ROLLBACK_RE = re.compile(r"hf7\s+rollback|rollback\s+introduced\s+in\s+(?:the\s+)?emergency\s+release\s+2\.2\.3\.600", re.IGNORECASE)
BUILD_HASH_RE = re.compile(r"\[([0-9a-f]{7,40})\]", re.IGNORECASE)
NEXT_DATA_RE = re.compile(r'<script[^>]+id=["\']__NEXT_DATA__["\'][^>]*>(.*?)</script>', re.DOTALL | re.IGNORECASE)
HTML_HEIGHT_RE = re.compile(r"Height\s*</p>\s*<div[^>]*>\s*<p[^>]*>\s*([\d\s,]+)\s*</p>", re.IGNORECASE)

TransportFn = Callable[[str, str, bytes | None, dict[str, str] | None, int], str]


class FetchError(RuntimeError):
    """Raised when a live data source fails after retries and fallback."""

    def __init__(self, source: str, reason: str) -> None:
        self.source = source
        self.reason = reason
        super().__init__(f"{source}: {reason}")


@dataclass(frozen=True)
class HeightObservation:
    """Normalized chain height and optional hardfork flags from a live source."""

    height: int
    source: str
    is_hardfork_active: list[bool]
    node_version: str | None = None


def _urllib_request(
    url: str,
    method: str = "GET",
    body: bytes | None = None,
    headers: dict[str, str] | None = None,
    timeout: int = DEFAULT_TIMEOUT_SECONDS,
) -> str:
    req_headers = {"User-Agent": USER_AGENT, "Accept": "application/json, text/html, */*"}
    if headers:
        req_headers.update(headers)
    req = urllib.request.Request(url, data=body, headers=req_headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            status = getattr(resp, "status", 200)
            if status >= 400:
                raise FetchError(url, f"HTTP {status}")
            return resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        raise FetchError(url, f"HTTP {exc.code}: {exc.reason}") from exc
    except urllib.error.URLError as exc:
        raise FetchError(url, f"URL error: {exc.reason}") from exc
    except OSError as exc:
        raise FetchError(url, f"Network error: {exc}") from exc


def _curl_request(
    url: str,
    method: str = "GET",
    body: bytes | None = None,
    headers: dict[str, str] | None = None,
    timeout: int = DEFAULT_TIMEOUT_SECONDS,
) -> str:
    curl_bin = shutil.which("curl") or shutil.which("curl.exe")
    if not curl_bin:
        raise FetchError(url, "curl binary not found")

    cmd = [
        curl_bin,
        "-sS",
        "-L",
        "--max-time",
        str(timeout),
        "-A",
        USER_AGENT,
        "-X",
        method,
        "-w",
        "\n__CURL_STATUS__:%{http_code}",
    ]
    if headers:
        for key, value in headers.items():
            cmd.extend(["-H", f"{key}: {value}"])
    if body is not None:
        cmd.extend(["--data-binary", body.decode("utf-8")])
    cmd.append(url)

    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if proc.returncode != 0:
        raise FetchError(url, f"curl exit {proc.returncode}: {proc.stderr.strip()}")

    marker = re.search(r"\n__CURL_STATUS__:(\d+)\s*$", proc.stdout)
    if not marker:
        return proc.stdout
    status = int(marker.group(1))
    payload = proc.stdout[: marker.start()]
    if status >= 400 or status == 0:
        raise FetchError(url, f"curl HTTP {status}")
    return payload


def fetch_with_retry(
    url: str,
    *,
    method: str = "GET",
    body: bytes | None = None,
    headers: dict[str, str] | None = None,
    timeout: int = DEFAULT_TIMEOUT_SECONDS,
    retries: int = DEFAULT_RETRIES,
    transport: TransportFn | None = None,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> str:
    """Fetch a URL using urllib with retry and curl fallback."""
    last_error: Exception | None = None
    for attempt in range(retries + 1):
        if transport is not None:
            try:
                return transport(url, method, body, headers, timeout)
            except Exception as exc:
                last_error = exc
        else:
            try:
                return _urllib_request(url, method=method, body=body, headers=headers, timeout=timeout)
            except FetchError as urllib_exc:
                try:
                    return _curl_request(url, method=method, body=body, headers=headers, timeout=timeout)
                except FetchError as curl_exc:
                    last_error = FetchError(url, f"{urllib_exc.reason}; curl fallback: {curl_exc.reason}")

        if attempt < retries:
            sleep_fn(0.4 * (attempt + 1))

    if isinstance(last_error, FetchError):
        raise last_error
    raise FetchError(url, str(last_error or "Unknown fetch failure"))


def read_cache(cache_path: Path, ttl_seconds: int, now_ts: float | None = None) -> Any | None:
    """Return cached JSON payload when present and within TTL; otherwise None."""
    if not cache_path.exists():
        return None
    try:
        data = json.loads(cache_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    cached_at = data.get("cached_at")
    if not isinstance(cached_at, (int, float)):
        return None
    current = time.time() if now_ts is None else now_ts
    if current - cached_at > ttl_seconds:
        return None
    return data.get("payload")


def write_cache(cache_path: Path, payload: Any, now_ts: float | None = None) -> None:
    """Persist JSON payload to cache with a timestamp."""
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    record = {
        "cached_at": time.time() if now_ts is None else now_ts,
        "payload": payload,
    }
    cache_path.write_text(json.dumps(record, indent=2), encoding="utf-8")


def _text_has_keywords(text: str) -> tuple[bool, bool]:
    return bool(GATEWAY_RE.search(text)), bool(HF8_RE.search(text))


def normalize_release_tag(tag_name: str, name: str = "") -> str:
    """Ensure release tag carries a consistent leading 'v' when numeric."""
    candidate = (tag_name or name or "").strip()
    if not candidate:
        return "unknown"
    if candidate.startswith("v"):
        return candidate
    if candidate[0].isdigit():
        return f"v{candidate}"
    return candidate


def extract_build_commit(body: str, commits: list[dict[str, Any]] | None = None, tag: str = "") -> str | None:
    """Extract short build commit SHA from release notes or matching build-number commit."""
    match = BUILD_HASH_RE.search(body or "")
    if match:
        return match.group(1)[:7].lower()
    if commits and tag:
        parts = tag.lstrip("v").split(".")
        build_num = parts[-1] if parts and parts[-1].isdigit() else None
        if build_num:
            for item in commits:
                msg = item.get("message", "")
                if f"-> {build_num}" in msg:
                    return item.get("sha")
    return None


def parse_github_releases(raw_json: str, commits: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    """Parse GitHub Releases API JSON into normalized release dicts."""
    try:
        items = json.loads(raw_json)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid GitHub releases JSON: {exc}") from exc
    if not isinstance(items, list):
        raise ValueError("GitHub releases payload must be a JSON list")

    releases: list[dict[str, Any]] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        raw_tag = str(item.get("tag_name") or "").strip()
        name = str(item.get("name") or "").strip()
        published_at = str(item.get("published_at") or item.get("created_at") or "").strip()
        body = str(item.get("body") or "")
        combined_text = f"{raw_tag}\n{name}\n{body}"
        mentions_gw, mentions_hf8 = _text_has_keywords(combined_text)
        releases.append(
            {
                "tag": normalize_release_tag(raw_tag, name),
                "raw_tag": raw_tag,
                "name": name or raw_tag,
                "date": published_at[:10] if len(published_at) >= 10 else "",
                "published_at": published_at,
                "commit": extract_build_commit(body, commits=commits, tag=raw_tag),
                "target_commitish": str(item.get("target_commitish") or ""),
                "html_url": str(item.get("html_url") or ""),
                "prerelease": bool(item.get("prerelease", False)),
                "draft": bool(item.get("draft", False)),
                "body": body,
                "mentions_gateway": mentions_gw,
                "mentions_hf8": mentions_hf8,
                "carries_hf7_rollback": bool(HF7_ROLLBACK_RE.search(body)),
            }
        )
    return releases


def parse_github_commits(raw_json: str) -> list[dict[str, Any]]:
    """Parse GitHub Commits API JSON into normalized commit dicts."""
    try:
        items = json.loads(raw_json)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid GitHub commits JSON: {exc}") from exc
    if not isinstance(items, list):
        raise ValueError("GitHub commits payload must be a JSON list")

    commits: list[dict[str, Any]] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        full_sha = str(item.get("sha") or "").strip()
        commit_obj = item.get("commit") or {}
        committer = commit_obj.get("committer") or commit_obj.get("author") or {}
        committed_at = str(committer.get("date") or "").strip()
        message = str(commit_obj.get("message") or "").strip()
        mentions_gw, mentions_hf8 = _text_has_keywords(message)
        commits.append(
            {
                "sha": full_sha[:7],
                "full_sha": full_sha,
                "date": committed_at[:10] if len(committed_at) >= 10 else "",
                "committed_at": committed_at,
                "title": message.splitlines()[0] if message else "",
                "message": message,
                "html_url": str(item.get("html_url") or ""),
                "mentions_gateway": mentions_gw,
                "mentions_hf8": mentions_hf8,
            }
        )
    return commits


def parse_explorer_html(html: str, source_url: str = EXPLORER_URL) -> HeightObservation:
    """Extract tip block height and hardfork flags from explorer.zano.org HTML."""
    next_match = NEXT_DATA_RE.search(html)
    if next_match:
        try:
            next_data = json.loads(next_match.group(1))
            page_props = next_data.get("props", {}).get("pageProps", {})
            info = page_props.get("info") or {}
            latest_blocks = page_props.get("latestBlocks") or []
            hf_flags = [bool(x) for x in (info.get("is_hardfok_active") or [])]

            height_val: int | None = None
            if latest_blocks and isinstance(latest_blocks[0], dict) and "height" in latest_blocks[0]:
                height_val = int(latest_blocks[0]["height"])
            elif isinstance(info.get("height"), int) and info["height"] > 1:
                height_val = int(info["height"]) - 1

            if height_val is not None and height_val > 0:
                mi = info.get("mi") or {}
                ver = None
                if mi:
                    ver = f"{mi.get('ver_major')}.{mi.get('ver_minor')}.{mi.get('ver_revision')}.{mi.get('build_no')}"
                return HeightObservation(
                    height=height_val,
                    source=source_url,
                    is_hardfork_active=hf_flags,
                    node_version=ver,
                )
        except (json.JSONDecodeError, KeyError, TypeError, ValueError):
            pass

    dom_match = HTML_HEIGHT_RE.search(html)
    if dom_match:
        digits = re.sub(r"[^\d]", "", dom_match.group(1))
        if digits and int(digits) > 0:
            return HeightObservation(height=int(digits), source=source_url, is_hardfork_active=[])

    raise ValueError("Could not parse block height from explorer HTML")


def parse_zanostats_html(html: str) -> int | None:
    """Parse block height from ZanoStats HTML only if an explicit height field exists."""
    explicit_json = re.search(r'"(?:block_?height|chain_?height|current_?height)"\s*:\s*(\d{6,9})', html)
    if explicit_json:
        return int(explicit_json.group(1))
    explicit_dom = re.search(r"(?:Block\s+Height|Current\s+Height)\s*</[^>]+>\s*<[^>]+>\s*([\d,\s]{6,12})\s*<", html, re.IGNORECASE)
    if explicit_dom:
        digits = re.sub(r"[^\d]", "", explicit_dom.group(1))
        if digits:
            return int(digits)
    return None


def parse_daemon_getinfo(raw_json: str, source_url: str = DAEMON_RPC_URL) -> HeightObservation:
    """Parse Zano daemon JSON-RPC `getinfo` response into a HeightObservation."""
    try:
        payload = json.loads(raw_json)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid daemon RPC JSON: {exc}") from exc

    if payload.get("error"):
        raise ValueError(f"Daemon RPC error: {payload['error']}")
    result = payload.get("result")
    if not isinstance(result, dict):
        raise ValueError("Daemon RPC response missing result object")
    if result.get("status") not in (None, "OK"):
        raise ValueError(f"Daemon RPC status not OK: {result.get('status')}")

    raw_height = result.get("height")
    if not isinstance(raw_height, int) or raw_height <= 1:
        raise ValueError(f"Invalid daemon height: {raw_height!r}")

    # Zano daemon getinfo `height` is next-block height (tip + 1); subtract 1 to align with Explorer tip height.
    tip_height = raw_height - 1
    hf_flags = [bool(x) for x in (result.get("is_hardfok_active") or [])]
    version = str(result.get("version")) if result.get("version") else None
    return HeightObservation(
        height=tip_height,
        source=source_url,
        is_hardfork_active=hf_flags,
        node_version=version,
    )


def fetch_github_data(
    *,
    cache_dir: Path | None = None,
    ttl_seconds: int = DEFAULT_CACHE_TTL_SECONDS,
    refresh: bool = False,
    transport: TransportFn | None = None,
    now_ts: float | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], bool]:
    """Fetch GitHub releases and commits with local cache.

    Returns (releases, commits, used_cache).
    """
    used_cache = False
    raw_commits: str | None = None
    raw_releases: str | None = None

    commits_cache = cache_dir / "github_commits.json" if cache_dir else None
    releases_cache = cache_dir / "github_releases.json" if cache_dir else None

    if not refresh and commits_cache and releases_cache:
        cached_commits = read_cache(commits_cache, ttl_seconds, now_ts=now_ts)
        cached_releases = read_cache(releases_cache, ttl_seconds, now_ts=now_ts)
        if isinstance(cached_commits, str) and isinstance(cached_releases, str):
            raw_commits = cached_commits
            raw_releases = cached_releases
            used_cache = True

    if raw_commits is None:
        raw_commits = fetch_with_retry(
            GITHUB_COMMITS_URL,
            headers={"Accept": "application/vnd.github+json"},
            transport=transport,
        )
        if commits_cache:
            write_cache(commits_cache, raw_commits, now_ts=now_ts)

    if raw_releases is None:
        raw_releases = fetch_with_retry(
            GITHUB_RELEASES_URL,
            headers={"Accept": "application/vnd.github+json"},
            transport=transport,
        )
        if releases_cache:
            write_cache(releases_cache, raw_releases, now_ts=now_ts)

    try:
        commits = parse_github_commits(raw_commits)
    except ValueError as exc:
        raise FetchError(GITHUB_COMMITS_URL, str(exc)) from exc

    try:
        releases = parse_github_releases(raw_releases, commits=commits)
    except ValueError as exc:
        raise FetchError(GITHUB_RELEASES_URL, str(exc)) from exc

    return releases, commits, used_cache


def fetch_live_height(
    *,
    transport: TransportFn | None = None,
) -> HeightObservation:
    """Fetch live tip height from Explorer SSR HTML with public daemon RPC fallback."""
    errors: list[str] = []

    try:
        html = fetch_with_retry(EXPLORER_URL, transport=transport)
        return parse_explorer_html(html, source_url=EXPLORER_URL)
    except (FetchError, ValueError) as exc:
        errors.append(f"explorer ({EXPLORER_URL}): {exc}")

    rpc_body = json.dumps({"jsonrpc": "2.0", "id": 0, "method": "getinfo", "params": {"flags": 0}}).encode("utf-8")
    try:
        rpc_raw = fetch_with_retry(
            DAEMON_RPC_URL,
            method="POST",
            body=rpc_body,
            headers={"Content-Type": "application/json"},
            transport=transport,
        )
        return parse_daemon_getinfo(rpc_raw, source_url=DAEMON_RPC_URL)
    except (FetchError, ValueError) as exc:
        errors.append(f"daemon_rpc ({DAEMON_RPC_URL}): {exc}")

    raise FetchError("height", " | ".join(errors))
