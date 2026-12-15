-- params: $ticker, $path  (CSV ze stooq: Data, ..., Zamkniecie, ...)
INSERT INTO prices
SELECT $ticker, CAST(Data AS DATE), Zamkniecie, Zamkniecie, NULL
FROM read_csv($path, header = true)
WHERE Zamkniecie IS NOT NULL;
