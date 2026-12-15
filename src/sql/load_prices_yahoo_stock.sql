-- params: $ticker, $path  (CSV akcji z Yahoo: Date, Close, Adj Close, Volume)
-- Pomijamy wiersze z Volume = 0: Yahoo wstawia je z ceną z poprzedniej sesji
-- (np. 2026-10-05/06 dla wszystkich spółek GPW, zawieszenie obrotu CLC w V 2026),
-- co dawałoby sztuczne zerowe stopy zwrotu i kumulację ruchu w kolejnym dniu.
INSERT INTO prices
SELECT $ticker, CAST(Date AS DATE), Close, "Adj Close", Volume
FROM read_csv($path, header = true)
WHERE Close IS NOT NULL AND "Adj Close" IS NOT NULL AND Volume > 0;
