SELECT i.ticker, i.kind, count(*) AS n, min(date) AS first, max(date) AS last
FROM prices p
JOIN instruments i USING (ticker)
GROUP BY ALL
ORDER BY kind DESC, ticker;
