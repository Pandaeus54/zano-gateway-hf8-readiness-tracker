# Zano Gateway Address & HF8 Readiness Tracker

Read-only Python (stdlib-only) CLI and static HTML report that tracks Zano's readiness for **Gateway Addresses** (`gwZ...` / `gwiZ...`) to return via **Hard Fork 8 (HF8)** after they were disabled in HF7 (September 2026).

No wallet, no seed, no private keys, no API keys, and zero external dependencies. Anything unpublished or unobservable is reported honestly as `UNKNOWN` or `null` (`TBD`).

## Five Tracked Sides

| Side | What It Tracks | Source Type |
|---|---|---|
| `releases` | Latest `hyle-team/zano` GitHub release and `master` commits for Gateway/HF8 reactivation after baseline `v2.2.3.609` | Live (GitHub REST API, cached locally) |
| `activation` | Current tip height vs announced HF8 activation height (and on-chain `is_hardfok_active` flags) | Live height + curated HF8 height |
| `node_adoption` | Public network-wide node-version adoption (`UNKNOWN` with `source: null` until a public source exists) | Curated / public feed if available |
| `audit` | Published independent audit status for the Gateway reimplementation | Curated (`data/curated-status.json`) |
| `thorchain` | THORChain integration gating status from public Zano & THORChain announcements | Curated (`data/curated-status.json`) |

If a required live source fails (GitHub API fails, or both Explorer and Public Daemon RPC fail), the tool fails honestly with `STATUS: DEGRADED` and exit code `1`.

## Requirements & Installation

- Python **3.10+** (standard library only; no third-party packages required)

Run directly from the repository without installing:

```bash
# Linux / macOS
PYTHONPATH=src python3 -m gateway_hf8_tracker status

# Windows PowerShell
$env:PYTHONPATH="src"; python -m gateway_hf8_tracker status
```

Or install in editable mode (if `setuptools` is available):

```bash
pip install -e .
gateway-hf8 status
```

## CLI Commands

- `gateway-hf8 status` (`--json`, `--no-save`, `--refresh`, `--data-dir PATH`)
  Fetches live readiness across all five sides and saves one daily snapshot to `data/snapshots/YYYY-MM-DD.json` (WIB date; same-day runs overwrite that day's file).
- `gateway-hf8 releases` (`--limit N`, `--relevant-only`, `--json`, `--refresh`)
  Lists recent `hyle-team/zano` releases and `master` commits with `gateway`, `hf8`, and `hf7-rollback` tags.
- `gateway-hf8 history` (`--limit N`, `--json`, `--data-dir PATH`)
  Displays stored daily snapshots chronologically.
- `gateway-hf8 report` (`--output PATH`, `--live`, `--refresh`, `--data-dir PATH`)
  Generates a self-contained static HTML report (`data/report.html` by default) that opens directly via `file://` without a web server or network calls.

## Sample Live Output (2026-12-08 15:58 WIB)

```json
{
  "checked_at_utc": "2026-12-08T08:58:32Z",
  "checked_at_wib": "2026-12-08 15:58 WIB",
  "height": 3937233,
  "height_source": "https://explorer.zano.org",
  "latest_release": {
    "tag": "v2.2.3.609",
    "date": "2026-11-16",
    "commit": "2ae520c"
  },
  "master_commit": {
    "sha": "d49f34a",
    "date": "2026-11-16"
  },
  "hf8_activation_height": null,
  "sides": {
    "releases": {
      "status": "WAITING",
      "evidence": "No release after v2.2.3.609 (2026-11-16); HF7 rollback remains active with HF8 marked upcoming",
      "source": "https://github.com/hyle-team/zano/releases",
      "source_date": "2026-12-08"
    },
    "activation": {
      "status": "UNKNOWN",
      "evidence": "HF8 height not published yet",
      "source": "https://blog.zano.org/zanos-path-forward-our-priorities-for-the-months-ahead/",
      "source_date": "2026-12-08"
    },
    "node_adoption": {
      "status": "UNKNOWN",
      "evidence": "No public node-version source found",
      "source": null,
      "source_date": "2026-12-08"
    },
    "audit": {
      "status": "WAITING",
      "evidence": "No published Gateway audit report yet; HF7 supply audits passed, full Gateway audit estimated Q1 2027",
      "source": "https://blog.zano.org/zanos-path-forward-our-priorities-for-the-months-ahead/",
      "source_date": "2026-12-08"
    },
    "thorchain": {
      "status": "WAITING",
      "evidence": "THORChain integration committed but gated on Gateway Address return after independent audit",
      "source": "https://blog.thorchain.org/zanos-recovery-plan-and-the-road-to-thorchain",
      "source_date": "2026-12-08"
    }
  }
}
```

## Offline Tests

Run all unit tests without network access:

```bash
python -m unittest discover -s tests -v
```

## License

MIT License (`SPDX-License-Identifier: MIT`). See [LICENSE](LICENSE).
