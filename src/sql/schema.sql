DROP TABLE IF EXISTS prices;
DROP TABLE IF EXISTS instruments;

CREATE TABLE instruments (
    ticker   VARCHAR PRIMARY KEY,
    name     VARCHAR NOT NULL,
    kind     VARCHAR NOT NULL CHECK (kind IN ('stock', 'index', 'rate', 'factor')),
    currency VARCHAR NOT NULL,
    source   VARCHAR NOT NULL
);

-- close     = kurs zamknięcia (do wykresów i tabel kursów)
-- adj_close = kurs skorygowany o dywidendy (do stóp zwrotu; dla indeksów/czynników = close)
CREATE TABLE prices (
    ticker    VARCHAR NOT NULL REFERENCES instruments (ticker),
    date      DATE    NOT NULL,
    close     DOUBLE  NOT NULL,
    adj_close DOUBLE  NOT NULL,
    volume    DOUBLE,           -- wolumen (tylko akcje; NULL dla indeksów, stóp i czynników)
    PRIMARY KEY (ticker, date)
);
