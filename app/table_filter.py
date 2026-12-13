"""Reusable per-column table filter: one multiselect per chosen column above a table.

`apply_filters` is pure (testable without Streamlit); `filter_frame` is the widget wrapper.
An empty selection means "all" for that column.
"""
import pandas as pd
import streamlit as st


def options_for(df: pd.DataFrame, column: str) -> list:
    """Sorted unique non-empty values of a column (the choices shown in the widget)."""
    values = df[column].dropna().unique().tolist()
    try:
        return sorted(values)
    except TypeError:  # mixed types: fall back to a stable text order
        return sorted(values, key=str)


def apply_filters(df: pd.DataFrame, selections: dict[str, list]) -> pd.DataFrame:
    """Keep rows whose value is in the selection of every column; empty selection = no filter."""
    mask = pd.Series(True, index=df.index)
    for column, chosen in selections.items():
        if chosen:
            mask &= df[column].isin(chosen)
    return df[mask]


def filter_frame(df: pd.DataFrame, columns: list[str], key: str,
                 labels: dict[str, str] | None = None) -> pd.DataFrame:
    """Show one multiselect per column (in one row) and return the filtered frame.

    `key` must be unique per table on the page; widget keys are `<key>_<column>`.
    `labels` maps a column to the text shown above its widget (default: the column name).
    """
    if not columns:
        return df
    selections = {}
    for slot, column in zip(st.columns(len(columns)), columns):
        selections[column] = slot.multiselect((labels or {}).get(column, column), options_for(df, column),
                                              key=f"{key}_{column}", placeholder="All")
    return apply_filters(df, selections)
