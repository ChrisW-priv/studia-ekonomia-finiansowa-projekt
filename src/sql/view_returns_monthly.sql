-- Miesięczne proste stopy zwrotu z kursów skorygowanych o dywidendy (bez stóp procentowych):
-- 60 miesięcy, grudzień 2021 – listopad 2026.
CREATE OR REPLACE VIEW returns_monthly AS
WITH r AS (
    SELECT m.ticker, m.month,
           m.adj_close / lag(m.adj_close) OVER (PARTITION BY m.ticker ORDER BY m.month) - 1 AS ret
    FROM prices_monthly m
    JOIN instruments i USING (ticker)
    WHERE i.kind <> 'rate'
)
SELECT ticker, month, ret
FROM r
WHERE month BETWEEN DATE '2021-12-01' AND DATE '2026-11-01' AND ret IS NOT NULL;
