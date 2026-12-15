"""Buduje data/db/duck.db z plików data/raw/*.csv (tabele: instruments, prices + widoki).

Całe SQL jest w src/sql/*.sql.
"""

import csv
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
DB = ROOT / "data" / "db" / "duck.db"
SQL = Path(__file__).resolve().parent / "sql"

# Wszystkie spółki: data/raw/<TICKER>.csv z fetch_prices.py (Yahoo; CEZ = Praga w PLN).
# data/raw/cez_d.csv (CEZ z GPW, stooq) zostaje tylko jako kopia – linia GPW jest niepłynna.

# plik -> (ticker, nazwa, waluta, kind, źródło, zapytanie ładujące)
EXTRA = {
    "wig_d.csv": ("WIG", "WIG", "PLN", "index", "stooq", "load_prices_stooq"),
    "wig20_d.csv": ("WIG20", "WIG20", "PLN", "index", "stooq", "load_prices_stooq"),
    # `close` = rentowność w % rocznie; stopa wolna od ryzyka (poziom) i czynnik APT (zmiana)
    "10yply_b_d.csv": (
        "10y_pl_bond", "Rentowność 10-letnich obligacji PL (dzienna)", "PLN",
        "rate", "stooq", "load_prices_stooq",
    ),
    # kontrolnie, nieużywane w analizie: WIBOR 3M (% rocznie, średnia miesięczna, OECD/FRED)
    "fred_wibor3m_pl_monthly.csv": (
        "wibor3m", "Stopa międzybankowa 3M PL (WIBOR 3M, miesięczna, OECD)", "PLN",
        "rate", "fred", "load_prices_fred",
    ),
    "fred_10y_pl_monthly.csv": (
        "10y_pl_bond_oecd", "Rentowność 10-letnich obligacji PL (miesięczna, OECD)", "PLN",
        "rate", "fred", "load_prices_fred",
    ),
    "factor_brent.csv": ("BRENT", "Ropa Brent (BZ=F)", "USD", "factor", "yahoo", "load_prices_yahoo"),
    "factor_ttf.csv": ("TTF", "Gaz TTF (TTF=F)", "EUR", "factor", "yahoo", "load_prices_yahoo"),
    "factor_eurpln.csv": ("EURPLN", "Kurs EUR/PLN", "PLN", "factor", "yahoo", "load_prices_yahoo"),
}


def sql(name: str) -> str:
    return (SQL / f"{name}.sql").read_text(encoding="utf-8")


def valid_csv(path: Path) -> bool:
    """Pliki ze stooq potrafią zawierać komunikat o limicie zamiast danych."""
    if not path.exists():
        return False
    head = path.read_text(encoding="utf-8", errors="replace")[:200]
    return "," in head.splitlines()[0] if head else False


def main() -> None:
    with open(ROOT / "docs" / "spółki.tsv", encoding="utf-8") as f:
        companies = list(csv.DictReader(f, delimiter="\t"))

    con = duckdb.connect(str(DB))
    con.execute(sql("schema"))

    for c in companies:
        t = c["Ticker"]
        con.execute(
            sql("insert_instrument"),
            {"ticker": t, "name": c["Nazwa"], "kind": "stock", "currency": "PLN", "source": "yahoo"},
        )
        con.execute(sql("load_prices_yahoo_stock"), {"ticker": t, "path": str(RAW / f"{t}.csv")})

    for fname, (t, name, cur, kind, source, query) in EXTRA.items():
        path = RAW / fname
        if not valid_csv(path):
            print(f"UWAGA: pomijam {fname} (brak pliku lub nie jest poprawnym CSV)")
            continue
        con.execute(
            sql("insert_instrument"),
            {"ticker": t, "name": name, "kind": kind, "currency": cur, "source": source},
        )
        con.execute(sql(query), {"ticker": t, "path": str(path)})

    for view in ("view_prices_5y", "view_prices_monthly", "view_returns_daily", "view_returns_monthly"):
        con.execute(sql(view))

    print(con.sql(sql("summary")))
    con.close()


if __name__ == "__main__":
    main()
