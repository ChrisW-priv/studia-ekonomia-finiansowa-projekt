# ---
# jupyter:
#   jupytext:
#     text_representation:
#       extension: .py
#       format_name: percent
#       format_version: '1.3'
#       jupytext_version: 1.19.8
#   kernelspec:
#     display_name: Python 3 (ipykernel)
#     language: python
#     name: python3
# ---

# %% [markdown]
# # Projekt zaliczeniowy – analiza 10 spółek energetycznych
#
# Autorzy: patrz `report/src/authors.tex`. Stan prac: `plan.md`.
#
# ## 1. Dane i okres analizy
#
# - Źródła: Yahoo Finance (10 spółek; CEZ = Praga, CEZ.PR przeliczony na PLN; Brent, TTF, EUR/PLN),
#   stooq (WIG, WIG20, rentowność 10Y = stopa wolna od ryzyka i czynnik APT).
# - Ceny dzienne; stopy zwrotu z kursów skorygowanych o dywidendy (`adj_close`).
#   Wiersze z zerowym wolumenem (puste sesje Yahoo, zawieszenie CLC) są pomijane.
# - **Okres analizy: 5 lat, pełne miesiące – od 2021-12-01 do 2026-11-30 włącznie**
#   (widok `prices_5y`).
# - Pełna treść opisowa (rynki, sektory, spółki, ESG, wnioski) jest w wersji PDF: `report/Raport.pdf`.

# %%
import duckdb
import polars as pl

con = duckdb.connect("../data/db/duck.db", read_only=True)

# %%
overview = con.sql("""
    SELECT i.ticker, i.name, i.kind, count(*) AS n_days,
           min(p.date) AS first_date, max(p.date) AS last_date
    FROM prices_5y p JOIN instruments i USING (ticker)
    GROUP BY ALL ORDER BY kind DESC, ticker
""").pl()
overview

# %% [markdown]
# ## 2. Rynki i sektory
# Opis w PDF: `report/src/markets.tex`.

# %% [markdown]
# ## 3. Charakterystyka spółek
# Opis i tabela danych finansowych w PDF: `report/src/companies.tex`.

# %% [markdown]
# ## 4. Stopy zwrotu
#
# Widoki `returns_daily` (dzienne) i `returns_monthly` (60 miesięcy). Wykresy: `report/figures/`.

# %%
import analysis as an
from IPython.display import Image

st = an.stocks(con)
tickers = an.report_order(list(st.ticker))
rd, rm = an.daily_returns(con), an.monthly_returns(con)
rf = an.monthly_rf(con, rm.index)
px = con.sql("SELECT ticker, date, close, adj_close, volume FROM prices").df()
closes = px.pivot(index="date", columns="ticker", values="close")
adj = px.pivot(index="date", columns="ticker", values="adj_close")
volume = px.pivot(index="date", columns="ticker", values="volume")
moves = an.top_moves(rd, adj, closes, tickers, volume=volume)

# %%
an.fig_monthly_returns(rm, tickers, an.FIG / "monthly_returns.png")
Image(an.FIG / "monthly_returns.png")

# %%
an.fig_prices_1y(con, tickers, moves, an.FIG / "prices_1y.png")
Image(an.FIG / "prices_1y.png")

# %% [markdown]
# Największe dzienne ruchy w ostatnim roku (wraz z WIG i Brent z tego dnia) – do wyjaśnienia:

# %%
pl.from_pandas(moves)

# %% [markdown]
# ## 5. CAPM i APT
#
# Dane miesięczne (60 obs.), rynek = WIG, stopa wolna od ryzyka = rentowność 10Y z końca poprzedniego miesiąca (/12).

# %%
cap = an.capm(rm, rf["rf"], tickers)
pl.from_pandas(cap)

# %%
ap = an.apt(rm, rf, tickers)
pl.from_pandas(ap)

# %% [markdown]
# ## 6. Event study
# Model rynkowy, okno estymacji [-250, -31], zdarzenia: 24.02.2022 (inwazja Rosji na Ukrainę) i 28.02.2026 (wojna na Bliskim Wschodzie – Iran; t0 = 2.03.2026).

# %%
import event_study as es

rd_es = es.returns(con)
res = {ev: es.study(rd_es, ev, tickers) for ev in es.EVENTS}
for ev, (ar, car, t0) in res.items():
    print(es.EVENTS[ev], "t0 =", t0.date())
    display(car.pivot(index="ticker", columns="window", values="car").mul(100).round(1))
    display(es.caar_tests(car).round(3))

# %% [markdown]
# ## 7. VaR 95% i 99% (portfel 100 000)

# %%
pl.from_pandas(an.var_table(rd, tickers))

# %%
pl.from_pandas(an.var_table(rd, tickers, an.ONE_YEAR_START))

# %% [markdown]
# ## 8. ESG
# Oceny ESG zebrane ręcznie (MSCI, Sustainalytics, CDP, S&P, Notoria) – tabela i opis w PDF
# (`report/src/analysis.tex`, sekcja ESG).
