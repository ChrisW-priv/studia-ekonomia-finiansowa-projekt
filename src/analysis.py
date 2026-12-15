"""Analiza: stopy zwrotu, CAPM, APT, VaR. Dane z DuckDB (widoki returns_*), wyniki -> report/.

Uruchomienie: `uv run python src/analysis.py` (zapisuje wykresy i tabele do report/).
"""

import re
from pathlib import Path

import duckdb
import matplotlib
import matplotlib.dates

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy import stats

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "data" / "db" / "duck.db"
FIG = ROOT / "report" / "figures"
TAB = ROOT / "report" / "tables"

PORTFOLIO = 100_000
ONE_YEAR_START = "2025-12-01"  # ostatni rok analizy: 2025-12-01 .. 2026-11-30
MARKET = "WIG"  # indeks rynkowy w CAPM/APT
# Kolejność spółek na wykresach = kolejność w tabeli 1 raportu (report/src/summary.tex, wg kapitalizacji).
REPORT_ORDER = ["PKN", "CEZ", "PGE", "TPE", "ENA", "PEP", "KGN", "OND", "CLC", "MLS"]
FACTORS = ["BRENT", "TTF", "EURPLN"]  # czynniki makro APT (+ rynek, + zmiana rentowności)
# Rentowność 10-letnich obligacji PL (dzienna, stooq) -> ostatnia wartość w miesiącu.
# Poziom z końca poprzedniego miesiąca = stopa wolna od ryzyka; zmiana miesięczna = czynnik APT.
RF_TICKER = "10y_pl_bond"
YIELD_TICKER = "10y_pl_bond"

# ---------------------------------------------------------------- dane


def connect() -> duckdb.DuckDBPyConnection:
    return duckdb.connect(str(DB), read_only=True)


def report_order(tickers: list[str]) -> list[str]:
    """Tickery w kolejności tabeli 1 raportu; nieznane na końcu (alfabetycznie)."""
    known = [t for t in REPORT_ORDER if t in tickers]
    return known + sorted(t for t in tickers if t not in REPORT_ORDER)


def stocks(con) -> pd.DataFrame:
    return con.sql("SELECT ticker, name FROM instruments WHERE kind = 'stock' ORDER BY ticker").df()


def daily_returns(con) -> pd.DataFrame:
    """Szeroka tabela: index=date, kolumny=ticker (dzienne stopy zwrotu)."""
    df = con.sql("SELECT * FROM returns_daily").df()
    return df.pivot(index="date", columns="ticker", values="ret").sort_index()


def monthly_returns(con) -> pd.DataFrame:
    df = con.sql("SELECT * FROM returns_monthly").df()
    return df.pivot(index="month", columns="ticker", values="ret").sort_index()


def _monthly_series(con, ticker: str) -> pd.Series:
    df = con.sql(f"SELECT month, close FROM prices_monthly WHERE ticker = '{ticker}'").df()
    return df.set_index(pd.to_datetime(df["month"]))["close"].sort_index()


def monthly_rf(con, months: pd.Index) -> pd.DataFrame:
    """Stopa wolna od ryzyka i zmiana rentowności 10Y w miesiącach analizy.

    - rf: rentowność 10Y (% rocz.) z końca poprzedniego miesiąca / 12 – stopa znana na początku
      miesiąca (bez efektu look-ahead); brakujące miesiące = ostatnia wartość
    - d_yield: zmiana rentowności 10Y (p.p.) między końcami miesięcy
    """
    idx = pd.to_datetime(list(months))
    full_idx = pd.date_range(min(idx.min(), pd.Timestamp("2000-01-01")), idx.max(), freq="MS")
    w = _monthly_series(con, RF_TICKER).reindex(full_idx).ffill()
    y = _monthly_series(con, YIELD_TICKER).reindex(full_idx).ffill()
    out = pd.DataFrame(index=months)
    out["rf_pct"] = w.shift(1).reindex(idx).to_numpy()
    out["rf"] = out["rf_pct"] / 100 / 12
    out["yield_pct"] = y.reindex(idx).to_numpy()
    out["d_yield"] = (y - y.shift(1)).reindex(idx).to_numpy()
    return out


# ---------------------------------------------------------------- CAPM / APT


def _ols(y: pd.Series, X: pd.DataFrame):
    return sm.OLS(y, sm.add_constant(X)).fit()


