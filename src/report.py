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
# - Źródła: Yahoo Finance (9 spółek), stooq (CEZ, WIG, WIG20, rentowność 10-letnich obligacji PL).
# - Ceny zamknięcia, dzienne. Baza: DuckDB (`data/db/duck.db`).
# - **Okres analizy: 5 lat, pełne miesiące – od 2021-12-01 do 2026-11-30 włącznie**
#   (widok `prices_5y`).
# - Uwaga: cena CEZ ze stooq jest skorygowana o dywidendy.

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
# TODO

# %% [markdown]
# ## 3. Charakterystyka spółek
# TODO

# %% [markdown]
# ## 4. Stopy zwrotu
#
# Widoki `returns_daily` (dzienne) i `returns_monthly` (60 miesięcy). Wykresy: `report/figures/`.

# %%
import analysis as an
from IPython.display import Image

st = an.stocks(con)
tickers = list(st.ticker)
rd, rm = an.daily_returns(con), an.monthly_returns(con)
rf = an.monthly_rf(con, rm.index)
closes = con.sql("SELECT ticker, date, close FROM prices").df().pivot(index="date", columns="ticker", values="close")
moves = an.top_moves(rd, closes, tickers)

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
# Dane miesięczne (60 obs.), rynek = WIG, stopa wolna od ryzyka = rentowność 10Y PL (ostatnia wartość w miesiącu, stooq).

# %%
cap = an.capm(rm, rf["rf"], tickers)
pl.from_pandas(cap)

# %%
ap = an.apt(rm, rf, tickers)
pl.from_pandas(ap)

# %% [markdown]
# ## 6. Event study
# TODO

# %% [markdown]
# ## 7. VaR 95% i 99% (portfel 100 000)

# %%
pl.from_pandas(an.var_table(rd, tickers))

# %%
pl.from_pandas(an.var_table(rd, tickers, an.ONE_YEAR_START))

# %% [markdown]
# ## 8. ESG
# TODO
