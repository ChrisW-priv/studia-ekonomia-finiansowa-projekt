"""Pobiera dane pomocnicze do CAPM/APT do data/raw/.

- czynniki makro z Yahoo Finance (Brent, gaz TTF, EUR/PLN): factor_<nazwa>.csv
- stopa wolna od ryzyka: 3-miesięczna stopa międzybankowa PL (WIBOR 3M, średnia miesięczna,
  OECD przez FRED) -> fred_wibor3m_pl_monthly.csv
- kontrolnie: miesięczna rentowność 10-letnich obligacji PL (OECD/FRED) -> fred_10y_pl_monthly.csv
"""

import urllib.request
from pathlib import Path

import yfinance as yf

RAW = Path(__file__).resolve().parent.parent / "data" / "raw"

FACTORS = {"brent": "BZ=F", "ttf": "TTF=F", "eurpln": "EURPLN=X"}
FRED = "https://fred.stlouisfed.org/graph/fredgraph.csv?id="
FRED_SERIES = {"IRLTLT01PLM156N": "fred_10y_pl_monthly.csv", "IR3TIB01PLM156N": "fred_wibor3m_pl_monthly.csv"}


def main() -> None:
    for name, symbol in FACTORS.items():
        df = yf.Ticker(symbol).history(start="2021-01-01", auto_adjust=False)
        df.index = df.index.tz_localize(None).normalize()
        out = df[["Close"]].dropna().rename_axis("Date")
        out.to_csv(RAW / f"factor_{name}.csv")
        print(f"{name:7} {symbol:9} {len(out)} wierszy {out.index.min():%Y-%m-%d}..{out.index.max():%Y-%m-%d}")

    for sid, fname in FRED_SERIES.items():
        with urllib.request.urlopen(FRED + sid, timeout=30) as r:
            (RAW / fname).write_bytes(r.read())
        print(fname)


if __name__ == "__main__":
    main()
