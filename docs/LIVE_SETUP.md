# Live data + AI setup

## What is live, and what is not

The CEA National Power Portal publishes daily generation and outage workbooks. This project checks the official published-reports page, downloads the available Excel workbooks, archives the originals, hashes them, and exports each worksheet as a **raw extract**. It does not pretend that an Excel download is already a clean analytical fact table. Header rows and units vary across reports and must be mapped and validated before calculating plant KPIs.

Official source: https://npp.gov.in/publishedReports (also linked from https://cea.nic.in/reports/external/daily-generation?lang=en).

Report families targeted:
- Region/state/sector/station/unit-wise daily generation
- Daily hydro outage
- Daily coal/lignite/nuclear outage
- Daily outage for other technologies

## Run on Windows

1. Install Python 3.11 or newer.
2. Open Command Prompt in this project folder.
3. Create and activate an environment:

```bat
py -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
```

4. Run one live check:

```bat
python src\live_pipeline.py
```

5. Start dashboard:

```bat
streamlit run dashboard\app.py
```

6. The AI helper uses AI Horde (free, anonymous). No key or signup is needed; see `.env.example` for optional `AI_HORDE_*` overrides.

## Automatic daily refresh (Windows Task Scheduler)

Create a Basic Task → Daily → choose a time. Action: Start a program.
- Program: full path to `.venv\Scripts\python.exe`
- Arguments: `src\live_pipeline.py`
- Start in: project root folder

For a server deployment, use cron/GitHub Actions or a managed scheduler. The dashboard refresh button is a manual trigger; Task Scheduler performs unattended downloads.

## Optional direct Excel URLs

If the CEA website changes its HTML or report links are rendered dynamically, set one or more environment variables to the exact official Excel download URLs:

- `CEA_STATION_GENERATION_XLS_URL`
- `CEA_HYDRO_OUTAGE_XLS_URL`
- `CEA_THERMAL_NUCLEAR_OUTAGE_XLS_URL`
- `CEA_OTHER_OUTAGE_XLS_URL`

The downloader validates that the response resembles an Excel workbook and that its title rows match the report label (a workbook of the wrong report type is rejected and logged, not archived). Failed downloads are recorded; no synthetic fallback is generated.

## AI connection

The AI helper uses AI Horde (`koboldcpp/Qwen3-0.6B`, anonymous key `0000000000`) - no OpenAI account or key. In the Flask dashboard (`dashboard/server.py`) the AI Assistant calculates every figure from the processed CSVs with pandas first and uses AI Horde only to word the verified result. The Streamlit helper (`src/ai_assistant.py`) sends only the annual snapshot and refresh metadata. Neither executes generated SQL or writes to the database.

## Current limitations / honest status

- CEA report publication is daily, not second-by-second telemetry. Dashboard refresh frequency cannot exceed source publication frequency.
- Live downloads require internet access from the machine running the pipeline.
- Raw worksheet exports are not yet a validated station/day fact table. Do not calculate forced outage rate, plant availability, or capacity factor until capacity, outage duration, unit status, and reporting period fields are mapped and validated.
- The existing annual FY 2024–25 dataset remains a separate baseline, not a live dataset.
- MySQL loading and Power BI service refresh are separate deployment steps; see the SQL and Power BI guides.
