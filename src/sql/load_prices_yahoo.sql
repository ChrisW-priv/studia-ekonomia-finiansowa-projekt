-- params: $ticker, $path  (CSV czynnika z Yahoo: Date, Close)
INSERT INTO prices
SELECT $ticker, CAST(Date AS DATE), Close, Close, NULL
FROM read_csv($path, header = true)
WHERE Close IS NOT NULL;
