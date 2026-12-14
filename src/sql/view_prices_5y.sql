-- Okres analizy: 5 lat, pełne miesiące (grudzień 2021 – listopad 2026), obustronnie włącznie.
CREATE OR REPLACE VIEW prices_5y AS
SELECT ticker, date, close
FROM prices
WHERE date BETWEEN DATE '2021-12-01' AND DATE '2026-11-30';
