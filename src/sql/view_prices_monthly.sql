-- Ostatnia obserwacja w miesiącu (month = pierwszy dzień miesiąca).
CREATE OR REPLACE VIEW prices_monthly AS
SELECT ticker, CAST(date_trunc('month', date) AS DATE) AS month, arg_max(close, date) AS close
FROM prices
GROUP BY ALL;
