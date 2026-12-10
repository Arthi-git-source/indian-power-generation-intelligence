# Indian Power Generation & Plant Outage Intelligence

## Dashboard (start here)
A multi-page analytics dashboard built on the project's processed CEA/NPP datasets: **National Overview, Regional Analysis, Outage Analysis, Unit Analysis**, with global filters, cross-chart filtering, sortable/searchable tables, CSV export, a unit profile drawer and dark/light themes. It runs offline (Flask + pandas; charts are built in).

**Windows:** double-click `Start_Dashboard.bat` (see `START_HERE.txt`). Or manually:
```powershell
py -m venv .venv
.venv\Scripts\activate
pip install -r requirements-dashboard.txt
python dashboard\server.py
```
Then open http://127.0.0.1:8050. Source: `dashboard/server.py` (data API) and `dashboard/static/` (UI). The earlier Streamlit page remains at `dashboard/app.py`.

### AI Assistant
A chat section in the dashboard (`#/assistant`). Workflow: question + conversation context -> schema-grounded planner (`dashboard/chatbot/planner.py`) -> pandas calculation on `data/processed/*.csv` (`executor.py`, `data_layer.py`) -> verified result sent to **AI Horde** (`koboldcpp/Qwen3-0.6B`, anonymous key, no OpenAI/no signup) which words a short answer (`llm.py`). The model never calculates: wording whose figures do not match the verified result is discarded, and if AI Horde is down the calculated answer is shown. No key or `.env` is needed (optional `AI_HORDE_*` overrides in `.env.example`). API: `GET /api/chat/status`, `POST /api/chat`.

---

A reproducible analytics project using official CEA national annual generation figures for FY 2024–25. The included dataset is real, sourced and deliberately narrow. It is not represented as a complete plant/outage dataset.

## Quick start (Windows)
```powershell
py -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python src\etl.py
python src\create_report.py
streamlit run dashboard\app.py
pytest -q   (or: python tests\run_tests.py)
```

## Current verified data scope
4 national annual category rows: Thermal, Nuclear, Hydro and Bhutan Import; columns include programme, actual, reported shortfall, achievement and CEA-reported growth. Units are MU (million units). Source: CEA Annual Report 2024–25, Chapter 10, section 10.1.

## Database
Run `sql/schema.sql`, then import `data/processed/generation_clean.csv` using a MySQL client or your preferred loader. `sql/analysis_queries.sql` contains six analytical queries/views. A MySQL server is not bundled.

## Dashboards
`dashboard/app.py` is a working Streamlit dashboard. `powerbi/` contains a Power BI model guide and DAX measures; a PBIX cannot be generated in this Linux execution environment because Power BI Desktop is Windows-only and unavailable here.

## Outages: important boundary
The National Power Portal publishes daily outage reports and station/unit reports. Its XLS downloads are dynamically linked and could not be fetched by this runtime. No outage event rows are fabricated. See `docs/DATA_ACQUISITION.md` and `data/raw/source_register.json` for exact source portals and supported next steps.

## Data quality
The ETL checks required fields, nulls, duplicates, numeric values and non-negative generation. It recomputes programme variance, achievement and category share. The CEA annual report notes that stations below 25 MW are not monitored in this reporting scope.


## Live data and AI upgrade
The project now includes a CEA/NPP report downloader and archive pipeline (`src/live_pipeline.py`), raw worksheet extracts, a live report section in Streamlit, and an optional AI analyst integration. Read `docs/LIVE_SETUP.md` before running it. Important: CEA reports are published daily, not as second-by-second live telemetry. Downloaded workbooks are preserved as raw source data; source-specific parsing and KPI validation remain a required next stage.