def capm(rm: pd.DataFrame, rf: pd.Series, tickers: list[str]) -> pd.DataFrame:
    """r_i - rf = alfa + beta (r_m - rf) + e, miesięczne dane.

    Oczekiwana (wymagana) stopa zwrotu wg CAPM, rocznie: E(R) = rf + beta * MRP, gdzie
    rf = średnia rentowność 10Y w okresie, MRP = średnia nadwyżkowa stopa zwrotu WIG (x12).
    """
    mkt = rm[MARKET] - rf
    rf_y, mrp_y = rf.mean() * 12, mkt.mean() * 12
    rows = []
    for t in tickers:
        m = _ols(rm[t] - rf, mkt.rename("mkt"))
        beta = m.params["mkt"]
        rows.append(
            dict(
                ticker=t, alpha_m=m.params["const"], alpha_p=m.pvalues["const"],
                beta=beta, beta_se=m.bse["mkt"], beta_p=m.pvalues["mkt"],
                r2=m.rsquared, n=int(m.nobs),
                er_capm=rf_y + beta * mrp_y, r_real=rm[t].mean() * 12,
            )
        )
    out = pd.DataFrame(rows)
    out.attrs.update(rf_y=rf_y, mrp_y=mrp_y)
    return out


def apt_frame(rm: pd.DataFrame, rf: pd.DataFrame) -> pd.DataFrame:
    X = pd.DataFrame({"MKT": rm[MARKET] - rf["rf"]})
    for f in FACTORS:
        X[f] = rm[f]
    X["D_YIELD"] = rf["d_yield"]
    return X


def vif(rm: pd.DataFrame, rf: pd.DataFrame) -> pd.Series:
    """Współczynniki inflacji wariancji (VIF) czynników APT – kontrola współliniowości."""
    X = apt_frame(rm, rf).dropna()
    out = {}
    for c in X.columns:
        r2 = _ols(X[c], X.drop(columns=c)).rsquared
        out[c] = 1 / (1 - r2)
    return pd.Series(out)


def apt(rm: pd.DataFrame, rf: pd.DataFrame, tickers: list[str]) -> pd.DataFrame:
    """r_i - rf = alfa + sum b_k F_k + e. Czynniki: rynek (WIG), Brent, TTF, EUR/PLN, zmiana rentowności 10Y."""
    X = apt_frame(rm, rf)
    rows = []
    for t in tickers:
        m = _ols(rm[t] - rf["rf"], X)
        row = dict(ticker=t, alpha_m=m.params["const"], alpha_p=m.pvalues["const"])
        for c in X.columns:
            row[f"b_{c}"] = m.params[c]
            row[f"p_{c}"] = m.pvalues[c]
        row.update(r2=m.rsquared, r2_adj=m.rsquared_adj, f_p=m.f_pvalue, n=int(m.nobs))
        rows.append(row)
    return pd.DataFrame(rows)


# ---------------------------------------------------------------- VaR


def var_table(rd: pd.DataFrame, tickers: list[str], start: str | None = None) -> pd.DataFrame:
    """VaR 1-dniowy (PLN) dla portfela 100 000: historyczny i parametryczny (rozkład normalny).

    Dodatkowo: historyczny Expected Shortfall 95% (średnia strata poza VaR 95%), nadwyżkowa kurtoza,
    liczba przekroczeń historycznego VaR 99% i p-value testu Kupca (POF) dla VaR parametrycznego 99%.
    """
    d = rd if start is None else rd[rd.index >= pd.Timestamp(start)]
    rows = []
    for t in tickers:
        r = d[t].dropna()
        mu, sd = r.mean(), r.std(ddof=1)
        row = dict(ticker=t, n=len(r))
        for conf in (95, 99):
            a = 1 - conf / 100
            row[f"hist_{conf}"] = -np.quantile(r, a) * PORTFOLIO
            row[f"norm_{conf}"] = -(mu + stats.norm.ppf(a) * sd) * PORTFOLIO
        row["es_95"] = -r[r <= np.quantile(r, 0.05)].mean() * PORTFOLIO
        row["kurt"] = stats.kurtosis(r)
        x = int((-r * PORTFOLIO > row["norm_99"]).sum())
        row["exc_norm_99"] = x
        row["kupiec_p"] = kupiec_pof(x, len(r), 0.01)
        rows.append(row)
    return pd.DataFrame(rows)


