import sys
from pathlib import Path
import pandas as pd
import pytest
ROOT=Path(__file__).resolve().parents[1]; sys.path.insert(0,str(ROOT/"src"))
from etl import run
from analysis import metrics
def test_etl_shape_and_no_duplicates():
 d=run(); assert len(d)==4; assert not d.duplicated(["financial_year","category"]).any()
def test_reported_aggregate():
 d=run(); m=metrics(d); assert round(m["actual_mu"],2)==1574689.01; assert m["leading_category"]=="Thermal"
def test_achievement_is_recomputed():
 d=run(); thermal=d[d.category.eq("Thermal")].iloc[0]; assert round(thermal.achievement_pct,2)==94.39
