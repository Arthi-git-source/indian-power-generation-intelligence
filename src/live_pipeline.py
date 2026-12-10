"""Fetch official CEA/NPP Excel reports, archive them, and expose auditable snapshots.

No synthetic rows are created. Raw workbooks are preserved; extracted CSVs are
labelled as raw sheet extracts until a source-specific parser is validated.
"""
from __future__ import annotations
import hashlib, json, os, re, sys
from importlib import import_module
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urljoin
import pandas as pd
import requests
try:
    BeautifulSoup = import_module("bs4").BeautifulSoup
except ImportError as exc:
    raise ImportError(
        "Missing dependency 'beautifulsoup4'. Install it with "
        "'python -m pip install beautifulsoup4'."
    ) from exc

ROOT = Path(__file__).resolve().parents[1]
SOURCE_PAGE = "https://npp.gov.in/publishedReports"
RAW_DIR = ROOT / "data" / "live_raw"
EXTRACT_DIR = ROOT / "data" / "live_extracts"
LOG = ROOT / "data" / "update_log.csv"
REPORTS = {
    "station_generation": ["02 Region Wise, State Wise, Sector Wise, Type Wise, Station Wise, Unit Wise Generation Report"],
    "hydro_outage": ["07 Daily Outage Report (Hydro Units)"],
    "thermal_nuclear_outage": ["10 Daily Outage Report (Coal,Lignite and Nuclear)"],
    "other_outage": ["10A Daily Outage Report (Other than Coal,Lignite and Nuclear)"],
}
ENV_KEYS = {
    "station_generation": "CEA_STATION_GENERATION_XLS_URL",
    "hydro_outage": "CEA_HYDRO_OUTAGE_XLS_URL",
    "thermal_nuclear_outage": "CEA_THERMAL_NUCLEAR_OUTAGE_XLS_URL",
    "other_outage": "CEA_OTHER_OUTAGE_XLS_URL",
}

def _normalise_text(value: str) -> str:
    return re.sub(r"\s+", " ", value or "").strip().lower()


def _discover_links(session: requests.Session) -> dict[str, str]:
    """Find Excel links associated with report titles on the NPP page.

    The portal places report labels and PDF/XLS links in sibling elements.
    Search progressively larger ancestors and normalize whitespace before
    matching. URL suffix checks avoid fragile, over-escaped regular expressions.
    """
    response = session.get(SOURCE_PAGE, timeout=45)
    response.raise_for_status()
    soup = BeautifulSoup(response.text, "html.parser")
    found: dict[str, str] = {}

    def excel_anchors(container):
        matches = []
        for anchor in container.find_all("a", href=True):
            href = urljoin(response.url, anchor["href"])
            clean_path = href.split("?", 1)[0].split("#", 1)[0]
            if Path(clean_path).suffix.lower() in {".xls", ".xlsx"}:
                matches.append((anchor, href))
        return matches

    for key, labels in REPORTS.items():
        for label in labels:
            wanted = _normalise_text(label)
            # Find the smallest element whose combined text contains the
            # complete label. This also handles labels split by <br>/<span>
            # elements in the portal markup.
            title_nodes = [
                element for element in soup.find_all(True)
                if wanted in _normalise_text(element.get_text(" ", strip=True))
            ]
            title_nodes.sort(key=lambda element: len(element.get_text(" ", strip=True)))
            for title_node in title_nodes:
                container = title_node
                for _ in range(12):
                    if container is None:
                        break
                    candidates = excel_anchors(container)
                    if candidates:
                        # Prefer an anchor explicitly labelled XLS/Excel.
                        chosen = next(
                            (href for anchor, href in candidates
                             if "xls" in _normalise_text(anchor.get_text(" ", strip=True))
                             or "excel" in _normalise_text(anchor.get_text(" ", strip=True))),
                            candidates[0][1],
                        )
                        found[key] = chosen
                        break
                    container = container.parent
                if key in found:
                    break

    # Explicit overrides remain available for portal changes or manual validation.
    for key, env_key in ENV_KEYS.items():
        override = os.getenv(env_key)
        if override:
            found[key] = override

    return found

def _deduplicate_links(links: dict[str, str]) -> tuple[dict[str, str], list[dict[str, str]]]:
    """Keep the first URL and fail closed when multiple report labels resolve to it."""
    unique: dict[str, str] = {}
    owner_by_url: dict[str, str] = {}
    duplicates: list[dict[str, str]] = []
    for report, url in links.items():
        owner = owner_by_url.get(url)
        if owner:
            duplicates.append({"report": report, "duplicate_of": owner, "url": url})
            continue
        unique[report] = url
        owner_by_url[url] = report
    return unique, duplicates

