"""Repository-level checks that archived source workbooks are unique, correctly labelled and traceable."""
import csv
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from live_pipeline import _validate_content  # noqa: E402


def _sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_no_duplicate_raw_workbooks_or_extracts():
    for pattern in ("data/live_raw/*", "data/live_extracts/**/*.csv"):
        seen = {}
        for f in sorted(ROOT.glob(pattern)):
            if f.is_file():
                digest = _sha(f)
                assert digest not in seen, f"{f.name} duplicates {seen[digest]}"
                seen[digest] = f.name


def test_latest_update_records_match_files_and_hashes():
    update = json.loads((ROOT / "data/latest_update.json").read_text(encoding="utf-8"))
    for rec in update["reports"]:
        raw = ROOT / rec["file"]
        assert raw.exists(), rec["file"]
        assert _sha(raw) == rec["sha256"], f"hash mismatch for {rec['file']}"
        assert raw.name.startswith(rec["report"] + "_"), f"file label does not match report {rec['report']}"
        for sheet in rec["sheets"]:
            assert (ROOT / sheet["csv"]).exists(), sheet["csv"]


def test_archived_workbooks_match_their_label():
    for f in (ROOT / "data/live_raw").glob("*.xls*"):
        m = re.fullmatch(r"(.+)_\d{8}_\d{6}_[0-9a-f]{8}\.xlsx?", f.name)
        assert m, f"unexpected archive filename {f.name}"
        label = m.group(1)
        if label == "generation_overview":
            from live_pipeline import _header_text
            assert "power generation overview" in _header_text(f.read_bytes())
        else:
            _validate_content(f.read_bytes(), label)


def test_source_register_paths_exist_and_cover_raw_archive():
    register = json.loads((ROOT / "data/raw/source_register.json").read_text(encoding="utf-8"))
    listed = {p for entry in register for p in entry.get("repository_files", [])}
    for p in listed:
        assert (ROOT / p).exists(), f"source register points to missing file {p}"
    for f in (ROOT / "data/live_raw").glob("*.xls*"):
        assert f.relative_to(ROOT).as_posix() in listed, f"{f.name} is not in the source register"


def test_update_log_files_exist_and_hashes_match():
    with (ROOT / "data/update_log.csv").open(newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            if row["file"]:
                path = ROOT / row["file"]
                assert path.exists(), row["file"]
                assert _sha(path) == row["sha256"], f"log hash mismatch for {row['file']}"
