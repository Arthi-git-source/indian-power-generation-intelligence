from pathlib import Path
import pandas as pd
ROOT=Path(__file__).resolve().parents[1]
def load():
 p=ROOT/"data/processed/generation_clean.csv"
 if not p.exists():
  from etl import run; return run()
 return pd.read_csv(p)
def metrics(df=None):
 d=df if df is not None else load()
 total=d.actual_mu.sum(); planned=d.program_mu.sum()
 return {"actual_mu":round(total,2),"program_mu":round(planned,2),"achievement_pct":round(total/planned*100,2),"variance_mu":round(total-planned,2),"leading_category":d.loc[d.actual_mu.idxmax(),"category"],"thermal_share_pct":round(d.loc[d.category.eq("Thermal"),"actual_mu"].sum()/total*100,2)}
if __name__=="__main__": print(metrics())
