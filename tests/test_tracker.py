"""Offline unit tests against live-captured Zano fixtures (zero network calls)."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parents[1] / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from gateway_hf8_tracker.cli import main  # noqa: E402
from gateway_hf8_tracker.fetch import (  # noqa: E402
    DAEMON_RPC_URL,
    EXPLORER_URL,
    GITHUB_COMMITS_URL,
    GITHUB_RELEASES_URL,
    FetchError,
    HeightObservation,
    extract_build_commit,
    fetch_github_data,
    fetch_live_height,
    normalize_release_tag,
    parse_daemon_getinfo,
    parse_explorer_html,
    parse_github_commits,
    parse_github_releases,
    parse_zanostats_html,
    read_cache,
    write_cache,
)
from gateway_hf8_tracker.report import render_report_html, write_report_html  # noqa: E402
from gateway_hf8_tracker.status import (  # noqa: E402
    SIDE_ORDER,
    DegradedRunError,
    build_honest_warnings,
    build_readiness_snapshot,
    collect_live_snapshot,
    default_curated_status,
    evaluate_activation,
    evaluate_curated_side,
    evaluate_node_adoption,
    evaluate_releases,
    format_timestamps,
    load_curated_status,
    load_snapshots,
    save_snapshot,
    snapshot_wib_date,
)

FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"


def _fixture(name: str) -> str:
    return (FIXTURES_DIR / name).read_text(encoding="utf-8")


def _make_mock_transport(
    *,
    explorer_html: str | Exception | None = None,
    daemon_json: str | Exception | None = None,
    releases_json: str | Exception | None = None,
    commits_json: str | Exception | None = None,
):
    rel_payload = _fixture("github_releases.json") if releases_json is None else releases_json
    com_payload = _fixture("github_commits.json") if commits_json is None else commits_json
    exp_payload = _fixture("explorer_home.html") if explorer_html is None else explorer_html
    rpc_payload = _fixture("rpc_getinfo.json") if daemon_json is None else daemon_json

    def transport(url: str, method: str, body: bytes | None, headers: dict[str, str] | None, timeout: int) -> str:
        if "api.github.com/repos/hyle-team/zano/releases" in url:
            if isinstance(rel_payload, Exception):
                raise rel_payload
            return rel_payload
        if "api.github.com/repos/hyle-team/zano/commits" in url:
            if isinstance(com_payload, Exception):
                raise com_payload
            return com_payload
        if url.startswith(EXPLORER_URL):
            if isinstance(exp_payload, Exception):
                raise exp_payload
            return exp_payload
        if url == DAEMON_RPC_URL:
            if isinstance(rpc_payload, Exception):
                raise rpc_payload
            return rpc_payload
        raise FetchError(url, "Unexpected URL in mock transport")

    return transport


class TestGitHubParsing(unittest.TestCase):
    def test_parse_live_releases_fixture(self) -> None:
        commits = parse_github_commits(_fixture("github_commits.json"))
        releases = parse_github_releases(_fixture("github_releases.json"), commits=commits)
        self.assertGreaterEqual(len(releases), 5)
        latest = releases[0]
        self.assertEqual(latest["tag"], "v2.2.3.609")
        self.assertEqual(latest["raw_tag"], "2.2.3.609")
        self.assertEqual(latest["date"], "2026-11-16")
        self.assertEqual(latest["commit"], "2ae520c")
        self.assertTrue(latest["mentions_gateway"])
        self.assertTrue(latest["mentions_hf8"])
        self.assertTrue(latest["carries_hf7_rollback"])

    def test_parse_live_commits_fixture(self) -> None:
        commits = parse_github_commits(_fixture("github_commits.json"))
        self.assertGreaterEqual(len(commits), 10)
        self.assertEqual(commits[0]["sha"], "d49f34a")
        self.assertEqual(commits[0]["date"], "2026-11-16")
        gw_commits = [c for c in commits if c["mentions_gateway"] or c["mentions_hf8"]]
        self.assertTrue(any(c["sha"] == "32a7881" for c in gw_commits))

    def test_normalize_release_tag(self) -> None:
        self.assertEqual(normalize_release_tag("2.2.3.609"), "v2.2.3.609")
        self.assertEqual(normalize_release_tag("v2.3.0.700"), "v2.3.0.700")
        self.assertEqual(normalize_release_tag("", "v2.2.3.609"), "v2.2.3.609")
        self.assertEqual(normalize_release_tag(""), "unknown")

    def test_extract_build_commit_from_commit_list_fallback(self) -> None:
        commits = [{"sha": "abc1234", "message": "=== build number: 699 -> 700 ==="}]
        self.assertEqual(extract_build_commit("no hash here", commits=commits, tag="2.3.0.700"), "abc1234")
        self.assertIsNone(extract_build_commit("no hash here", commits=commits, tag="2.3.0.701"))

    def test_parse_github_releases_invalid_json(self) -> None:
        with self.assertRaises(ValueError):
            parse_github_releases("{bad json")
        with self.assertRaises(ValueError):
            parse_github_releases('{"not": "a list"}')

    def test_parse_github_commits_invalid_json(self) -> None:
        with self.assertRaises(ValueError):
            parse_github_commits("not json")
        with self.assertRaises(ValueError):
            parse_github_commits('{"error": "rate limit"}')


class TestHeightParsing(unittest.TestCase):
    def test_parse_explorer_live_fixture_next_data(self) -> None:
        obs = parse_explorer_html(_fixture("explorer_home.html"))
        self.assertEqual(obs.height, 3937220)
        self.assertEqual(obs.source, EXPLORER_URL)
        self.assertEqual(len(obs.is_hardfork_active), 8)
        self.assertTrue(all(obs.is_hardfork_active))

    def test_parse_explorer_dom_fallback_without_next_data(self) -> None:
        dom_only = '<div><p class="title">Height</p><div><p class="val">3 940 123</p></div></div>'
        obs = parse_explorer_html(dom_only)
        self.assertEqual(obs.height, 3940123)
        self.assertEqual(obs.is_hardfork_active, [])

    def test_parse_explorer_raises_when_missing(self) -> None:
        with self.assertRaises(ValueError):
            parse_explorer_html("<html><body>Explorer offline</body></html>")

    def test_parse_daemon_getinfo_live_fixture(self) -> None:
        obs = parse_daemon_getinfo(_fixture("rpc_getinfo.json"))
        self.assertEqual(obs.height, 3937224)
        self.assertEqual(obs.source, DAEMON_RPC_URL)
        self.assertEqual(len(obs.is_hardfork_active), 8)
        self.assertEqual(obs.node_version, "2.2.3.609[2ae520c]")

    def test_parse_daemon_getinfo_errors(self) -> None:
        with self.assertRaises(ValueError):
            parse_daemon_getinfo("{bad")
        with self.assertRaises(ValueError):
            parse_daemon_getinfo(json.dumps({"error": {"code": -1, "message": "boom"}}))
        with self.assertRaises(ValueError):
            parse_daemon_getinfo(json.dumps({"result": {"status": "BUSY", "height": 100}}))
        with self.assertRaises(ValueError):
            parse_daemon_getinfo(json.dumps({"result": {"status": "OK", "height": 0}}))

    def test_parse_zanostats_live_fixture_returns_none_honestly(self) -> None:
        # Live ZanoStats home contains chart float decimals like .3939605, never block height.
        self.assertIsNone(parse_zanostats_html(_fixture("zanostats_home.html")))

    def test_parse_zanostats_synthetic_height(self) -> None:
        self.assertEqual(parse_zanostats_html('{"block_height": 3950000}'), 3950000)
        self.assertEqual(parse_zanostats_html("<span>Block Height</span><strong>3,950,001</strong>"), 3950001)

    def test_fetch_live_height_explorer_primary(self) -> None:
        transport = _make_mock_transport()
        obs = fetch_live_height(transport=transport)
        self.assertEqual(obs.height, 3937220)
        self.assertEqual(obs.source, EXPLORER_URL)

    def test_fetch_live_height_falls_back_to_daemon_rpc(self) -> None:
        transport = _make_mock_transport(explorer_html=FetchError(EXPLORER_URL, "HTTP 502"))
        obs = fetch_live_height(transport=transport)
        self.assertEqual(obs.height, 3937224)
        self.assertEqual(obs.source, DAEMON_RPC_URL)

    def test_fetch_live_height_fails_when_both_down(self) -> None:
        transport = _make_mock_transport(
            explorer_html=FetchError(EXPLORER_URL, "HTTP 503"),
            daemon_json=FetchError(DAEMON_RPC_URL, "Connection refused"),
        )
        with self.assertRaises(FetchError) as ctx:
            fetch_live_height(transport=transport)
        self.assertIn("explorer", ctx.exception.reason)
        self.assertIn("daemon_rpc", ctx.exception.reason)


class TestGitHubCache(unittest.TestCase):
    def test_cache_used_within_ttl_and_bypassed_on_refresh(self) -> None:
        calls = {"count": 0}
        base_transport = _make_mock_transport()

        def counting_transport(url, method, body, headers, timeout):
            calls["count"] += 1
            return base_transport(url, method, body, headers, timeout)

        with tempfile.TemporaryDirectory() as tmp:
            cache_dir = Path(tmp) / "cache"
            rels1, _, used1 = fetch_github_data(cache_dir=cache_dir, ttl_seconds=900, transport=counting_transport, now_ts=1000.0)
            self.assertFalse(used1)
            self.assertEqual(calls["count"], 2)
            self.assertEqual(rels1[0]["tag"], "v2.2.3.609")

            # Second call within TTL uses disk cache (0 transport calls)
            _, _, used2 = fetch_github_data(cache_dir=cache_dir, ttl_seconds=900, transport=counting_transport, now_ts=1100.0)
            self.assertTrue(used2)
            self.assertEqual(calls["count"], 2)

            # Refresh bypasses cache
            _, _, used3 = fetch_github_data(
                cache_dir=cache_dir, ttl_seconds=900, refresh=True, transport=counting_transport, now_ts=1105.0
            )
            self.assertFalse(used3)
            self.assertEqual(calls["count"], 4)

    def test_expired_cache_does_not_mask_live_failure(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cache_dir = Path(tmp) / "cache"
            write_cache(cache_dir / "github_commits.json", _fixture("github_commits.json"), now_ts=100.0)
            write_cache(cache_dir / "github_releases.json", _fixture("github_releases.json"), now_ts=100.0)
            self.assertIsNone(read_cache(cache_dir / "github_commits.json", ttl_seconds=60, now_ts=500.0))

            failing = _make_mock_transport(releases_json=FetchError(GITHUB_RELEASES_URL, "rate limit"))
            with self.assertRaises(FetchError):
                fetch_github_data(cache_dir=cache_dir, ttl_seconds=60, transport=failing, now_ts=500.0)


class TestSideStatusRules(unittest.TestCase):
    def setUp(self) -> None:
        self.commits = parse_github_commits(_fixture("github_commits.json"))
        self.releases = parse_github_releases(_fixture("github_releases.json"), commits=self.commits)
        self.curated = default_curated_status()

    def test_releases_baseline_2_2_3_609_is_waiting(self) -> None:
        side = evaluate_releases(self.releases, self.commits, self.curated, "2026-12-08")
        self.assertEqual(side["status"], "WAITING")
        self.assertIn("v2.2.3.609", side["evidence"])

    def test_releases_post_baseline_hf8_release_is_ready(self) -> None:
        new_rel = [
            {
                "tag": "v2.3.0.700",
                "date": "2027-01-15",
                "published_at": "2027-01-15T12:00:00Z",
                "commit": "abcdef1",
                "html_url": "https://github.com/hyle-team/zano/releases/tag/2.3.0.700",
                "mentions_gateway": True,
                "mentions_hf8": True,
                "carries_hf7_rollback": False,
            }
        ]
        side = evaluate_releases(new_rel + self.releases, self.commits, self.curated, "2027-01-15")
        self.assertEqual(side["status"], "READY")
        self.assertIn("v2.3.0.700", side["evidence"])

    def test_releases_post_baseline_commit_hf8_is_ready(self) -> None:
        new_commit = [
            {
                "sha": "999aaaa",
                "date": "2027-01-05",
                "committed_at": "2027-01-05T10:00:00Z",
                "title": "Enable ZANO_HARDFORK_08 and re-enable gateway addresses",
                "html_url": "https://github.com/hyle-team/zano/commit/999aaaa",
                "mentions_gateway": True,
                "mentions_hf8": True,
            }
        ]
        side = evaluate_releases(self.releases, new_commit + self.commits, self.curated, "2027-01-05")
        self.assertEqual(side["status"], "READY")
        self.assertIn("999aaaa", side["evidence"])

    def test_releases_blocked_override(self) -> None:
        curated = dict(self.curated)
        curated["releases_override"] = {"status": "BLOCKED", "evidence": "HF8 postponed", "source": "https://blog.zano.org", "source_date": "2027-01-10"}
        side = evaluate_releases(self.releases, self.commits, curated, "2027-01-10")
        self.assertEqual(side["status"], "BLOCKED")

    def test_activation_null_height_is_unknown(self) -> None:
        side = evaluate_activation(3937220, [True] * 8, self.curated, "2026-12-08")
        self.assertEqual(side["status"], "UNKNOWN")
        self.assertIn("not published", side["evidence"].lower())

    def test_activation_future_height_is_waiting_with_remaining_blocks(self) -> None:
        curated = dict(self.curated, hf8_activation_height=4100000)
        side = evaluate_activation(3937220, [True] * 8, curated, "2026-12-08")
        self.assertEqual(side["status"], "WAITING")
        self.assertIn("162,780", side["evidence"])

    def test_activation_reached_height_is_ready(self) -> None:
        curated = dict(self.curated, hf8_activation_height=4100000)
        side = evaluate_activation(4100000, [True] * 8, curated, "2027-03-01")
        self.assertEqual(side["status"], "READY")

    def test_activation_onchain_hf8_flag_is_ready(self) -> None:
        side = evaluate_activation(4100500, [True] * 9, self.curated, "2027-03-01")
        self.assertEqual(side["status"], "READY")
        self.assertIn("is_hardfok_active[8]", side["evidence"])

    def test_activation_blocked_override(self) -> None:
        curated = dict(self.curated, activation_override={"status": "BLOCKED", "evidence": "HF8 cancelled"})
        side = evaluate_activation(3937220, [True] * 8, curated, "2026-12-08")
        self.assertEqual(side["status"], "BLOCKED")

    def test_node_adoption_unknown_by_default(self) -> None:
        side = evaluate_node_adoption(self.curated, "2026-12-08")
        self.assertEqual(side["status"], "UNKNOWN")
        self.assertIsNone(side["source"])

    def test_node_adoption_waiting_and_ready_thresholds(self) -> None:
        waiting_curated = {"node_adoption": {"percentage": 62.5, "threshold": 80.0, "source": "https://nodes.example", "source_date": "2027-02-01"}}
        self.assertEqual(evaluate_node_adoption(waiting_curated, "2027-02-01")["status"], "WAITING")

        ready_curated = {"node_adoption": {"percentage": 85.0, "threshold": 80.0, "source": "https://nodes.example", "source_date": "2027-02-10"}}
        self.assertEqual(evaluate_node_adoption(ready_curated, "2027-02-10")["status"], "READY")

    def test_curated_audit_and_thorchain_statuses(self) -> None:
        self.assertEqual(evaluate_curated_side("audit", self.curated, "2026-12-08")["status"], "WAITING")
        self.assertEqual(evaluate_curated_side("thorchain", self.curated, "2026-12-08")["status"], "WAITING")
        custom = {"sides": {"audit": {"status": "READY", "evidence": "Report out", "source": "https://blog.zano.org", "source_date": "2027-01-20"}}}
        res = evaluate_curated_side("audit", custom, "2027-01-21")
        self.assertEqual(res["status"], "READY")
        self.assertEqual(res["source_date"], "2027-01-20")


class TestSnapshotsAndDegraded(unittest.TestCase):
    def test_format_timestamps_utc_and_wib(self) -> None:
        utc_dt = datetime(2026, 12, 8, 18, 30, 0, tzinfo=timezone.utc)
        utc_s, wib_s, day_s = format_timestamps(utc_dt)
        self.assertEqual(utc_s, "2026-12-08T18:30:00Z")
        self.assertEqual(wib_s, "2026-12-09 01:30 WIB")
        self.assertEqual(day_s, "2026-12-09")

    def test_save_snapshot_overwrites_same_day_wib(self) -> None:
        commits = parse_github_commits(_fixture("github_commits.json"))
        releases = parse_github_releases(_fixture("github_releases.json"), commits=commits)
        curated = default_curated_status()
        with tempfile.TemporaryDirectory() as tmp:
            snaps_dir = Path(tmp) / "snapshots"
            s1 = build_readiness_snapshot(
                height_obs=HeightObservation(height=3937200, source=EXPLORER_URL, is_hardfork_active=[True] * 8),
                releases=releases,
                commits=commits,
                curated=curated,
                now_utc=datetime(2026, 12, 8, 8, 0, 0, tzinfo=timezone.utc),
            )
            s2 = build_readiness_snapshot(
                height_obs=HeightObservation(height=3937250, source=EXPLORER_URL, is_hardfork_active=[True] * 8),
                releases=releases,
                commits=commits,
                curated=curated,
                now_utc=datetime(2026, 12, 8, 15, 0, 0, tzinfo=timezone.utc),
            )
            p1 = save_snapshot(s1, snaps_dir)
            p2 = save_snapshot(s2, snaps_dir)
            self.assertEqual(p1, p2)
            self.assertEqual(p1.name, "2026-12-08.json")
            loaded = load_snapshots(snaps_dir)
            self.assertEqual(len(loaded), 1)
            self.assertEqual(loaded[0]["height"], 3937250)

    def test_load_snapshots_chronological_and_skips_invalid(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            snaps_dir = Path(tmp) / "snapshots"
            snaps_dir.mkdir()
            (snaps_dir / "2026-12-07.json").write_text(json.dumps({"height": 100, "sides": {}}), encoding="utf-8")
            (snaps_dir / "2026-12-08.json").write_text(json.dumps({"height": 200, "sides": {}}), encoding="utf-8")
            (snaps_dir / "notes.json").write_text("{}", encoding="utf-8")
            (snaps_dir / "2026-12-09.json").write_text("{corrupt", encoding="utf-8")
            loaded = load_snapshots(snaps_dir)
            self.assertEqual([x["height"] for x in loaded], [100, 200])

    def test_collect_live_snapshot_degraded_when_github_fails(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp) / "data"
            data_dir.mkdir()
            transport = _make_mock_transport(commits_json=FetchError(GITHUB_COMMITS_URL, "HTTP 500"))
            with self.assertRaises(DegradedRunError) as ctx:
                collect_live_snapshot(data_dir=data_dir, transport=transport)
            self.assertTrue(any("github" in e for e in ctx.exception.errors))

    def test_collect_live_snapshot_degraded_when_all_height_sources_fail(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp) / "data"
            data_dir.mkdir()
            transport = _make_mock_transport(
                explorer_html=FetchError(EXPLORER_URL, "timeout"),
                daemon_json=FetchError(DAEMON_RPC_URL, "refused"),
            )
            with self.assertRaises(DegradedRunError) as ctx:
                collect_live_snapshot(data_dir=data_dir, transport=transport)
            self.assertTrue(any("height" in e for e in ctx.exception.errors))

    def test_load_curated_status_reads_repo_file(self) -> None:
        repo_curated = Path(__file__).resolve().parents[1] / "data" / "curated-status.json"
        data = load_curated_status(repo_curated)
        self.assertIsNone(data["hf8_activation_height"])
        self.assertEqual(data["sides"]["audit"]["status"], "WAITING")
        self.assertEqual(data["sides"]["thorchain"]["status"], "WAITING")


class TestReportHtmlAndCliContract(unittest.TestCase):
    def _sample_snapshot(self) -> dict:
        commits = parse_github_commits(_fixture("github_commits.json"))
        releases = parse_github_releases(_fixture("github_releases.json"), commits=commits)
        return build_readiness_snapshot(
            height_obs=HeightObservation(height=3937220, source=EXPLORER_URL, is_hardfork_active=[True] * 8),
            releases=releases,
            commits=commits,
            curated=default_curated_status(),
            now_utc=datetime(2026, 12, 8, 8, 51, 0, tzinfo=timezone.utc),
        )

    def test_render_report_html_is_offline_and_escapes_xss(self) -> None:
        snap = self._sample_snapshot()
        snap["sides"]["audit"]["evidence"] = "<script>alert(1)</script> & pending"
        html_doc = render_report_html(snap, history=[snap])
        self.assertIn("Zano Gateway Address &amp; HF8 Readiness Tracker", html_doc)
        self.assertIn("3,937,220", html_doc)
        self.assertIn("TBD (not published)", html_doc)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", html_doc)
        self.assertNotIn("<script src=", html_doc)
        self.assertNotIn('<link rel="stylesheet" href="http', html_doc)
        self.assertEqual(html_doc.count("\u2014"), 0)
        self.assertEqual(html_doc.count("\u2013"), 0)

    def test_write_report_html_creates_file(self) -> None:
        snap = self._sample_snapshot()
        with tempfile.TemporaryDirectory() as tmp:
            out = write_report_html(snap, Path(tmp) / "nested" / "report.html", history=[snap])
            self.assertTrue(out.exists())
            self.assertIn("tracker-snapshot-data", out.read_text(encoding="utf-8"))

    def test_cli_status_json_contract(self) -> None:
        transport = _make_mock_transport()
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp) / "data"
            data_dir.mkdir()
            (data_dir / "curated-status.json").write_text(
                (Path(__file__).resolve().parents[1] / "data" / "curated-status.json").read_text(encoding="utf-8"),
                encoding="utf-8",
            )
            from io import StringIO
            from contextlib import redirect_stdout

            buf = StringIO()
            with redirect_stdout(buf):
                rc = main(["status", "--json", "--data-dir", str(data_dir)], transport=transport)
            self.assertEqual(rc, 0)
            payload = json.loads(buf.getvalue())

            required_keys = {
                "checked_at_utc",
                "checked_at_wib",
                "height",
                "height_source",
                "latest_release",
                "master_commit",
                "hf8_activation_height",
                "sides",
            }
            self.assertEqual(set(payload.keys()), required_keys)
            self.assertEqual(payload["height"], 3937220)
            self.assertEqual(payload["height_source"], EXPLORER_URL)
            self.assertEqual(payload["latest_release"], {"tag": "v2.2.3.609", "date": "2026-11-16", "commit": "2ae520c"})
            self.assertEqual(payload["master_commit"], {"sha": "d49f34a", "date": "2026-11-16"})
            self.assertIsNone(payload["hf8_activation_height"])
            self.assertEqual(tuple(payload["sides"].keys()), SIDE_ORDER)
            self.assertEqual(payload["sides"]["releases"]["status"], "WAITING")
            self.assertEqual(payload["sides"]["activation"]["status"], "UNKNOWN")
            self.assertEqual(payload["sides"]["node_adoption"]["status"], "UNKNOWN")
            self.assertIsNone(payload["sides"]["node_adoption"]["source"])
            self.assertEqual(payload["sides"]["audit"]["status"], "WAITING")
            self.assertEqual(payload["sides"]["thorchain"]["status"], "WAITING")
            for side in payload["sides"].values():
                self.assertEqual(set(side.keys()), {"status", "evidence", "source", "source_date"})

            # Snapshot file created
            wib_day = snapshot_wib_date(payload)
            self.assertTrue((data_dir / "snapshots" / f"{wib_day}.json").exists())

    def test_cli_status_no_save_and_text_output(self) -> None:
        transport = _make_mock_transport()
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp) / "data"
            data_dir.mkdir()
            from io import StringIO
            from contextlib import redirect_stdout

            buf = StringIO()
            with redirect_stdout(buf):
                rc = main(["status", "--no-save", "--data-dir", str(data_dir)], transport=transport)
            self.assertEqual(rc, 0)
            self.assertFalse((data_dir / "snapshots").exists())
            text = buf.getvalue()
            self.assertIn("3,937,220", text)
            self.assertIn("v2.2.3.609", text)
            self.assertIn("Warnings:", text)

    def test_cli_degraded_returns_exit_code_1(self) -> None:
        transport = _make_mock_transport(
            explorer_html=FetchError(EXPLORER_URL, "down"),
            daemon_json=FetchError(DAEMON_RPC_URL, "down"),
        )
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp) / "data"
            data_dir.mkdir()
            from io import StringIO
            from contextlib import redirect_stdout

            buf = StringIO()
            with redirect_stdout(buf):
                rc = main(["status", "--json", "--data-dir", str(data_dir)], transport=transport)
            self.assertEqual(rc, 1)
            payload = json.loads(buf.getvalue())
            self.assertEqual(payload["status"], "DEGRADED")
            self.assertTrue(payload["errors"])

    def test_cli_releases_history_and_report_commands(self) -> None:
        transport = _make_mock_transport()
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp) / "data"
            data_dir.mkdir()
            from io import StringIO
            from contextlib import redirect_stdout

            # releases --json
            buf_rel = StringIO()
            with redirect_stdout(buf_rel):
                rc_rel = main(["releases", "--json", "--relevant-only", "--data-dir", str(data_dir)], transport=transport)
            self.assertEqual(rc_rel, 0)
            rel_data = json.loads(buf_rel.getvalue())
            self.assertTrue(rel_data["releases"])
            self.assertTrue(all(r["mentions_gateway"] or r["mentions_hf8"] for r in rel_data["releases"]))

            # report (auto-fetches live when snapshots dir empty)
            out_html = Path(tmp) / "report.html"
            buf_rep = StringIO()
            with redirect_stdout(buf_rep):
                rc_rep = main(["report", "--output", str(out_html), "--data-dir", str(data_dir)], transport=transport)
            self.assertEqual(rc_rep, 0)
            self.assertTrue(out_html.exists())

            # history --json
            buf_hist = StringIO()
            with redirect_stdout(buf_hist):
                rc_hist = main(["history", "--json", "--data-dir", str(data_dir)], transport=transport)
            self.assertEqual(rc_hist, 0)
            hist_data = json.loads(buf_hist.getvalue())
            self.assertEqual(len(hist_data), 1)
            self.assertEqual(hist_data[0]["height"], 3937220)

    def test_build_honest_warnings_includes_tbd_and_unknown(self) -> None:
        snap = self._sample_snapshot()
        warnings = build_honest_warnings(snap)
        self.assertTrue(any("hf8_activation_height is TBD" in w for w in warnings))
        self.assertTrue(any("node_adoption is UNKNOWN" in w for w in warnings))
        self.assertTrue(any("audit is curated manually" in w for w in warnings))


if __name__ == "__main__":
    unittest.main()
