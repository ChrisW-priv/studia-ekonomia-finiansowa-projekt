-- params: $ticker, $path  (CSV z FRED: observation_date, <ID serii>)
INSERT INTO prices
SELECT $ticker, CAST(observation_date AS DATE), value, value, NULL
FROM read_csv($path, header = true, names = ['observation_date', 'value'])
WHERE value IS NOT NULL;
