CREATE DATABASE IF NOT EXISTS power_intelligence;
USE power_intelligence;
CREATE TABLE dim_category (category_id INT AUTO_INCREMENT PRIMARY KEY, category_name VARCHAR(60) NOT NULL UNIQUE);
CREATE TABLE fact_generation_annual (generation_id BIGINT AUTO_INCREMENT PRIMARY KEY, financial_year VARCHAR(9) NOT NULL, category_id INT NOT NULL, program_mu DECIMAL(14,2) NOT NULL, actual_mu DECIMAL(14,2) NOT NULL, reported_shortfall_mu DECIMAL(14,2), achievement_pct DECIMAL(7,2), growth_pct DECIMAL(7,2), source_name VARCHAR(255) NOT NULL, UNIQUE(financial_year,category_id), FOREIGN KEY(category_id) REFERENCES dim_category(category_id), CHECK(program_mu>=0), CHECK(actual_mu>=0));
CREATE TABLE dim_source (source_id INT AUTO_INCREMENT PRIMARY KEY, publisher VARCHAR(150), dataset_name VARCHAR(255), source_url TEXT, retrieved_on DATE, limitations TEXT);
CREATE VIEW vw_category_performance AS SELECT g.financial_year,c.category_name,g.program_mu,g.actual_mu,(g.actual_mu-g.program_mu) AS variance_mu,ROUND(g.actual_mu/NULLIF(g.program_mu,0)*100,2) AS achievement_pct,g.growth_pct FROM fact_generation_annual g JOIN dim_category c USING(category_id);
CREATE VIEW vw_generation_mix AS SELECT financial_year,category_name,actual_mu,ROUND(actual_mu/SUM(actual_mu) OVER(PARTITION BY financial_year)*100,2) AS generation_share_pct FROM vw_category_performance;
CREATE VIEW vw_program_shortfall AS SELECT * FROM vw_category_performance WHERE variance_mu<0;