def kupiec_pof(x: int, n: int, p: float) -> float:
    """Test Kupca (proportion of failures): H0 – udział przekroczeń VaR = p."""
    ph = x / n
    ll0 = (n - x) * np.log(1 - p) + x * np.log(p)
    ll1 = (n - x) * np.log(1 - ph) + (x * np.log(ph) if x > 0 else 0.0)
    return float(1 - stats.chi2.cdf(-2 * (ll0 - ll1), 1))


# ---------------------------------------------------------------- duże ruchy (do wyjaśnień)


def top_moves(rd: pd.DataFrame, adj: pd.DataFrame, closes: pd.DataFrame, tickers: list[str],
              k: int = 3, volume: pd.DataFrame | None = None) -> pd.DataFrame:
    """k największych (|zwrot|) dziennych ruchów każdej spółki w ostatnim roku.

    WIG, Brent i TTF liczone za ten sam przedział co zwrot spółki (od poprzedniej sesji spółki),
    bo przy brakujących sesjach (np. 2026-10-05/06 w danych Yahoo) zwrot obejmuje kilka dni.
    """
    d = rd[rd.index >= pd.Timestamp(ONE_YEAR_START)]
    rows = []
    for t in tickers:
        s = adj[t].dropna()
        for day in d[t].abs().nlargest(k).index:
            prev = s.index[s.index.get_loc(day) - 1]

            def span(x):
                x = adj[x].dropna() if x in adj else None
                if x is None or x.empty:
                    return np.nan
                a, b = x[x.index <= prev], x[x.index <= day]
                return b.iloc[-1] / a.iloc[-1] - 1 if len(a) and len(b) and b.index[-1] > prev else np.nan

            rows.append(dict(
                ticker=t, date=day, prev=prev, ret=d.loc[day, t],
                wig=span(MARKET), brent=span("BRENT"), ttf=span("TTF"), close=closes.loc[day, t],
                vol_ratio=(volume.loc[day, t] / volume[t].dropna().loc[:prev].iloc[-60:].median()
                           if volume is not None else np.nan),
                sessions=int(((adj[MARKET].dropna().index > prev) & (adj[MARKET].dropna().index <= day)).sum()),
            ))
    return pd.DataFrame(rows).sort_values(["ticker", "date"]).reset_index(drop=True)


def returns_summary(rd: pd.DataFrame, rm: pd.DataFrame, tickers: list[str]) -> pd.DataFrame:
    """Podsumowanie stóp zwrotu (w %): rok (dzienne) i 5 lat (miesięczne). Wiersz WIG jako benchmark."""
    d1 = rd[rd.index >= pd.Timestamp(ONE_YEAR_START)]
    rows = []
    for t in tickers + [MARKET]:
        r1, r5 = d1[t].dropna(), rm[t].dropna()
        rows.append(dict(
            ticker=t,
            cum_1y=((1 + r1).prod() - 1) * 100,
            vol_1y=r1.std(ddof=1) * np.sqrt(250) * 100,
            mean_m=r5.mean() * 100,
            cum_5y=((1 + r5).prod() - 1) * 100,
            vol_m=r5.std(ddof=1) * 100,
        ))
    return pd.DataFrame(rows)


# ---------------------------------------------------------------- tabele LaTeX


def _esc(s: str) -> str:
    return str(s).replace("\\", r"\textbackslash{}").replace("%", r"\%").replace("_", r"\_").replace("&", r"\&")


_NUM = re.compile(r"[+-]?[\d,]*\d(\.\d+)?(\\%)?\**")


def _pl(cell: str) -> str:
    """Zapis liczb po polsku: separator tysięcy = cienka spacja, przecinek dziesiętny."""
    if not _NUM.fullmatch(cell):
        return cell
    out = cell.replace(",", "@").replace(".", ",").replace("@", r"\,")
    return "$-$" + out[1:] if out.startswith("-") else out


def to_latex(df: pd.DataFrame, header: list[str], fmt: dict[str, str] | None = None, align: str | None = None,
             longtable: str | None = None) -> str:
    """Tabela booktabs. longtable=podpis -> środowisko longtable (tabela na wiele stron, z podpisem)."""
    fmt = fmt or {}
    align = align or "l" + "r" * (len(df.columns) - 1)
    if longtable:
        lines = [rf"\begin{{longtable}}{{{align}}}", rf"\caption{{{longtable}}}\\", r"\toprule",
                 " & ".join(header) + r" \\", r"\midrule", r"\endhead"]
    else:
        lines = [rf"\begin{{tabular}}{{{align}}}", r"\toprule", " & ".join(header) + r" \\", r"\midrule"]
    for _, row in df.iterrows():
        cells = []
        for c in df.columns:
            v = row[c]
            if pd.isna(v):
                cells.append("--")
            else:
                cells.append(_pl(_esc(fmt[c].format(v)) if c in fmt else _esc(v)))
        lines.append(" & ".join(cells) + r" \\")
    if longtable:
        lines += [r"\bottomrule", r"\end{longtable}"]
    else:
        lines += [r"\bottomrule", r"\end{tabular}"]
    return "\n".join(lines) + "\n"


