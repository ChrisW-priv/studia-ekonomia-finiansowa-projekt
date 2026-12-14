"""Pobiera dzienne ceny zamknięcia 10 spółek z Yahoo Finance do data/raw/*.csv."""

import csv
from pathlib import Path

import yfinance as yf

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"

# ticker z docs/spółki.tsv -> symbol Yahoo (CEZ: notowanie na GPW, w PLN)
YAHOO = {"CEZ": "CEZ.WA"}


def yahoo_symbol(ticker: str) -> str:
    return YAHOO.get(ticker, f"{ticker}.WA")


def main() -> None:
    RAW.mkdir(parents=True, exist_ok=True)
    with open(ROOT / "docs" / "spółki.tsv", encoding="utf-8") as f:
        companies = list(csv.DictReader(f, delimiter="\t"))

    for c in companies:
        ticker, symbol = c["Ticker"], yahoo_symbol(c["Ticker"])
        df = yf.Ticker(symbol).history(period="max", auto_adjust=False)
        df.index = df.index.tz_localize(None).normalize()
        out = df[["Close", "Adj Close", "Volume"]].rename_axis("Date")
        out = out.dropna(subset=["Close"])
        path = RAW / f"{ticker}.csv"
        out.to_csv(path)
        print(f"{c['Nazwa']:16} {symbol:8} {len(out):5} wierszy  "
              f"{out.index.min():%Y-%m-%d} .. {out.index.max():%Y-%m-%d} -> {path.name}")


if __name__ == "__main__":
    main()
