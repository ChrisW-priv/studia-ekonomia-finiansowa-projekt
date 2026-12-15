"""Relacje spółek z czynnikami rynkowymi (korelacje z ostatniego roku) + porównanie grup.

Uruchomienie: `uv run python src/relations.py`  -> report/tables/relations_pairs.tex, relations_groups.tex

- korelacja dziennych stóp zwrotu z ostatniego roku analizy (2025-12-01 .. 2026-11-30), wspólne daty,
  r Pearsona z testem t (gwiazdki)
- czynniki: WIG, WIG20, Brent, TTF, EUR/PLN (stopy zwrotu) i dzienna zmiana rentowności 10Y (p.p.)
- tabela szeroka: wiersze = spółki, kolumny = czynniki
- grupy: tradycyjne (węgiel/gaz/paliwa) = PKN, CEZ, PGE, TPE, ENA, KGN
         OZE/mniejsze = PEP, OND, MLS, CLC
"""

import numpy as np
import pandas as pd
from scipy import stats

import analysis as an

FACTORS = {"WIG": "WIG", "WIG20": "WIG20", "BRENT": "Brent", "TTF": "TTF", "EURPLN": "EUR/PLN",
           "D_YIELD": r"$\Delta$ rent. 10Y"}
GROUPS = {
    "tradycyjne (węgiel/gaz/paliwa)": ["PKN", "CEZ", "PGE", "TPE", "ENA", "KGN"],
    "OZE/mniejsze": ["PEP", "OND", "MLS", "CLC"],
}


def corr_row(x: pd.Series, y: pd.Series) -> dict:
    d = pd.concat([x, y], axis=1).dropna()
    r, p = stats.pearsonr(d.iloc[:, 0], d.iloc[:, 1]) if len(d) > 2 else (np.nan, np.nan)
    return dict(r=r, p=p, n=len(d))


def daily_yield_change(con) -> pd.Series:
    """Dzienna zmiana rentowności 10Y (p.p.), ostatni rok."""
    y = con.sql(f"SELECT date, close FROM prices WHERE ticker = '{an.YIELD_TICKER}' ORDER BY date").df()
    s = y.set_index(pd.to_datetime(y["date"]))["close"].diff()
    return s[(s.index >= pd.Timestamp(an.ONE_YEAR_START)) & (s.index <= pd.Timestamp("2026-11-30"))]


def main() -> None:
    con = an.connect()
    st = list(an.stocks(con).ticker)
    rd = an.daily_returns(con)
    rd1 = rd[rd.index >= pd.Timestamp(an.ONE_YEAR_START)].copy()
    rd1["D_YIELD"] = daily_yield_change(con)

    rows = []
    for t in st:
        for f, lab in FACTORS.items():
            c = corr_row(rd1[t], rd1[f])
            rows.append(dict(ticker=t, factor=f, label=lab, r=c["r"], p=c["p"], n=c["n"]))
    pairs = pd.DataFrame(rows)
    pairs.to_csv(an.TAB / "relations_pairs.csv", index=False)

    # tabela szeroka: spółki x czynniki, wartość = rho z gwiazdkami
    cell = pairs.assign(s=pairs.r.map(lambda v: f"{v:+.2f}") + pairs.p.map(an.stars))
    wide = cell.pivot(index="ticker", columns="factor", values="s")[list(FACTORS)].reset_index()
    n = pairs.groupby("ticker").n.min().reindex(wide.ticker).to_numpy()
    wide["n"] = n
    an.write_tex("relations_pairs", an.to_latex(
        wide, ["Spółka", *FACTORS.values(), "$n$"], {"n": "{:d}"}, align="l" + "r" * (len(FACTORS) + 1)))

    # porównanie grup: średnie korelacje i test Welcha między grupami
    grp = {t: g for g, ts in GROUPS.items() for t in ts}
    pairs["grupa"] = pairs.ticker.map(grp)
    out = []
    for f, lab in FACTORS.items():
        a = pairs[(pairs.factor == f) & (pairs.grupa == list(GROUPS)[0])].r.dropna()
        b = pairs[(pairs.factor == f) & (pairs.grupa == list(GROUPS)[1])].r.dropna()
        tt = stats.ttest_ind(a, b, equal_var=False)
        out.append(dict(czynnik=lab.replace(r"$\Delta$ rent.", "zm. rent."), trad=a.mean(), oze=b.mean(), diff=a.mean() - b.mean(),
                        absdiff=a.abs().mean() - b.abs().mean(), p=tt.pvalue))
    gt = pd.DataFrame(out)
    gt.to_csv(an.TAB / "relations_groups.csv", index=False)
    an.write_tex("relations_groups", an.to_latex(
        gt, ["Czynnik", "śr. $\\rho$ tradycyjne", "śr. $\\rho$ OZE", "różnica", r"różnica $|\rho|$", "$p$ (Welch)"],
        {"trad": "{:+.2f}", "oze": "{:+.2f}", "diff": "{:+.2f}", "absdiff": "{:+.2f}", "p": "{:.3f}"},
        align="lrrrrr"))

    pd.set_option("display.width", 200)
    print(pairs.pivot(index="ticker", columns="factor", values="r")[list(FACTORS)].round(2).to_string())
    print(pairs.pivot(index="ticker", columns="factor", values="p")[list(FACTORS)].round(3).to_string())
    print(gt.round(3).to_string(index=False))


if __name__ == "__main__":
    main()
