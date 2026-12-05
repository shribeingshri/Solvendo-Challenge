"""I/O utilities for Problem A."""
import csv
from pathlib import Path
from typing import Iterable, Tuple

import pandas as pd


REQUIRED_COLS = [
    "record_id",
    "name",
    "jurisdiction",
    "city",
    "address_line",
    "incorporated",
    "registry_ref",
]


def load_register(path: str | Path) -> pd.DataFrame:
    """Load a register CSV as strings, preserving empty fields and leading zeros."""
    path = Path(path)
    for enc in ("utf-8-sig", "utf-8", "latin-1"):
        try:
            df = pd.read_csv(
                path,
                dtype=str,
                keep_default_na=False,
                na_filter=False,
                encoding=enc,
            )
            break
        except UnicodeDecodeError:
            continue
    else:
        raise ValueError(f"Could not decode {path} with utf-8 or latin-1")

    df.columns = [c.strip() for c in df.columns]
    for col in REQUIRED_COLS:
        if col not in df.columns:
            df[col] = ""
    return df[REQUIRED_COLS]


def write_matches(path: str | Path, pairs: Iterable[Tuple[str, str]]) -> int:
    """Write matched (a_record_id, b_record_id) pairs to CSV without header."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f, lineterminator="\n")
        for a_id, b_id in pairs:
            writer.writerow([a_id, b_id])
            count += 1
    return count
