USE power_intelligence;
INSERT INTO dim_category(category_name) VALUES
('Thermal'),('Nuclear'),('Hydro'),('Bhutan Import')
ON DUPLICATE KEY UPDATE category_name=VALUES(category_name);
INSERT INTO fact_generation_annual
(financial_year,category_id,program_mu,actual_mu,reported_shortfall_mu,achievement_pct,growth_pct,source_name)
SELECT '2024-25',category_id,1444943.00,1363890.00,-81053.20,94.39,2.81,'CEA Annual Report 2024-25, Chapter 10, §10.1'
FROM dim_category WHERE category_name='Thermal'
ON DUPLICATE KEY UPDATE program_mu=VALUES(program_mu),actual_mu=VALUES(actual_mu);
INSERT INTO fact_generation_annual
(financial_year,category_id,program_mu,actual_mu,reported_shortfall_mu,achievement_pct,growth_pct,source_name)
SELECT '2024-25',category_id,55348.00,56680.83,1332.83,102.41,18.24,'CEA Annual Report 2024-25, Chapter 10, §10.1'
FROM dim_category WHERE category_name='Nuclear'
ON DUPLICATE KEY UPDATE program_mu=VALUES(program_mu),actual_mu=VALUES(actual_mu);
INSERT INTO fact_generation_annual
(financial_year,category_id,program_mu,actual_mu,reported_shortfall_mu,achievement_pct,growth_pct,source_name)
SELECT '2024-25',category_id,147709.00,148634.00,924.98,100.63,10.88,'CEA Annual Report 2024-25, Chapter 10, §10.1'
FROM dim_category WHERE category_name='Hydro'
ON DUPLICATE KEY UPDATE program_mu=VALUES(program_mu),actual_mu=VALUES(actual_mu);
INSERT INTO fact_generation_annual
(financial_year,category_id,program_mu,actual_mu,reported_shortfall_mu,achievement_pct,growth_pct,source_name)
SELECT '2024-25',category_id,8000.00,5484.18,-2515.82,68.55,16.29,'CEA Annual Report 2024-25, Chapter 10, §10.1'
FROM dim_category WHERE category_name='Bhutan Import'
ON DUPLICATE KEY UPDATE program_mu=VALUES(program_mu),actual_mu=VALUES(actual_mu);
