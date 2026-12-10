# Project status (updated)

## Implemented in this package
- Audited FY 2024–25 national annual generation baseline (four categories).
- Python annual-data validation and analytical metrics.
- MySQL schema and SQL analysis query pack.
- Streamlit dashboard with separate annual baseline and live-report section.
- CEA/NPP live report discovery/download/archive pipeline for station/unit generation and outage report families.
- SHA-256 source file hashes, timestamped update log, raw worksheet CSV extracts, and visible source provenance.
- Data-grounded AI Assistant: Python/pandas calculates every figure; AI Horde (free, anonymous) words the result. No API key required.
- Windows Task Scheduler instructions and tests.

## Not yet complete / do not overclaim
- Live downloads have not been executed from this build environment because outbound DNS/network access is unavailable.
- CEA Excel report links may change; the downloader supports exact official URL overrides.
- Raw sheet extracts are not yet normalized into validated station/day/unit/outage fact tables.
- Outage KPIs, capacity factor and forced outage rate must wait for source-specific mapping and validation.
- AI is not yet grounded on parsed plant-level records until that mapping stage is complete.
- A Power BI PBIX cannot be authored/tested in this Linux environment; follow the guide after the normalized model exists.
