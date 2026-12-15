"""Event study (model rynkowy, rynek = WIG) dla spółek wokół wybranych zdarzeń.

Uruchomienie: `uv run python src/event_study.py`

- zdarzenie E -> dzień t0 = pierwsza sesja GPW w dniu E lub później (weekend -> poniedziałek)
- okno estymacji: t = [-250, -31] sesji względem t0 (model R_i = a + b R_WIG)
- okno zdarzenia: t = [-5, +10] sesji; AR_t = R_i - (a + b R_WIG)
- CAR dla okien [-5,-1], [-1,+1], [0,+5], [0,+10]; test t z odchyleniem resztowym (bez autokorelacji)
- CAAR (średnia CAR 10 spółek) z testem Boehmera-Musumeciego-Poulsena (BMP, standaryzowane CAR,
  odporny na wzrost wariancji w dniu zdarzenia) i z testem znaków
- wykres CAAR w oknie zdarzenia -> report/figures/event_caar.png
"""

from pathlib import Path

import duckdb
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy import stats

import analysis as an

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "data" / "db" / "duck.db"

MARKET = "WIG"
EVENTS = {"2022-02-24": "Inwazja Rosji na Ukrainę", "2026-02-28": "Wojna na Bliskim Wschodzie (Iran)"}
EST = (-250, -31)
WIN = (-5, 10)
CARS = {"[-5,-1]": (-5, -1), "[-1,+1]": (-1, 1), "[0,+5]": (0, 5), "[0,+10]": (0, 10)}
MIN_EST = 60  # minimalna liczba obserwacji w oknie estymacji


def returns(con) -> pd.DataFrame:
    """Proste dzienne stopy zwrotu: kolumny = ticker (akcje + WIG), wiersze = data."""
    df = con.sql("""
        SELECT p.ticker, p.date, p.adj_close / lag(p.adj_close) OVER (PARTITION BY p.ticker ORDER BY p.date) - 1 AS ret
        FROM prices p JOIN instruments i USING (ticker)
        WHERE i.kind IN ('stock', 'index')
    """).df()
    return df.pivot(index="date", columns="ticker", values="ret").sort_index()


def study(rd: pd.DataFrame, event: str, tickers: list[str]):
    """Zwraca (AR-tabela długa, CAR-tabela, t0)."""
    cal = rd.index[rd[MARKET].notna()]
    t0 = cal[cal >= pd.Timestamp(event)][0]
    k0 = cal.get_loc(t0)
    rows_ar, rows_car = [], []
    for tk in tickers:
        d = rd[[tk, MARKET]].dropna()
        pos = d.index.get_indexer(d.index[d.index >= t0])[0]  # pozycja t0 w danych tego waloru
        est = d.iloc[max(pos + EST[0], 0) : pos + EST[1] + 1]  # przycięte do dostępnej historii
        if len(est) < MIN_EST:
            print(f"UWAGA: {tk} – za mało danych w oknie estymacji ({len(est)})")
            continue
        m = sm.OLS(est[tk], sm.add_constant(est[MARKET])).fit()
        a, b, s = m.params["const"], m.params[MARKET], np.sqrt(m.scale)
        win = d.iloc[pos + WIN[0] : pos + WIN[1] + 1].copy()
        win["t"] = np.arange(WIN[0], WIN[0] + len(win))
        win["ar"] = win[tk] - (a + b * win[MARKET])
        for _, r in win.iterrows():
            rows_ar.append(dict(ticker=tk, t=int(r.t), date=r.name.date(), ar=r.ar, t_stat=r.ar / s))
        for lab, (lo, hi) in CARS.items():
            sel = win[(win.t >= lo) & (win.t <= hi)]
            car = sel.ar.sum()
            se = s * np.sqrt(len(sel))
            rows_car.append(dict(ticker=tk, window=lab, car=car, t_stat=car / se, scar=car / se,
                                 p=2 * (1 - stats.t.cdf(abs(car / se), len(est) - 2)),
                                 beta=b, r2=m.rsquared, n_est=len(est)))
    return pd.DataFrame(rows_ar), pd.DataFrame(rows_car), t0


def caar_tests(car: pd.DataFrame) -> pd.DataFrame:
    """CAAR dla każdego okna: średnia, test BMP (średni standaryzowany CAR / błąd przekrojowy), test znaków."""
    rows = []
    for w, g in car.groupby("window", sort=False):
        n = len(g)
        t_bmp = g.scar.mean() / (g.scar.std(ddof=1) / np.sqrt(n))
        pos = int((g.car > 0).sum())
        rows.append(dict(window=w, caar=g.car.mean(), median=g.car.median(), t_bmp=t_bmp,
                         p_bmp=2 * (1 - stats.t.cdf(abs(t_bmp), n - 1)), pos=pos, n=n,
                         p_sign=stats.binomtest(pos, n, 0.5).pvalue))
    return pd.DataFrame(rows)


