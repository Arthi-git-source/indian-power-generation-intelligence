# Project status (repository snapshot)

## Implemented
- CEA FY 2024-25 national annual generation baseline and validation ETL.
- Mapped CEA/NPP daily station and unit generation snapshot dated 2026-12-07.
- Derived outage-analysis subset with station/unit grain caveats documented.
- CEA/NPP workbook downloader with duplicate URL and SHA-256 content rejection.
- Raw workbook archive, source register, retrieval log and latest update metadata.
- Flask dashboard and data-grounded AI Assistant.
- Visible AI Horde privacy notice in chat and detailed data-handling notice.
- Pinned direct Python dependencies and GitHub Actions dependency-audit step.
- GitHub Actions refresh job scoped to contents write permission.

## Known limitations
- NPP report 10A currently resolves to the same URL and identical workbook content as report 07. The duplicate-labelled file was removed; a separate other-technology outage workbook is not available in this snapshot.
- `data/live_extracts` are raw unmapped worksheet dumps, not normalized analytical facts.
- `outage_events.csv` is a derived subset from mapped station/unit daily data, not a direct extraction of the dedicated outage workbook.
- Do not infer outage duration, forced outage rate, availability or capacity factor until source-specific semantics and validation are implemented.
- AI Horde is a third-party service; see `docs/AI_PRIVACY.md`.

## Validation
Run `python -m pytest -q`, `python -m pip install pip-audit && pip-audit --strict`, and inspect `docs/DATA_VALIDATION.md` before refreshing or extending processed datasets. Vulnerability results must be read from the actual workflow run; no clean scan is claimed until it completes.
