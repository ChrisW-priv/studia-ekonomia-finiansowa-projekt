"""Pobiera dzienne ceny 10 spółek z Yahoo Finance do data/raw/<TICKER>.csv.

Kolumny: Date, Close, Adj Close (skorygowany o dywidendy), Volume.

CEZ: notowania z Pragi (CEZ.PR, główny i płynny rynek; linia GPW jest niepłynna),
przeliczone na PLN kursem EUR/PLN / EUR/CZK. Adj Close liczony samodzielnie z dywidend
(Adj Close z Yahoo dla CEZ.PR jest błędny – brak korekty za 2026).
"""

import csv
from pathlib import Path

import pandas as pd
import yfinance as yf

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"

YAHOO: dict[str, str] = {"CEZ": "CEZ.PR"}


def yahoo_symbol(ticker: str) -> str:
    return YAHOO.get(ticker, f"{ticker}.WA")


def _history(symbol: str, **kw) -> pd.DataFrame:
    df = yf.Ticker(symbol).history(auto_adjust=False, **kw)
    df.index = df.index.tz_localize(None).normalize()
    return df


def cez_pln() -> pd.DataFrame:
    """CEZ.PR w PLN z własną korektą o dywidendy (wstecz, współczynnik 1 - D/P_{t-1})."""
    px = _history("CEZ.PR", start="2015-01-01")
    fx = pd.concat(
        {"eurpln": _history("EURPLN=X", start="2015-01-01")["Close"],
         "eurczk": _history("EURCZK=X", start="2015-01-01")["Close"]}, axis=1,
    )
    czkpln = (fx.eurpln / fx.eurczk).reindex(px.index).ffill()
    prev = px["Close"].shift(1)
    f = (1 - px["Dividends"] / prev).where(px["Dividends"] > 0, 1.0)
    # współczynnik dla dnia t = iloczyn współczynników wszystkich późniejszych dni ex-dividend
    adj_factor = f[::-1].cumprod()[::-1].shift(-1, fill_value=1.0)
    out = pd.DataFrame({
        "Close": px["Close"] * czkpln,
        "Adj Close": px["Close"] * adj_factor * czkpln,
        "Volume": px["Volume"],
    }).dropna(subset=["Close"])
    return out.rename_axis("Date")


def main() -> None:
    RAW.mkdir(parents=True, exist_ok=True)
    with open(ROOT / "docs" / "spółki.tsv", encoding="utf-8") as f:
        companies = list(csv.DictReader(f, delimiter="\t"))

    for c in companies:
        ticker, symbol = c["Ticker"], yahoo_symbol(c["Ticker"])
        if ticker == "CEZ":
            out = cez_pln()
        else:
            df = _history(symbol, period="max")
            out = df[["Close", "Adj Close", "Volume"]].rename_axis("Date").dropna(subset=["Close"])
        path = RAW / f"{ticker}.csv"
        out.to_csv(path)
        print(f"{c['Nazwa']:16} {symbol:8} {len(out):5} wierszy  "
              f"{out.index.min():%Y-%m-%d} .. {out.index.max():%Y-%m-%d} -> {path.name}")


if __name__ == "__main__":
    main()
