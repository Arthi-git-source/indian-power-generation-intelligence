# Project status (repository snapshot)

## Implemented
- CEA FY 2024-25 national annual generation baseline and validation ETL.
- Mapped CEA/NPP daily station and unit generation snapshot dated 2026-12-07.
- Derived outage-analysis subset with station/unit grain caveats documented.
- CEA/NPP workbook downloader with duplicate URL and SHA-256 content rejection, plus a title-row content check that rejects a workbook filed under the wrong report label.
- Raw workbook archive, source register, retrieval log and latest update metadata.
- Flask dashboard and data-grounded AI Assistant.
- Visible AI Horde privacy notice in chat and detailed data-handling notice.
- Pinned direct Python dependencies and GitHub Actions dependency-audit step.
- GitHub Actions refresh job scoped to contents write permission.

## Known limitations
- The NPP links for report 07 (hydro outage) and 10A (other-technology outage) currently resolve to the Power Generation Overview workbook (Sub-Report-1). It is archived as `generation_overview`; neither the hydro nor the other-technology outage workbook is available in this snapshot. Their portal link discovery in `_discover_links` still needs to be fixed against the live page, or `CEA_HYDRO_OUTAGE_XLS_URL` / `CEA_OTHER_OUTAGE_XLS_URL` set manually.
- `data/live_extracts` are raw unmapped worksheet dumps, not normalized analytical facts.
- `outage_events.csv` is a derived subset from mapped station/unit daily data, not a direct extraction of the dedicated outage workbook.
- Do not infer outage duration, forced outage rate, availability or capacity factor until source-specific semantics and validation are implemented.
- AI Horde is a third-party service; see `docs/AI_PRIVACY.md`.

## Validation
Run `python -m pytest -q`, `python -m pip install pip-audit && pip-audit --strict`, and inspect `docs/DATA_VALIDATION.md` before refreshing or extending processed datasets. Vulnerability results must be read from the actual workflow run; no clean scan is claimed until it completes.
