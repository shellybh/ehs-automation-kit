"""Pure filtering logic of app/table_filter.py (no Streamlit)."""
import pandas as pd

from app.table_filter import apply_filters, options_for

DF = pd.DataFrame({"role": ["A", "B", "A", "C"], "status": ["x", "x", "y", None]})


def test_empty_selection_keeps_everything():
    assert len(apply_filters(DF, {"role": [], "status": []})) == 4


def test_one_column_filter():
    assert list(apply_filters(DF, {"role": ["A"]}).index) == [0, 2]


def test_columns_combine_with_and():
    assert list(apply_filters(DF, {"role": ["A", "B"], "status": ["x"]}).index) == [0, 1]


def test_no_match_gives_empty_frame_with_columns():
    out = apply_filters(DF, {"role": ["Z"]})
    assert out.empty and list(out.columns) == ["role", "status"]


def test_options_are_sorted_unique_without_empty():
    assert options_for(DF, "role") == ["A", "B", "C"]
    assert options_for(DF, "status") == ["x", "y"]
