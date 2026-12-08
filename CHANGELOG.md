# Changelog

All notable changes to this project will be documented in this file.

## [0.1.0] - 2026-12-08

### Added
- Live data spike verification documented in `SPIKE-RESULT.md` (verdict: `GO-CONDITIONAL`).
- Stdlib-only Python 3.10+ package `gateway_hf8_tracker` (`cli.py`, `fetch.py`, `status.py`, `report.py`).
- CLI subcommands `status`, `releases`, `history`, and `report` with JSON and human-readable text modes.
- Explorer SSR (`__NEXT_DATA__` + DOM regex) height parser with Public Mainnet Daemon RPC (`http://37.27.100.59:10500/json_rpc`, `getinfo`) fallback.
- Local TTL cache for GitHub Releases & Commits API (`data/cache/`, ignored by git) with `--refresh` flag.
- Curated status file `data/curated-status.json` for `audit`, `thorchain`, `hf8_activation_height`, and `node_adoption`.
- Daily WIB snapshot storage (`data/snapshots/YYYY-MM-DD.json`) with same-day overwrite.
- Self-contained static HTML report generator (`data/report.html`) usable offline via `file://`.
- 43 offline unit tests in `tests/test_tracker.py` against live-captured fixtures in `tests/fixtures/`.

### Changed from Initial Brief
- Replaced ZanoStats as height fallback with Zano's official Public Mainnet Daemon RPC (`37.27.100.59:10500/json_rpc`), because ZanoStats does not publish current block height.
- Anchored `releases` readiness evaluation to post-`v2.2.3.609` / post-`d49f34a` changes so the HF7 rollback baseline release does not trigger a false `READY` state.
