# hil/signal.py — signal name validation and DataFrame utilities
import pandas as pd
from typing import List


def ts(seconds: float) -> pd.Timedelta:
    """Convert float seconds to pd.Timedelta for DataFrame index slicing.

    ALWAYS use this when slicing capture DataFrames by time,
    because the index is timedelta64[ns] — direct float comparison raises TypeError.

    WRONG: df[df.index >= 0.5]
    RIGHT: df[df.index >= ts(0.5)]
    """
    return pd.Timedelta(seconds=seconds)


def validate_signal_names(signal_names: List[str]) -> List[str]:
    """Check that signal names have no subsystem prefix (e.g. 'Model.Signal').

    Returns list of invalid names (should be empty).
    """
    invalid = [s for s in signal_names if "." in s]
    return invalid


def slice_steady_state(df: pd.DataFrame, start_sec: float,
                       end_sec: float = None) -> pd.DataFrame:
    """Slice DataFrame to [start_sec, end_sec] using timedelta index."""
    mask = df.index >= ts(start_sec)
    if end_sec is not None:
        mask = mask & (df.index <= ts(end_sec))
    return df[mask]
