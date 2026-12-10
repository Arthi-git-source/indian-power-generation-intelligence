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


def _workbook_bytes(title_rows):
    """Build a small in-memory .xlsx whose first rows carry the given title text."""
    import io
    import openpyxl
    wb = openpyxl.Workbook()
    ws = wb.active
    for row in title_rows:
        ws.append([row])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_overview_workbook_is_rejected_under_outage_labels():
    import pytest
    from live_pipeline import _validate_content
    overview = _workbook_bytes(["CENTRAL ELECTRICITY AUTHORITY",
                                "All India / Regionwise Power Generation Overview 07-Dec-2026", "Sub-Report-1"])
    for label in ("hydro_outage", "other_outage", "thermal_nuclear_outage", "station_generation"):
        with pytest.raises(ValueError):
            _validate_content(overview, label)


def test_matching_workbooks_are_accepted_and_cross_labels_rejected():
    import pytest
    from live_pipeline import _validate_content
    thermal = _workbook_bytes(["DAILY MAINTENANCE REPORT (COAL, LIGNITE AND NUCLEAR)  07-12-2026"])
    station = _workbook_bytes(["REGION WISE, STATE WISE, STATION WISE, UNIT WISE GENERATION REPORT FOR 07/12/2026"])
    _validate_content(thermal, "thermal_nuclear_outage")
    _validate_content(station, "station_generation")
    with pytest.raises(ValueError):
        _validate_content(thermal, "hydro_outage")  # report 10 must not be filed as another report
    with pytest.raises(ValueError):
        _validate_content(station, "thermal_nuclear_outage")



def test_unverified_outage_reports_fail_closed_even_with_generic_titles():
    import pytest
    from live_pipeline import _validate_content
    generic_maintenance = _workbook_bytes([
        "DAILY MAINTENANCE REPORT",
        "OUTAGE REPORT",
        "07-12-2026",
    ])
    for label in ("hydro_outage", "other_outage"):
        with pytest.raises(ValueError, match="No verified workbook signature"):
            _validate_content(generic_maintenance, label)


def test_unverified_outage_labels_are_not_accepted_by_cross_matching():
    import pytest
    from live_pipeline import _validate_content
    thermal = _workbook_bytes([
        "DAILY MAINTENANCE REPORT (COAL, LIGNITE AND NUCLEAR) 07-12-2026"
    ])
    for label in ("hydro_outage", "other_outage"):
        with pytest.raises(ValueError):
            _validate_content(thermal, label)
