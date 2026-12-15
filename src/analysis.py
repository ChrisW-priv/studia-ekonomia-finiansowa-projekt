"""Analiza: stopy zwrotu, CAPM, APT, VaR. Dane z DuckDB (widoki returns_*), wyniki -> report/.

Uruchomienie: `uv run python src/analysis.py` (zapisuje wykresy i tabele do report/).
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

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "data" / "db" / "duck.db"
FIG = ROOT / "report" / "figures"
TAB = ROOT / "report" / "tables"

PORTFOLIO = 100_000
ONE_YEAR_START = "2025-12-01"  # ostatni rok analizy: 2025-12-01 .. 2026-11-30
MARKET = "WIG"  # indeks rynkowy w CAPM/APT
FACTORS = ["BRENT", "TTF", "EURPLN"]  # czynniki makro APT (+ rynek, + zmiana rentowności)
RF_TICKER = "10y_pl_bond"  # stopa wolna od ryzyka: rentowność 10Y (dzienna, stooq) -> ostatnia wartość w miesiącu

# ---------------------------------------------------------------- dane


def connect() -> duckdb.DuckDBPyConnection:
    return duckdb.connect(str(DB), read_only=True)


def stocks(con) -> pd.DataFrame:
    return con.sql("SELECT ticker, name FROM instruments WHERE kind = 'stock' ORDER BY ticker").df()


def daily_returns(con) -> pd.DataFrame:
    """Szeroka tabela: index=date, kolumny=ticker (dzienne stopy zwrotu)."""
    df = con.sql("SELECT * FROM returns_daily").df()
    return df.pivot(index="date", columns="ticker", values="ret").sort_index()


def monthly_returns(con) -> pd.DataFrame:
    df = con.sql("SELECT * FROM returns_monthly").df()
    return df.pivot(index="month", columns="ticker", values="ret").sort_index()


def monthly_rf(con, months: pd.Index) -> pd.DataFrame:
    """Rentowność 10Y (% rocz.) w miesiącach; brakujące miesiące na końcu = ostatnia wartość."""
    df = con.sql(f"SELECT month, close FROM prices_monthly WHERE ticker = '{RF_TICKER}'").df()
    full = df.set_index(pd.to_datetime(df["month"]))["close"].sort_index()
    y = full.reindex(pd.to_datetime(list(months))).ffill()
    # poprzedni miesiąc (z pełnej historii) dla zmiany rentowności w pierwszym miesiącu okresu
    prev = full.shift(1).reindex(pd.to_datetime(list(months)))
    out = pd.DataFrame({"yield_pct": y.to_numpy()}, index=months)
    out["rf"] = out["yield_pct"] / 100 / 12
    dy = out["yield_pct"].diff()
    dy.iloc[0] = out["yield_pct"].iloc[0] - prev.iloc[0]
    out["d_yield"] = dy
    return out


# ---------------------------------------------------------------- CAPM / APT


def _ols(y: pd.Series, X: pd.DataFrame):
    return sm.OLS(y, sm.add_constant(X)).fit()


def capm(rm: pd.DataFrame, rf: pd.Series, tickers: list[str]) -> pd.DataFrame:
    """r_i - rf = alfa + beta (r_m - rf) + e, miesięczne dane."""
    mkt = rm[MARKET] - rf
    rows = []
    for t in tickers:
        m = _ols(rm[t] - rf, mkt.rename("mkt"))
        rows.append(
            dict(
                ticker=t, alpha_m=m.params["const"], alpha_p=m.pvalues["const"],
                beta=m.params["mkt"], beta_se=m.bse["mkt"], beta_p=m.pvalues["mkt"],
                r2=m.rsquared, n=int(m.nobs),
            )
        )
    return pd.DataFrame(rows)


def apt_frame(rm: pd.DataFrame, rf: pd.DataFrame) -> pd.DataFrame:
    X = pd.DataFrame({"MKT": rm[MARKET] - rf["rf"]})
    for f in FACTORS:
        X[f] = rm[f]
    X["D_YIELD"] = rf["d_yield"]
    return X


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
    """VaR 1-dniowy (PLN) dla portfela 100 000: historyczny i parametryczny (rozkład normalny)."""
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
        rows.append(row)
    return pd.DataFrame(rows)


# ---------------------------------------------------------------- duże ruchy (do wyjaśnień)


def top_moves(rd: pd.DataFrame, closes: pd.DataFrame, tickers: list[str], k: int = 3) -> pd.DataFrame:
    d = rd[rd.index >= pd.Timestamp(ONE_YEAR_START)]
    rows = []
    for t in tickers:
        for day, ret in d[t].abs().nlargest(k).items():
            rows.append(
                dict(
                    ticker=t, date=day, ret=d.loc[day, t], wig=d.loc[day, MARKET],
                    brent=d.loc[day, "BRENT"] if "BRENT" in d else np.nan,
                    close=closes.loc[day, t],
                )
            )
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
                cells.append(_esc(fmt[c].format(v)) if c in fmt else _esc(v))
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
    fig.suptitle("Kursy zamknięcia, ostatni rok (czerwone: 3 największe dzienne ruchy)")
    fig.autofmt_xdate()
    fig.tight_layout()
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
    ax.scatter(cap.beta, mean_ex)
    for b, y, t in zip(cap.beta, mean_ex, cap.ticker):
        ax.annotate(t, (b, y), textcoords="offset points", xytext=(4, 4), fontsize=9)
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
    closes = con.sql("SELECT ticker, date, close FROM prices").df().pivot(
        index="date", columns="ticker", values="close"
    )

    # wyniki
    cap = capm(rm, rf["rf"], tickers)
    ap = apt(rm, rf, tickers)
    v5 = var_table(rd, tickers)
    v1 = var_table(rd, tickers, ONE_YEAR_START)
    moves = top_moves(rd, closes, tickers)

    # wykresy
    fig_prices_1y(con, tickers, moves, FIG / "prices_1y.png")
    fig_daily_returns_1y(rd, tickers, FIG / "daily_returns_1y.png")
    fig_monthly_returns(rm, tickers, FIG / "monthly_returns.png")
    fig_capm(cap, rm, rf["rf"], FIG / "capm.png")
    fig_var(v5, FIG / "var_5y.png")

    # tabele
    c = cap.assign(alpha=cap.alpha_m.map(lambda x: f"{x*100:.2f}") + cap.alpha_p.map(stars),
                   beta_s=cap.beta.map(lambda x: f"{x:.2f}") + cap.beta_p.map(stars))
    write_tex("capm", to_latex(
        c[["ticker", "alpha", "beta_s", "beta_se", "r2", "n"]],
        ["Spółka", r"$\alpha$ (\% mies.)", r"$\beta$", "SE($\\beta$)", "$R^2$", "$n$"],
        {"beta_se": "{:.2f}", "r2": "{:.2f}", "n": "{:d}"}))
    a = ap.copy()
    cols = ["MKT", "BRENT", "TTF", "EURPLN", "D_YIELD"]
    for k in cols:
        a[k] = a[f"b_{k}"].map(lambda x: f"{x:.2f}") + a[f"p_{k}"].map(stars)
    write_tex("apt", to_latex(
        a[["ticker", *cols, "r2_adj"]],
        ["Spółka", "Rynek (WIG)", "Brent", "TTF", "EUR/PLN", r"$\Delta$ rent. 10Y", r"$R^2_{adj}$"],
        {"r2_adj": "{:,.2f}"}))
    for name, v in (("var_5y", v5), ("var_1y", v1)):
        write_tex(name, to_latex(
            v[["ticker", "n", "hist_95", "norm_95", "hist_99", "norm_99"]],
            ["Spółka", "$n$", "hist. 95\\%", "norm. 95\\%", "hist. 99\\%", "norm. 99\\%"],
            {k: "{:,.0f}" for k in ("hist_95", "norm_95", "hist_99", "norm_99")} | {"n": "{:d}"}))
    mv = moves.copy()
    mv["date"] = mv["date"].astype(str)
    write_tex("top_moves", to_latex(
        mv[["ticker", "date", "ret", "wig", "brent", "close"]],
        ["Spółka", "Data", "Zwrot", "WIG", "Brent", "Kurs"],
        {"ret": "{:+.1%}", "wig": "{:+.1%}", "brent": "{:+.1%}", "close": "{:,.2f}"}))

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
    print(ap.round(3).to_string(index=False))
    print(v5.round(0).to_string(index=False))
    print(moves.to_string(index=False))


if __name__ == "__main__":
    main()
