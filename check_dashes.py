"""Unicode dash check for this repo (run: python check_dashes.py).

Authored files (.py/.md/.html/.toml/.json/.txt) must contain 0 em dashes
(U+2014) and 0 en dashes (U+2013). Two documented exceptions live in
tests/fixtures/, which are verbatim live payloads and must stay
byte-identical to their sources:
- tests/fixtures/github_releases.json: 1 em dash (hyle-team release
  notes for 2.2.3.603)
- tests/fixtures/zanostats_home.html: 1 en dash (third-party ad copy
  inside ZanoStats HTML)
Generated/ignored runtime files (data/cache/, data/snapshots/) are
excluded; data/report.html is generated and must be 0 dashes.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
EXTS = {".py", ".md", ".html", ".toml", ".json", ".txt"}
EXCLUDED_DIRS = {"data/cache", "data/snapshots"}
EXPECTED_FIXTURE_DASHES = {
    "tests/fixtures/github_releases.json": {"em": 1, "en": 0},
    "tests/fixtures/zanostats_home.html": {"em": 0, "en": 1},
}


def count_dashes(path: Path) -> dict[str, int]:
    text = path.read_text(encoding="utf-8")
    return {"em": text.count("\u2014"), "en": text.count("\u2013")}


def main() -> int:
    authored_bad: dict[str, dict[str, int]] = {}
    fixture_found: dict[str, dict[str, int]] = {}
    for path in sorted(ROOT.rglob("*")):
        if not path.is_file() or path.suffix not in EXTS:
            continue
        rel = path.relative_to(ROOT).as_posix()
        if any(rel.startswith(d + "/") for d in EXCLUDED_DIRS):
            continue
        counts = count_dashes(path)
        if counts["em"] + counts["en"] == 0:
            continue
        if rel.startswith("tests/fixtures/"):
            fixture_found[rel] = counts
        else:
            authored_bad[rel] = counts
    print(f"authored files with dashes: {authored_bad or 'none (0)'}")
    print(f"fixture dashes: {fixture_found or 'none'}")
    if authored_bad:
        print("FAIL: authored files must have 0 em/en dashes.")
        return 1
    if fixture_found != EXPECTED_FIXTURE_DASHES:
        print(f"FAIL: fixture dashes differ from documented exceptions: {EXPECTED_FIXTURE_DASHES}")
        return 1
    print("PASS: authored files 0 dashes; fixture dashes match documented exceptions.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