def _extract_workbook(path: Path, report_key: str, fetched_at: str) -> list[dict]:
    outputs = []
    xls = pd.ExcelFile(path)
    for idx, sheet in enumerate(xls.sheet_names):
        frame = pd.read_excel(path, sheet_name=sheet, header=None, dtype=object)
        out = EXTRACT_DIR / report_key / f"{path.stem}__sheet_{idx+1}.csv"
        out.parent.mkdir(parents=True, exist_ok=True)
        frame.to_csv(out, index=False, header=False)
        outputs.append({"sheet": sheet, "rows": len(frame), "columns": len(frame.columns), "csv": str(out.relative_to(ROOT)), "status": "raw_extract_unmapped"})
    return outputs

def run(force: bool = False) -> dict:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    EXTRACT_DIR.mkdir(parents=True, exist_ok=True)
    session = requests.Session(); session.headers.update({"User-Agent": "IndiaPowerGenerationIntelligence/1.0 (research project)"})
    discovered_links = _discover_links(session)
    links, duplicate_links = _deduplicate_links(discovered_links)
    if not links:
        raise RuntimeError("Could not discover CEA Excel links. Check network access or set the CEA_*_XLS_URL environment variables. No data was fabricated.")
    timestamp = datetime.now(timezone.utc).isoformat()
    records=[]
    errors = [{"report": item["report"], "url": item["url"],
               "error": "Duplicate report URL; already assigned to " + item["duplicate_of"] + ". Skipped to prevent mislabelled duplicate data."}
              for item in duplicate_links]
    seen_digests: dict[str, str] = {}
    for key, url in links.items():
        try:
            r=session.get(url, timeout=90); r.raise_for_status()
            content=r.content
            if len(content)<1000 or not (content[:2]==b'PK' or content[:8].startswith(b'\xd0\xcf\x11\xe0')):
                raise ValueError("Response did not look like an Excel workbook; report link may have changed")
            digest=hashlib.sha256(content).hexdigest()
            previous_report = seen_digests.get(digest)
            if previous_report:
                raise ValueError("Workbook content duplicates report '" + previous_report + "' (SHA-256 " + digest + "); skipped rather than archived under a different label.")
            seen_digests[digest] = key
            suffix='.xlsx' if content[:2]==b'PK' else '.xls'
            dest=RAW_DIR/f"{key}_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{digest[:8]}{suffix}"
            # Avoid duplicate downloads with identical content.
            existing=list(RAW_DIR.glob(f"{key}_*_{digest[:8]}.*"))
            if existing and not force:
                dest=existing[0]; status="unchanged"
                extracts=[]
            else:
                dest.write_bytes(content); status="downloaded"
                extracts=_extract_workbook(dest,key,timestamp)
            records.append({"report":key,"status":status,"source_url":url,"downloaded_at_utc":timestamp,"sha256":digest,"file":str(dest.relative_to(ROOT)),"sheets":extracts})
        except Exception as e:
            errors.append({"report":key,"url":url,"error":str(e)})
    history=[]
    if LOG.exists():
        try: history=pd.read_csv(LOG).to_dict('records')
        except Exception: history=[]
    for rec in records:
        history.append({"report":rec['report'],"status":rec['status'],"downloaded_at_utc":rec['downloaded_at_utc'],"sha256":rec['sha256'],"file":rec['file']})
    pd.DataFrame(history).to_csv(LOG,index=False)
    missing_reports = sorted(set(REPORTS) - set(links))
    result={"source_page":SOURCE_PAGE,"checked_at_utc":timestamp,"reports":records,"missing_reports":missing_reports,"duplicate_links":duplicate_links,"errors":errors,"note":"CSV files are raw sheet extracts; source-specific header mapping and metric validation must be completed before treating them as analytical facts. Missing report links are reported separately and do not stop available reports from downloading."}
    (ROOT/'data'/'latest_update.json').write_text(json.dumps(result,indent=2))
    return result

if __name__=='__main__':
    import argparse
    ap=argparse.ArgumentParser(); ap.add_argument('--force',action='store_true'); args=ap.parse_args()
    print(json.dumps(run(force=args.force),indent=2))