def write_tex(name: str, text: str) -> None:
    TAB.mkdir(parents=True, exist_ok=True)
    (TAB / f"{name}.tex").write_text(text, encoding="utf-8")


def stars(p: float) -> str:
    return "***" if p < 0.01 else "**" if p < 0.05 else "*" if p < 0.1 else ""


# ---------------------------------------------------------------- wykresy


def _grid(n: int = 10):
    fig, axes = plt.subplots(5, 2, figsize=(11, 13), sharex=True)
    return fig, axes.ravel()


def _label_moves(fig, ax, s: pd.Series, m: pd.DataFrame) -> None:
    """Pionowa linia w dniu ruchu + data i zwrot wzdłuż linii (pionowy tekst).

    Dla każdej etykiety wybieramy pozycję (prawo/lewo od linii, góra/dół wykresu), która nie nachodzi
    na inne etykiety, nie wychodzi poza wykres i zasłania jak najmniej punktów kursu.
    Wywoływać po ostatecznym ułożeniu wykresów (tight_layout), bo pozycje liczymy w pikselach.
    """
    renderer = fig.canvas.get_renderer()
    axbox = ax.get_window_extent(renderer)
    pts = ax.transData.transform(np.column_stack([matplotlib.dates.date2num(s.index), s.to_numpy()]))
    placed = []
    for _, r in m.iterrows():
        d = r["date"]
        ax.axvline(d, color="red", lw=0.7, ls=":", alpha=0.7, zorder=1)
        label = f"{d:%d.%m} {r['ret']:+.1%}".replace(".", ",").replace(",", ".", 1)
        best = None
        for i, (left, top) in enumerate([(False, True), (True, True), (False, False), (True, False)]):
            txt = ax.text(d + pd.Timedelta(days=-2 if left else 2), 0.97 if top else 0.03, label,
                          transform=ax.get_xaxis_transform(), rotation=90, fontsize=7, color="darkred",
                          ha="right" if left else "left", va="top" if top else "bottom",
                          bbox=dict(boxstyle="round,pad=0.1", fc="white", ec="none", alpha=0.75), zorder=4)
            bb = txt.get_window_extent(renderer)
            out = bb.x0 < axbox.x0 or bb.x1 > axbox.x1
            clash = sum(bb.overlaps(o) for o in placed)
            covered = sum(bb.contains(x, y) for x, y in pts)
            score = (out * 1000 + clash * 100 + covered, i)
            if best is None or score < best[0]:
                if best is not None:
                    best[1].remove()
                best = (score, txt, bb)
            else:
                txt.remove()
        placed.append(best[2])


def fig_prices_1y(con, tickers, moves, path):
    p = con.sql(
        f"SELECT ticker, date, close FROM prices WHERE date >= DATE '{ONE_YEAR_START}' "
        "AND date <= DATE '2026-11-30'"
    ).df().pivot(index="date", columns="ticker", values="close").sort_index()
    fig, axes = _grid()
    for ax, t in zip(axes, tickers):
        s = p[t].dropna()
        ax.plot(s.index, s, lw=1)
        m = moves[moves.ticker == t]
        ax.scatter(m["date"], p.loc[m["date"], t], color="red", s=18, zorder=3)
        ax.set_title(t, fontsize=10)
        ax.grid(alpha=0.3)
    fig.suptitle("Kursy zamknięcia, ostatni rok (czerwone: 3 największe dzienne ruchy, data i zwrot)")
    fig.autofmt_xdate()
    fig.tight_layout()
    for ax, t in zip(axes, tickers):
        _label_moves(fig, ax, p[t].dropna(), moves[moves.ticker == t].sort_values("date"))
    fig.savefig(path, dpi=130)
    plt.close(fig)


def fig_daily_returns_1y(rd, tickers, path):
    d = rd[rd.index >= pd.Timestamp(ONE_YEAR_START)]
    fig, axes = _grid()
    for ax, t in zip(axes, tickers):
        ax.bar(d.index, d[t] * 100, width=1.0)
        ax.set_title(t, fontsize=10)
        ax.set_ylabel("%")
        ax.grid(alpha=0.3)
    fig.suptitle("Dzienne stopy zwrotu, ostatni rok")
    fig.autofmt_xdate()
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)


