"""Decision layer: thresholding, optional ownership, per-A cap (Section 11)."""
import json
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np


def load_threshold_config(path: str | Path) -> Dict[str, object]:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def apply_decisions(
    a_idx: np.ndarray,
    b_idx: np.ndarray,
    p2: np.ndarray,
    record_ids_a: List[str],
    record_ids_b: List[str],
    threshold: float,
    enforce_b_ownership: bool = False,
    cap_per_a: int | None = 5,
) -> List[Tuple[str, str]]:
    """Apply threshold, optional B-ownership, and optional per-A cap; return (a_id, b_id) pairs."""
    keep = np.flatnonzero(p2 >= threshold)
    if len(keep) == 0:
        return []

    sel_a = a_idx[keep]
    sel_b = b_idx[keep]
    sel_p = p2[keep]

    # Sort descending by p2, breaking ties deterministically
    order = np.lexsort((sel_b, sel_a, -sel_p))
    sel_a = sel_a[order]
    sel_b = sel_b[order]

    seen_b = set()
    a_counts: Dict[int, int] = {}
    seen_pairs = set()
    out: List[Tuple[str, str]] = []

    for ai, bi in zip(sel_a.tolist(), sel_b.tolist()):
        if enforce_b_ownership:
            if bi in seen_b:
                continue
        if cap_per_a is not None:
            cnt = a_counts.get(ai, 0)
            if cnt >= cap_per_a:
                continue
        aid = record_ids_a[ai]
        bid = record_ids_b[bi]
        if (aid, bid) in seen_pairs:
            continue
        seen_pairs.add((aid, bid))
        if enforce_b_ownership:
            seen_b.add(bi)
        if cap_per_a is not None:
            a_counts[ai] = a_counts.get(ai, 0) + 1
        out.append((aid, bid))

    out.sort()
    return out
