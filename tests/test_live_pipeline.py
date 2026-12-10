from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from live_pipeline import REPORTS, ENV_KEYS, SOURCE_PAGE

def test_official_report_catalog_has_generation_and_outages():
    assert "station_generation" in REPORTS
    assert any("Outage" in x for group in REPORTS.values() for x in group)
    assert SOURCE_PAGE.startswith("https://")

def test_manual_url_overrides_cover_each_report():
    assert set(REPORTS) == set(ENV_KEYS)


def test_duplicate_report_url_is_not_downloaded_twice():
    from pathlib import Path
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
    from live_pipeline import _deduplicate_links

    links = {
        "hydro_outage": "https://example.test/hydro.xls",
        "other_outage": "https://example.test/hydro.xls",
        "thermal_nuclear_outage": "https://example.test/thermal.xls",
    }
    unique, duplicates = _deduplicate_links(links)
    assert set(unique) == {"hydro_outage", "thermal_nuclear_outage"}
    assert duplicates == [{
        "report": "other_outage",
        "duplicate_of": "hydro_outage",
        "url": "https://example.test/hydro.xls",
    }]
