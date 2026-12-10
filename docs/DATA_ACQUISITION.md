# Data acquisition and scope

## Acquired dataset
`data/raw/cea_generation_2024_25.csv` is transcribed from CEA Annual Report 2024–25, Chapter 10, §10.1 (Power Generation during 2024–25). The source table reports programme MU, actual MU, shortfall/excess MU, percent of programme and year-on-year growth for Thermal, Nuclear, Hydro, Bhutan Import and grand total. The CSV retains the four component categories; grand total is recomputed to avoid double-counting.

## Additional official sources identified
- NPP published reports: https://www.npp.gov.in/publishedReports — daily unit generation, daily outage reports for hydro and coal/lignite/nuclear, and monthly station-level reports.
- CEA daily generation page: https://cea.nic.in/reports/external/daily-generation?lang=en
- OGD India catalog: https://data.gov.in/catalog/power-generation — monthly station-wise generation resources.

## Retrieval constraint
This build runtime had no outbound DNS/network access. The CEA PDF facts were available through the web research index, but dynamic XLS files could not be downloaded as raw binary. Thus only the official annual table is bundled as raw data. The portal's report types and scope were verified from the published reports page.

## Refresh workflow
1. Open NPP published reports and download the desired daily/monthly XLS report.
2. Save the original file under `data/raw/` without changing its name.
3. Record report name, as-of date, units, retrieval date and URL in `source_register.json`.
4. Map the workbook's native column labels into a separate normalized CSV; retain original data and document any mapping.
5. Extend the ETL only after inspecting workbook sheets/headers. Do not infer outage start/end or outage reason from generation shortfalls.

## Coverage exclusions
No region/state/plant/unit analysis, fuel subtype analysis, forced outage rate, outage duration, capacity factor or plant availability is asserted from the four-row annual table.

## Current repository snapshot

The repository includes mapped daily station/unit generation data dated 2026-12-07 in `data/processed/station_level.csv` and `data/processed/unit_level.csv`. `data/processed/outage_events.csv` is a derived outage-analysis subset, not a direct extract of the separate daily outage workbook. Raw workbook sheet exports remain unmapped. The NPP page resolved reports 07 and 10A to the same URL and SHA-256, and that workbook is the Power Generation Overview (Sub-Report-1), archived as `generation_overview`. No hydro or other-technology outage workbook is available in this snapshot. See `docs/DATA_VALIDATION.md`.
