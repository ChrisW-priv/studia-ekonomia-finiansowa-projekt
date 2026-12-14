"""Pobiera dane pomocnicze do CAPM/APT do data/raw/.

- czynniki makro z Yahoo Finance (Brent, gaz TTF, EUR/PLN): factor_<nazwa>.csv
- stopa wolna od ryzyka (zastępczo): miesięczna rentowność 10-letnich obligacji PL
  z OECD przez FRED -> fred_10y_pl_monthly.csv (do czasu poprawnego pliku ze stooq).
"""

import urllib.request
from pathlib import Path

import yfinance as yf

RAW = Path(__file__).resolve().parent.parent / "data" / "raw"

FACTORS = {"brent": "BZ=F", "ttf": "TTF=F", "eurpln": "EURPLN=X"}
FRED_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=IRLTLT01PLM156N"


def main() -> None:
    for name, symbol in FACTORS.items():
        df = yf.Ticker(symbol).history(start="2021-01-01", auto_adjust=False)
        df.index = df.index.tz_localize(None).normalize()
        out = df[["Close"]].dropna().rename_axis("Date")
        out.to_csv(RAW / f"factor_{name}.csv")
        print(f"{name:7} {symbol:9} {len(out)} wierszy {out.index.min():%Y-%m-%d}..{out.index.max():%Y-%m-%d}")

    with urllib.request.urlopen(FRED_URL, timeout=30) as r:
        (RAW / "fred_10y_pl_monthly.csv").write_bytes(r.read())
    print("fred_10y_pl_monthly.csv")


if __name__ == "__main__":
    main()
