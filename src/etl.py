from pathlib import Path
import pandas as pd
ROOT=Path(__file__).resolve().parents[1]
RAW=ROOT/"data/raw/cea_generation_2024_25.csv"
OUT=ROOT/"data/processed/generation_clean.csv"
REQUIRED={"financial_year","category","program_mu","actual_mu","shortfall_mu","pct_of_program","growth_pct"}
def run():
    df=pd.read_csv(RAW)
    missing=REQUIRED-set(df.columns)
    if missing: raise ValueError(f"Missing columns: {sorted(missing)}")
    if df[list(REQUIRED)].isna().any().any(): raise ValueError("Nulls found in required fields")
    if df.duplicated(["financial_year","category"]).any(): raise ValueError("Duplicate year/category rows")
    numeric=["program_mu","actual_mu","shortfall_mu","pct_of_program","growth_pct"]
    for c in numeric: df[c]=pd.to_numeric(df[c],errors="raise")
    if (df[["program_mu","actual_mu"]]<0).any().any(): raise ValueError("Generation cannot be negative")
    df["variance_mu"]=df.actual_mu-df.program_mu
    df["achievement_pct"]=df.actual_mu.div(df.program_mu).mul(100).round(2)
    df["generation_share_pct"]=df.actual_mu.div(df.actual_mu.sum()).mul(100).round(2)
    OUT.parent.mkdir(parents=True,exist_ok=True); df.to_csv(OUT,index=False)
    return df
if __name__=="__main__":
    d=run(); print(f"ETL complete: {len(d)} rows -> {OUT}")
