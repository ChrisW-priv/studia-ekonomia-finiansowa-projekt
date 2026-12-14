-- params: $ticker, $path  (CSV z FRED: observation_date, IRLTLT01PLM156N)
INSERT INTO prices
SELECT $ticker, CAST(observation_date AS DATE), IRLTLT01PLM156N
FROM read_csv($path, header = true)
WHERE IRLTLT01PLM156N IS NOT NULL;
