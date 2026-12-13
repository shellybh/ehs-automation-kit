"""Readable values for tables: the rules keep raw codes, only the displayed copy is relabelled."""
import pandas as pd


def relabel(frame: pd.DataFrame, value_labels: dict[str, dict]) -> pd.DataFrame:
    """A copy with each listed column's codes replaced by their label; unknown codes stay as they are."""
    frame = frame.copy()
    for column, names in value_labels.items():
        if column in frame:
            frame[column] = frame[column].map(lambda v, n=names: n.get(v, v))
    return frame
