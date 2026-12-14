DROP TABLE IF EXISTS prices;
DROP TABLE IF EXISTS instruments;

CREATE TABLE instruments (
    ticker   VARCHAR PRIMARY KEY,
    name     VARCHAR NOT NULL,
    kind     VARCHAR NOT NULL CHECK (kind IN ('stock', 'index', 'rate', 'factor')),
    currency VARCHAR NOT NULL,
    source   VARCHAR NOT NULL
);

CREATE TABLE prices (
    ticker VARCHAR NOT NULL REFERENCES instruments (ticker),
    date   DATE    NOT NULL,
    close  DOUBLE  NOT NULL,
    PRIMARY KEY (ticker, date)
);
