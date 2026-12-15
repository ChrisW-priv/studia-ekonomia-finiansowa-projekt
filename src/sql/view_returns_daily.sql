-- Dzienne proste stopy zwrotu z kursów skorygowanych o dywidendy (bez stóp procentowych),
-- okres analizy 2021-12-01..2026-11-30.
-- Zwrot pierwszego dnia okresu liczony względem ostatniej sesji przed okresem.
CREATE OR REPLACE VIEW returns_daily AS
WITH r AS (
    SELECT p.ticker, p.date,
           p.adj_close / lag(p.adj_close) OVER (PARTITION BY p.ticker ORDER BY p.date) - 1 AS ret
    FROM prices p
    JOIN instruments i USING (ticker)
    WHERE i.kind <> 'rate'
)
SELECT ticker, date, ret
FROM r
WHERE date BETWEEN DATE '2021-12-01' AND DATE '2026-11-30' AND ret IS NOT NULL;
