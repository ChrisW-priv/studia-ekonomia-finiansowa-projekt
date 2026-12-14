# ---
# jupyter:
#   jupytext:
#     text_representation:
#       extension: .py
#       format_name: percent
# ---

# %% [markdown]
# # Projekt zaliczeniowy – analiza 10 spółek energetycznych
#
# Raport (jupytext, format percent). TODO: uzupełnić po pobraniu danych – patrz `plan.md`.

# %%
import duckdb
import polars as pl

con = duckdb.connect("../data/db/duck.db", read_only=False)
