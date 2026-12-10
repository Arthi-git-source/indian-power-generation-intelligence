
import csv
import getpass
from pathlib import Path
import mysql.connector

BASE = Path(__file__).resolve().parents[1]
DATA = BASE / "data" / "processed"

FILES = {
    "station_level": DATA / "station_level.csv",
    "unit_level": DATA / "unit_level.csv",
    "outage_events": DATA / "outage_events.csv",
}

DECIMAL_COLUMNS = {
    "monitored_capacity_mw", "today_program_mu", "today_actual_mu",
    "fy_program_mu", "fy_actual_mu", "coal_stock_days",
    "capacity_under_outage_mw", "generation_variance_mu",
    "outage_percentage"
}

TEXT_COLUMNS = {
    "region", "state", "sector", "plant_type", "station",
    "unit", "record_level", "outage_date",
    "expected_sync_date", "remarks"
}

def sql_type(column):
    if column == "report_date":
        return "VARCHAR(20)"
    if column in DECIMAL_COLUMNS:
        return "DECIMAL(18,3)"
    if column in TEXT_COLUMNS:
        return "TEXT"
    return "TEXT"

password = getpass.getpass("Enter MySQL root password: ")

conn = mysql.connector.connect(
    host="localhost",
    user="root",
    password=password,
    database="power_analytics"
)

cursor = conn.cursor()

try:
    for table, filepath in FILES.items():
        if not filepath.exists():
            raise FileNotFoundError(f"Missing dataset: {filepath}")

        with filepath.open("r", encoding="utf-8-sig", newline="") as file:
            reader = csv.DictReader(file)
            columns = reader.fieldnames
            rows = list(reader)

        definitions = ", ".join(
            f"`{col}` {sql_type(col)}"
            for col in columns
        )

        cursor.execute(
            f"CREATE TABLE IF NOT EXISTS `{table}` ({definitions})"
        )

        cursor.execute(f"TRUNCATE TABLE `{table}`")

        placeholders = ", ".join(["%s"] * len(columns))
        column_names = ", ".join(f"`{c}`" for c in columns)

        query = (
            f"INSERT INTO `{table}` ({column_names}) "
            f"VALUES ({placeholders})"
        )

        values = [
            tuple(row[col] if row[col] != "" else None for col in columns)
            for row in rows
        ]

        if values:
            cursor.executemany(query, values)

        conn.commit()
        print(f"{table}: {len(values)} rows loaded successfully")

    print("\nALL DATASETS LOADED SUCCESSFULLY!")

finally:
    cursor.close()
    conn.close()
