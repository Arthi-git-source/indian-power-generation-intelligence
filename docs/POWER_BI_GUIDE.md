# Power BI implementation guide

Import `data/processed/generation_clean.csv` into Power BI Desktop. Rename table `Generation`. Set `financial_year` and `category` as text; numeric measures as decimal number. Add slicers for financial_year and category.

Suggested visuals: KPI cards (Actual MU, Programme MU, Achievement %), clustered bar (actual vs programme by category), donut (generation mix), variance bar (actual minus programme), detail matrix.

```DAX
Actual Generation (MU) = SUM(Generation[actual_mu])
Programme Generation (MU) = SUM(Generation[program_mu])
Variance (MU) = [Actual Generation (MU)] - [Programme Generation (MU)]
Achievement % = DIVIDE([Actual Generation (MU)], [Programme Generation (MU)])
Generation Share % = DIVIDE([Actual Generation (MU)], CALCULATE([Actual Generation (MU)], ALL(Generation[category])))
Thermal Share % = DIVIDE(CALCULATE([Actual Generation (MU)], Generation[category] = "Thermal"), [Actual Generation (MU)])
```

A `.pbix` is not included: Power BI Desktop is not available in this Linux build runtime.