def fig_monthly_returns(rm, tickers, path):
    fig, axes = _grid()
    for ax, t in zip(axes, tickers):
        v = rm[t] * 100
        ax.bar(rm.index, v, width=25, color=np.where(v >= 0, "tab:green", "tab:red"))
        ax.set_title(t, fontsize=10)
        ax.set_ylabel("%")
        ax.grid(alpha=0.3)
    fig.suptitle("Miesięczne stopy zwrotu, 2021-12 – 2026-11")
    fig.autofmt_xdate()
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)


def fig_capm(cap, rm, rf, path):
    fig, ax = plt.subplots(figsize=(7, 5))
    mean_ex = [(rm[t] - rf).mean() * 12 * 100 for t in cap.ticker]
    ax.scatter(cap.beta, mean_ex, label="spółki")
    for b, y, t in zip(cap.beta, mean_ex, cap.ticker):
        ax.annotate(t, (b, y), textcoords="offset points", xytext=(4, 4), fontsize=9)
    # linia SML: nadwyżkowa stopa zwrotu = beta * premia rynkowa
    mrp = cap.attrs["mrp_y"] * 100
    xs = np.linspace(min(-0.1, cap.beta.min() - 0.1), cap.beta.max() + 0.1, 10)
    ax.plot(xs, xs * mrp, color="tab:orange", lw=1.2, label=f"SML (premia WIG {mrp:.1f}% r.)".replace(".", ",", 1))
    ax.scatter([1], [mrp], marker="s", color="tab:orange", zorder=3)
    ax.annotate("WIG", (1, mrp), textcoords="offset points", xytext=(4, -12), fontsize=9, color="tab:orange")
    ax.legend(loc="lower left", fontsize=8)
    ax.set_xlabel(r"beta (CAPM, rynek = WIG)")
    ax.set_ylabel("średnia nadwyżkowa stopa zwrotu, % rocznie")
    ax.axhline(0, color="gray", lw=0.5)
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)


def fig_var(v, path):
    fig, ax = plt.subplots(figsize=(9, 4.5))
    x = np.arange(len(v))
    w = 0.2
    for i, (col, lab) in enumerate(
        [("hist_95", "hist. 95%"), ("norm_95", "norm. 95%"), ("hist_99", "hist. 99%"), ("norm_99", "norm. 99%")]
    ):
        ax.bar(x + (i - 1.5) * w, v[col], w, label=lab)
    ax.set_xticks(x, v.ticker)
    ax.set_ylabel("VaR 1-dniowy, PLN (portfel 100 000)")
    ax.legend()
    ax.grid(alpha=0.3, axis="y")
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)


# ---------------------------------------------------------------- main


