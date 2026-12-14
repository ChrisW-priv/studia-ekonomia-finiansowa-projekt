"""Buduje data/db/duck.db z plików data/raw/*.csv (tabele: instruments, prices).

Całe SQL jest w src/sql/*.sql.
"""

import csv
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
DB = ROOT / "data" / "db" / "duck.db"
SQL = Path(__file__).resolve().parent / "sql"

# plik indeksu (stooq) -> (ticker, nazwa)
# spółki ładowane ze stooq zamiast Yahoo: ticker -> plik (ceny skorygowane o dywidendy)
STOOQ_STOCKS = {"CEZ": "cez_d.csv"}

INDICES = {"wig_d.csv": ("WIG", "WIG"), "wig20_d.csv": ("WIG20", "WIG20")}

# stopy procentowe (stooq): plik -> (ticker, nazwa); `close` = rentowność w % rocznie
RATES = {"10yply_b_d.csv": ("10y_pl_bond", "Rentowność 10-letnich obligacji PL")}


def sql(name: str) -> str:
    return (SQL / f"{name}.sql").read_text(encoding="utf-8")


def main() -> None:
    with open(ROOT / "docs" / "spółki.tsv", encoding="utf-8") as f:
        companies = list(csv.DictReader(f, delimiter="\t"))

    con = duckdb.connect(str(DB))
    con.execute(sql("schema"))

    for c in companies:
        t = c["Ticker"]
        source = "stooq" if t in STOOQ_STOCKS else "yahoo"
        con.execute(
            sql("insert_instrument"),
            {"ticker": t, "name": c["Nazwa"], "kind": "stock", "source": source},
        )
        if t in STOOQ_STOCKS:
            path, query = RAW / STOOQ_STOCKS[t], "load_prices_stooq"
        else:
            path, query = RAW / f"{t}.csv", "load_prices_yahoo"
        con.execute(sql(query), {"ticker": t, "path": str(path)})

    for fname, (t, name) in INDICES.items():
        con.execute(
            sql("insert_instrument"),
            {"ticker": t, "name": name, "kind": "index", "source": "stooq"},
        )
        con.execute(sql("load_prices_stooq"), {"ticker": t, "path": str(RAW / fname)})

    for fname, (t, name) in RATES.items():
        con.execute(
            sql("insert_instrument"),
            {"ticker": t, "name": name, "kind": "rate", "source": "stooq"},
        )
        con.execute(sql("load_prices_stooq"), {"ticker": t, "path": str(RAW / fname)})

    print(con.sql(sql("summary")))
    con.close()


if __name__ == "__main__":
    main()
