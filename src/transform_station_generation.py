
from pathlib import Path
import re
import pandas as pd

SOURCE = Path(
    "data/live_extracts/station_generation/"
    "station_generation_20261209_145054_c95b1da1__sheet_1.csv"
)
OUTPUT = Path("data/processed")
OUTPUT.mkdir(parents=True, exist_ok=True)

REGIONS = {
    "NORTHERN", "WESTERN", "SOUTHERN",
    "EASTERN", "NORTH EASTERN"
}

STATES = {
    "ANDHRA PRADESH", "ARUNACHAL PRADESH", "ASSAM",
    "BIHAR", "CHHATTISGARH", "GOA", "GUJARAT",
    "HARYANA", "HIMACHAL PRADESH", "JHARKHAND",
    "KARNATAKA", "KERALA", "MADHYA PRADESH",
    "MAHARASHTRA", "MANIPUR", "MEGHALAYA",
    "MIZORAM", "NAGALAND", "ODISHA", "PUNJAB",
    "RAJASTHAN", "SIKKIM", "TAMIL NADU",
    "TELANGANA", "TRIPURA", "UTTAR PRADESH",
    "UTTARAKHAND", "WEST BENGAL", "DELHI",
    "JAMMU AND KASHMIR", "LADAKH", "PUDUCHERRY"
}

SUMMARY = {"REGION TOTAL", "STATE TOTAL", "TOTAL"}

def clean_text(value):
    if pd.isna(value):
        return ""
    return re.sub(r"\s+", " ", str(value)).strip()

def number(value):
    value = clean_text(value).replace(",", "")
    if not value or value.lower() in {"nan", "-", "--"}:
        return None
    try:
        return float(value)
    except ValueError:
        return None

def main():
    if not SOURCE.exists():
        raise FileNotFoundError(f"Source file not found: {SOURCE}")

    raw = pd.read_csv(SOURCE, header=None, dtype=str)
    records = []

    region = state = sector = plant_type = station = None
    report_date = "2026-12-07"

    for _, row in raw.iterrows():
        name = clean_text(row.iloc[0]).upper()

        if not name or name.startswith("NOTE:"):
            continue

        if name in REGIONS:
            region = name
            state = sector = plant_type = station = None
            continue

        if name in STATES:
            state = name
            sector = plant_type = station = None
            continue

        if name in SUMMARY:
            continue

        if name == "SECTOR:":
            sector = clean_text(row.iloc[4])
            station = None
            continue

        if name == "TYPE:":
            plant_type = clean_text(row.iloc[4])
            station = None
            continue

        # Unit-level record
        if name == "UNIT":
            unit_number = clean_text(row.iloc[2])
            if not unit_number:
                continue

            records.append({
                "report_date": report_date,
                "region": region,
                "state": state,
                "sector": sector,
                "plant_type": plant_type,
                "station": station,
                "unit": unit_number,
                "record_level": "UNIT",
                "monitored_capacity_mw": number(row.iloc[7]),
                "today_program_mu": number(row.iloc[8]),
                "today_actual_mu": number(row.iloc[9]),
                "fy_program_mu": number(row.iloc[10]),
                "fy_actual_mu": number(row.iloc[11]),
                "coal_stock_days": number(row.iloc[12]),
                "capacity_under_outage_mw": number(row.iloc[13]),
                "outage_date": clean_text(row.iloc[14]) or None,
                "expected_sync_date": clean_text(row.iloc[16]) or None,
                "remarks": clean_text(row.iloc[17]) or None
            })
            continue

        # Station-level record: ignore rows without measurable data
        metrics = [number(row.iloc[i]) for i in range(7, 14)]
        if not any(value is not None for value in metrics):
            continue

        station = name

        records.append({
            "report_date": report_date,
            "region": region,
            "state": state,
            "sector": sector,
            "plant_type": plant_type,
            "station": station,
            "unit": None,
            "record_level": "STATION",
            "monitored_capacity_mw": number(row.iloc[7]),
            "today_program_mu": number(row.iloc[8]),
            "today_actual_mu": number(row.iloc[9]),
            "fy_program_mu": number(row.iloc[10]),
            "fy_actual_mu": number(row.iloc[11]),
            "coal_stock_days": number(row.iloc[12]),
            "capacity_under_outage_mw": number(row.iloc[13]),
            "outage_date": clean_text(row.iloc[14]) or None,
            "expected_sync_date": clean_text(row.iloc[16]) or None,
            "remarks": clean_text(row.iloc[17]) or None
        })

    result = pd.DataFrame(records)

    if result.empty:
        raise ValueError("No station or unit records extracted.")

    result["generation_variance_mu"] = (
        result["today_actual_mu"] - result["today_program_mu"]
    )

    result["outage_percentage"] = (
        result["capacity_under_outage_mw"]
        / result["monitored_capacity_mw"].replace(0, pd.NA)
    ) * 100

    result.to_csv(
        OUTPUT / "station_generation_clean.csv",
        index=False
    )

    print("TRANSFORMATION COMPLETE")
    print("Rows:", len(result))
    print("Columns:", len(result.columns))
    print("\nRecord levels:")
    print(result["record_level"].value_counts())
    print("\nMissing station names:", result["station"].isna().sum())
    print("\nOutput: data/processed/station_generation_clean.csv")

if __name__ == "__main__":
    main()
