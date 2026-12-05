"""Stage 2 competition features and scorer (Section 10)."""
import pickle
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np


STAGE2_FEATURE_NAMES = [
    "p1",
    "b_best_other",
    "b_gap",
    "b_rank",
    "b_n_high",
    "a_rank",
    "a_top",
    "a_gap",
    "a_n_high",
    "a_second",
]


def _group_stats(group_id: np.ndarray, p1: np.ndarray) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Compute per-pair (rank, top1, top2, best_other, n_high) within each group_id."""
    m = len(p1)
    rank = np.zeros(m, dtype=np.float32)
    top1 = np.zeros(m, dtype=np.float32)
    top2 = np.zeros(m, dtype=np.float32)
    best_other = np.zeros(m, dtype=np.float32)
    n_high = np.zeros(m, dtype=np.float32)

    if m == 0:
        return rank, top1, top2, best_other, n_high

    order = np.lexsort((-p1, group_id))
    g_sorted = group_id[order]
    p_sorted = p1[order]

    changes = np.flatnonzero(np.diff(g_sorted)) + 1
    starts = np.concatenate(([0], changes))
    ends = np.concatenate((changes, [m]))

    # Vectorized rank within group
    idx_in_sorted = np.arange(m, dtype=np.int32)
    group_start_per_elem = np.repeat(starts, ends - starts)
    rank_sorted = (idx_in_sorted - group_start_per_elem + 1).astype(np.float32)

    t1_per_grp = p_sorted[starts]
    lengths = ends - starts
    t2_per_grp = np.where(lengths > 1, p_sorted[np.minimum(starts + 1, m - 1)], 0.0).astype(np.float32)

    high_flags = (p_sorted >= 0.5).astype(np.int32)
    # Prefix sum for fast group sum of high_flags
    csum = np.concatenate(([0], np.cumsum(high_flags)))
    nh_per_grp = (csum[ends] - csum[starts]).astype(np.float32)

    t1_sorted = np.repeat(t1_per_grp, lengths)
    t2_sorted = np.repeat(t2_per_grp, lengths)
    nh_sorted = np.repeat(nh_per_grp, lengths)
    bo_sorted = np.where(rank_sorted == 1.0, t2_sorted, t1_sorted)

    rank[order] = rank_sorted
    top1[order] = t1_sorted
    top2[order] = t2_sorted
    best_other[order] = bo_sorted
    n_high[order] = nh_sorted
    return rank, top1, top2, best_other, n_high


def compute_competition_features(
    a_idx: np.ndarray, b_idx: np.ndarray, p1: np.ndarray
) -> np.ndarray:
    """Compute Stage 2 feature matrix (p1 + 9 competition features) over full candidate set."""
    m = len(p1)
    X2 = np.zeros((m, 10), dtype=np.float32)
    if m == 0:
        return X2

    b_rank, _, _, b_best_other, b_n_high = _group_stats(b_idx, p1)
    a_rank, a_top, a_second, _, a_n_high = _group_stats(a_idx, p1)

    X2[:, 0] = p1
    X2[:, 1] = b_best_other
    X2[:, 2] = p1 - b_best_other
    X2[:, 3] = b_rank
    X2[:, 4] = b_n_high
    X2[:, 5] = a_rank
    X2[:, 6] = a_top
    X2[:, 7] = p1 - a_top
    X2[:, 8] = a_n_high
    X2[:, 9] = a_second
    return X2


def load_stage2(path: str | Path) -> Dict[str, object]:
    with open(path, "rb") as f:
        return pickle.load(f)


def predict_stage2(
    artifact: Dict[str, object],
    a_idx: np.ndarray,
    b_idx: np.ndarray,
    p1: np.ndarray,
    p1_min: float = 0.01,
) -> np.ndarray:
    """Compute competition features on full set, filter p1 >= p1_min, and score with Stage 2."""
    X2 = compute_competition_features(a_idx, b_idx, p1)
    p2 = np.zeros(len(p1), dtype=np.float32)
    keep = p1 >= p1_min
    if not np.any(keep):
        return p2
    X2_keep = X2[keep]
    models: List[object] = artifact["fold_models"]
    preds = np.zeros(len(X2_keep), dtype=np.float32)
    for m in models:
        preds += m.predict_proba(X2_keep)[:, 1].astype(np.float32, copy=False)
    preds /= float(len(models))
    p2[keep] = preds
    return p2
