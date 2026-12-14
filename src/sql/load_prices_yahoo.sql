-- params: $ticker, $path  (CSV z Yahoo: Date, Close, ...)
INSERT INTO prices
SELECT $ticker, CAST(Date AS DATE), Close
FROM read_csv($path, header = true)
WHERE Close IS NOT NULL;
