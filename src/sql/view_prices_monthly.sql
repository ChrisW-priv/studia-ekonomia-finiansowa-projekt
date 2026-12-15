-- Ostatnia obserwacja w miesiącu (month = pierwszy dzień miesiąca).
-- close = kurs zamknięcia, adj_close = kurs skorygowany o dywidendy (do stóp zwrotu).
CREATE OR REPLACE VIEW prices_monthly AS
SELECT ticker, CAST(date_trunc('month', date) AS DATE) AS month,
       arg_max(close, date) AS close, arg_max(adj_close, date) AS adj_close
FROM prices
GROUP BY ALL;
