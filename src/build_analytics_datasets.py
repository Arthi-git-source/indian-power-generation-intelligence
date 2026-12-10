
from pathlib import Path
import pandas as pd

source = Path("data/processed/station_generation_clean.csv")
output = Path("data/processed")
output.mkdir(exist_ok=True)

df = pd.read_csv(source)

# Keep station and unit data separate
stations = df[df["record_level"] == "STATION"].copy()
units = df[df["record_level"] == "UNIT"].copy()

# Outage investigation dataset: preserve source record level
outages = df[
    df["capacity_under_outage_mw"].fillna(0) > 0
].copy()

# Add useful analytical indicators
for data in (stations, units, outages):
    data["generation_variance_mu"] = (
        data["today_actual_mu"] - data["today_program_mu"]
    )
    data["outage_percentage"] = (
        data["capacity_under_outage_mw"]
        / data["monitored_capacity_mw"].replace(0, pd.NA)
    ) * 100

stations.to_csv(output / "station_level.csv", index=False)
units.to_csv(output / "unit_level.csv", index=False)
outages.to_csv(output / "outage_events.csv", index=False)

print("ANALYTICS DATASETS CREATED")
print("Station records:", len(stations))
print("Unit records:", len(units))
print("Outage records:", len(outages))
print("Files saved in:", output)
