-- 1. Category performance against programme
SELECT * FROM vw_category_performance ORDER BY actual_mu DESC;
-- 2. Generation mix by category
SELECT * FROM vw_generation_mix ORDER BY generation_share_pct DESC;
-- 3. Programme shortfall / excess
SELECT category_name,program_mu,actual_mu,variance_mu,achievement_pct FROM vw_program_shortfall ORDER BY variance_mu;
-- 4. Categories exceeding planned generation
SELECT category_name,variance_mu FROM vw_category_performance WHERE variance_mu>0;
-- 5. Rank categories by actual generation
SELECT category_name,actual_mu,DENSE_RANK() OVER(ORDER BY actual_mu DESC) AS generation_rank FROM vw_category_performance;
-- 6. Annual totals (expand as more years are ingested)
SELECT financial_year,SUM(program_mu) program_mu,SUM(actual_mu) actual_mu,ROUND(SUM(actual_mu)/SUM(program_mu)*100,2) achievement_pct FROM fact_generation_annual GROUP BY financial_year;