def fig_caar(res: dict, path: Path) -> None:
    fig, ax = plt.subplots(figsize=(8, 4.2))
    for ev, label in EVENTS.items():
        ar = res[ev][0].pivot(index="t", columns="ticker", values="ar")
        caar = ar.mean(axis=1).cumsum() * 100
        ax.plot(caar.index, caar, marker="o", ms=3, label=label + (f" ({ev})" if ev not in label else ""))
    ax.axvline(0, color="gray", lw=0.8, ls="--")
    ax.axhline(0, color="gray", lw=0.5)
    ax.set_xlabel("dzień względem t0 (sesje)")
    ax.set_ylabel("CAAR, %")
    ax.legend(fontsize=8)
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)


def tables(res: dict) -> None:
    """Tabele LaTeX: po jednej na zdarzenie + zestawienie porównawcze."""
    keys = {ev: res[ev][1].pivot(index="ticker", columns="window", values="car") for ev in EVENTS}
    pv = {ev: res[ev][1].pivot(index="ticker", columns="window", values="p") for ev in EVENTS}
    ar0 = {ev: res[ev][0][res[ev][0].t == 0].set_index("ticker") for ev in EVENTS}
    for k, ev in enumerate(EVENTS, start=1):
        c, p_ = keys[ev], pv[ev]
        t = pd.DataFrame(index=c.index)
        t["ar0"] = ar0[ev].ar.map(lambda x: f"{x*100:+.1f}") + ar0[ev].t_stat.map(
            lambda x: an.stars(2 * (1 - stats.norm.cdf(abs(x)))))
        for w in CARS:
            t[w] = c[w].map(lambda x: f"{x*100:+.1f}") + p_[w].map(an.stars)
        t = t.reset_index()
        cs = caar_tests(res[ev][1]).set_index("window")
        avg = {"ticker": "CAAR", "ar0": f"{ar0[ev].ar.mean()*100:+.1f}"}
        for w in CARS:
            avg[w] = f"{cs.loc[w, 'caar']*100:+.1f}" + an.stars(cs.loc[w, "p_bmp"])
        t = pd.concat([t, pd.DataFrame([avg])], ignore_index=True)
        an.write_tex(f"event_{k}", an.to_latex(
            t, ["Spółka", "AR dzień t0", "CAR [-5,-1]", "CAR [-1,+1]", "CAR [0,+5]", "CAR [0,+10]"],
            align="lrrrrr"))
    # zestawienie: CAR [0,+5] i [0,+10] dla obu zdarzeń
    a, b = keys[list(EVENTS)[0]], keys[list(EVENTS)[1]]
    comp = pd.DataFrame({
        "ticker": a.index,
        "a5": (a["[0,+5]"] * 100).round(1).values, "b5": (b["[0,+5]"] * 100).round(1).values,
        "a10": (a["[0,+10]"] * 100).round(1).values, "b10": (b["[0,+10]"] * 100).round(1).values,
    })
    comp["d5"] = (comp.b5 - comp.a5).round(1)
    cols = ["a5", "b5", "a10", "b10"]
    fmt = {c: "{:+.1f}" for c in cols + ["d5"]}
    an.write_tex("event_compare", an.to_latex(
        comp[["ticker", "a5", "b5", "d5", "a10", "b10"]],
        ["Spółka", "2022 [0,+5]", "2026 [0,+5]", r"różnica [0,+5]", "2022 [0,+10]", "2026 [0,+10]"],
        fmt, align="lrrrrr"))
    # statystyki porównawcze
    sp = stats.spearmanr(a["[0,+5]"], b["[0,+5]"])
    print("\nKorelacja CAR[0,+5] między zdarzeniami (Spearman):", round(sp.statistic, 2), "p =", round(sp.pvalue, 3))


def main() -> None:
    con = duckdb.connect(str(DB), read_only=True)
    rd = returns(con)
    tickers = list(an.stocks(con).ticker)
    res = {ev: study(rd, ev, tickers) for ev in EVENTS}
    tables({ev: (r[0], r[1]) for ev, r in res.items()})
    fig_caar(res, an.FIG / "event_caar.png")
    pd.set_option("display.width", 220)
    for ev, label in EVENTS.items():
        ar, car, t0 = res[ev]
        print(f"\n=== {label}: zdarzenie {ev}, pierwsza sesja t0 = {t0.date()}")
        print(car.pivot(index="ticker", columns="window", values="car").mul(100).round(2).to_string())
        print(f"Rynek (WIG) w t0: {rd.loc[t0, MARKET]*100:+.2f}%")
        print(f"CAR[0,+5] średnio: {car[car.window=='[0,+5]'].car.mean()*100:+.2f}%  "
              f"mediana: {car[car.window=='[0,+5]'].car.median()*100:+.2f}%")
        print(f"liczba spółek istotnych przy 5% w [0,+5]: {(car[car.window=='[0,+5]'].p < 0.05).sum()}")
        print(caar_tests(car).round(4).to_string(index=False))
        print(car.pivot(index="ticker", columns="window", values="p").round(3).to_string())


if __name__ == "__main__":
    main()