def main() -> None:
    FIG.mkdir(parents=True, exist_ok=True)
    con = connect()
    st = stocks(con)
    tickers = list(st.ticker)
    rd, rm = daily_returns(con), monthly_returns(con)
    rf = monthly_rf(con, rm.index)
    px = con.sql("SELECT ticker, date, close, adj_close, volume FROM prices").df()
    volume = px.pivot(index="date", columns="ticker", values="volume")
    closes = px.pivot(index="date", columns="ticker", values="close")
    adj = px.pivot(index="date", columns="ticker", values="adj_close")

    # wyniki
    cap = capm(rm, rf["rf"], tickers)
    ap = apt(rm, rf, tickers)
    v5 = var_table(rd, tickers)
    v1 = var_table(rd, tickers, ONE_YEAR_START)
    moves = top_moves(rd, adj, closes, tickers, volume=volume)

    # wykresy
    order = report_order(tickers)
    fig_prices_1y(con, order, moves, FIG / "prices_1y.png")
    fig_daily_returns_1y(rd, order, FIG / "daily_returns_1y.png")
    fig_monthly_returns(rm, order, FIG / "monthly_returns.png")
    fig_capm(cap, rm, rf["rf"], FIG / "capm.png")
    fig_var(v5.set_index("ticker").loc[order].reset_index(), FIG / "var_5y.png")

    # tabele
    c = cap.assign(alpha=cap.alpha_m.map(lambda x: f"{x*100:.2f}") + cap.alpha_p.map(stars),
                   beta_s=cap.beta.map(lambda x: f"{x:.2f}") + cap.beta_p.map(stars),
                   er=cap.er_capm * 100, rr=cap.r_real * 100)
    write_tex("capm", to_latex(
        c[["ticker", "alpha", "beta_s", "beta_se", "r2", "er", "rr"]],
        ["Spółka", r"$\alpha$ (\% mies.)", r"$\beta$", "SE($\\beta$)", "$R^2$",
         r"$E(R)$ CAPM (\% r.)", r"$\bar R$ (\% r.)"],
        {"beta_se": "{:.2f}", "r2": "{:.2f}", "er": "{:.1f}", "rr": "{:+.1f}"}))
    a = ap.copy()
    cols = ["MKT", "BRENT", "TTF", "EURPLN", "D_YIELD"]
    for k in cols:
        a[k] = a[f"b_{k}"].map(lambda x: f"{x:.2f}") + a[f"p_{k}"].map(stars)
    write_tex("apt", to_latex(
        a[["ticker", *cols, "r2_adj", "f_p"]],
        ["Spółka", "Rynek (WIG)", "Brent", "TTF", "EUR/PLN", r"$\Delta$ rent. 10Y", r"$R^2_{adj}$", r"$p$ (F)"],
        {"r2_adj": "{:,.2f}", "f_p": "{:.3f}"}))
    for name, v in (("var_5y", v5), ("var_1y", v1)):
        write_tex(name, to_latex(
            v[["ticker", "n", "hist_95", "norm_95", "hist_99", "norm_99", "es_95", "kurt", "exc_norm_99", "kupiec_p"]],
            ["Spółka", "$n$", "hist. 95\\%", "norm. 95\\%", "hist. 99\\%", "norm. 99\\%", "ES 95\\%",
             "kurt.", "przekr.", "$p$ Kupca"],
            {k: "{:,.0f}" for k in ("hist_95", "norm_95", "hist_99", "norm_99", "es_95")}
            | {"n": "{:d}", "kurt": "{:.1f}", "exc_norm_99": "{:d}", "kupiec_p": "{:.3f}"}))
    mv = moves.copy()
    # dopisek, gdy zwrot obejmuje więcej niż jedną sesję GPW (brak notowań spółki w danych)
    mv["date"] = mv["date"].dt.strftime("%Y-%m-%d") + mv.sessions.map(lambda n: f" ({n} sesje)" if n > 1 else "")
    write_tex("top_moves", to_latex(
        mv[["ticker", "date", "ret", "wig", "brent", "ttf", "vol_ratio", "close"]],
        ["Spółka", "Data", "Zwrot", "WIG", "Brent", "TTF", "Wol./med.$^a$", "Kurs (PLN)"],
        {"ret": "{:+.1%}", "wig": "{:+.1%}", "brent": "{:+.1%}", "ttf": "{:+.1%}", "vol_ratio": "{:.1f}",
         "close": "{:,.2f}"}))

    rs = returns_summary(rd, rm, tickers)
    mc = pd.read_csv(ROOT / "data" / "raw" / "market_cap.csv")[["ticker", "market_cap_pln_mln"]]
    rs = rs.merge(mc, on="ticker", how="left").sort_values("market_cap_pln_mln", ascending=False, na_position="last")
    write_tex("returns_summary", to_latex(
        rs[["ticker", "market_cap_pln_mln", "cum_1y", "vol_1y", "mean_m", "cum_5y", "vol_m"]],
        ["Spółka", "kapit. (mln zł)", "zwrot 1 r.", "zmienn. 1 r.", "śr. mies. 5 l.", "zwrot 5 l.", "zmienn. mies. 5 l."],
        {"market_cap_pln_mln": "{:,.0f}"} | {k: "{:+.1f}" for k in ("cum_1y", "mean_m", "cum_5y")} | {k: "{:.1f}" for k in ("vol_1y", "vol_m")}))

    pd.set_option("display.width", 200)
    print(rs.round(1).to_string(index=False))
    print(cap.round(3).to_string(index=False))
    print("rf (rentowność 10Y) śr. rocznie:", round(cap.attrs["rf_y"] * 100, 2), " premia WIG:", round(cap.attrs["mrp_y"] * 100, 2))
    print("VIF czynników APT:\n", vif(rm, rf).round(2).to_string())
    print(ap.round(3).to_string(index=False))
    print(v5.round(0).to_string(index=False))
    print(moves.to_string(index=False))


if __name__ == "__main__":
    main()
