"""Relacje spółek z czynnikami rynkowymi (korelacje) + porównanie grup.

Uruchomienie: `uv run python src/relations.py`  -> report/tables/relations_pairs.tex, relations_groups.tex

- korelacja dzienna: ostatni rok analizy (2025-12-01 .. 2026-11-30), wspólne daty
- korelacja miesięczna: 60 miesięcy (2021-12 .. 2026-11), r Pearsona z testem t
- grupy: tradycyjne (gaz/energia/paliwa) = PKN, CEZ, PGE, TPE, ENA, KGN
         OZE/mniejsze = PEP, OND, MLS, CLC
"""

import numpy as np
import pandas as pd
from scipy import stats

import analysis as an

FACTORS = {"WIG": "WIG", "WIG20": "WIG20", "BRENT": "Ropa Brent", "TTF": "Gaz TTF", "EURPLN": "EUR/PLN"}
GROUPS = {
    "tradycyjne (gaz/energia/paliwa)": ["PKN", "CEZ", "PGE", "TPE", "ENA", "KGN"],
    "OZE/mniejsze": ["PEP", "OND", "MLS", "CLC"],
}
RATE_FACTOR = "d_yield"  # zmiana rentowności 10Y (miesięcznie), osobna relacja


def corr_row(x: pd.Series, y: pd.Series) -> dict:
    d = pd.concat([x, y], axis=1).dropna()
    r, p = stats.pearsonr(d.iloc[:, 0], d.iloc[:, 1]) if len(d) > 2 else (np.nan, np.nan)
    return dict(r=r, p=p, n=len(d))


def main() -> None:
    con = an.connect()
    st = list(an.stocks(con).ticker)
    rd, rm = an.daily_returns(con), an.monthly_returns(con)
    rf = an.monthly_rf(con, rm.index)
    rd1 = rd[rd.index >= pd.Timestamp(an.ONE_YEAR_START)]

    rows = []
    for t in st:
        for f, lab in FACTORS.items():
            if f not in rd.columns:
                continue
            d = corr_row(rd1[t], rd1[f])
            m = corr_row(rm[t], rm[f])
            rows.append(dict(ticker=t, factor=f, label=lab, rd=d["r"], rm=m["r"], pm=m["p"], nm=m["n"]))
        m = corr_row(rm[t], rf["d_yield"])
        rows.append(dict(ticker=t, factor=RATE_FACTOR, label="zm. rent. 10Y",
                         rd=np.nan, rm=m["r"], pm=m["p"], nm=m["n"]))
    pairs = pd.DataFrame(rows)
    pairs.to_csv(an.TAB / "relations_pairs.csv", index=False)

    # tabela par: wiersze = spółka – czynnik, kolumny = parametry
    pt = pairs.assign(
        rel=lambda x: x.ticker + " – " + x.label,
        rd_s=lambda x: x.rd.map(lambda v: "--" if pd.isna(v) else f"{v:+.2f}"),
        rm_s=lambda x: x.rm.map(lambda v: f"{v:+.2f}") + x.pm.map(an.stars),
        p_s=lambda x: x.pm.map(lambda v: f"{v:.3f}"),
    )
    an.write_tex("relations_pairs", an.to_latex(
        pt[["rel", "rd_s", "rm_s", "p_s", "nm"]],
        ["Relacja", r"$\rho$ dzienna (1 rok)", r"$\rho$ miesięczna (5 lat)", r"$p$ (miesięczna)", "$n$"],
        {"nm": "{:d}"}, align="lrrrr",
        longtable="Korelacje dziennych i miesięcznych stóp zwrotu spółek z czynnikami rynkowymi"))

    # porównanie grup: średnie korelacje miesięczne i test Welcha między grupami
    grp = {t: g for g, ts in GROUPS.items() for t in ts}
    pairs["grupa"] = pairs.ticker.map(grp)
    out = []
    for f, lab in list(FACTORS.items()) + [(RATE_FACTOR, "zm. rent. 10Y")]:
        a = pairs[(pairs.factor == f) & (pairs.grupa == list(GROUPS)[0])].rm.dropna()
        b = pairs[(pairs.factor == f) & (pairs.grupa == list(GROUPS)[1])].rm.dropna()
        tt = stats.ttest_ind(a, b, equal_var=False)
        ad = pairs[(pairs.factor == f) & (pairs.grupa == list(GROUPS)[0])].rm.abs().mean()
        bd = pairs[(pairs.factor == f) & (pairs.grupa == list(GROUPS)[1])].rm.abs().mean()
        out.append(dict(czynnik=lab, trad=a.mean(), oze=b.mean(), diff=a.mean() - b.mean(),
                        absdiff=ad - bd, p=tt.pvalue))
    gt = pd.DataFrame(out)
    gt.to_csv(an.TAB / "relations_groups.csv", index=False)
    gt_s = gt.assign(
        trad=gt.trad.map(lambda v: f"{v:+.2f}"), oze=gt.oze.map(lambda v: f"{v:+.2f}"),
        diff=gt["diff"].map(lambda v: f"{v:+.2f}"), absdiff=gt.absdiff.map(lambda v: f"{v:+.2f}"),
        p=gt.p.map(lambda v: f"{v:.3f}"),
    )
    an.write_tex("relations_groups", an.to_latex(
        gt_s, ["Czynnik", "śr. $\\rho$ tradycyjne", "śr. $\\rho$ OZE", "różnica", r"różnica $|\rho|$", "$p$ (Welch)"],
        align="lrrrrr", longtable=None))

    pd.set_option("display.width", 200)
    print(pairs.round(3).to_string(index=False))
    print()
    print(gt.round(3).to_string(index=False))


if __name__ == "__main__":
    main()
