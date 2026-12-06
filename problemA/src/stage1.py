"""Stage 1 pair scorer inference (Section 9)."""
import pickle
import time
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np


def load_stage1(path: str | Path) -> Dict[str, object]:
    with open(path, "rb") as f:
        return pickle.load(f)


def predict_stage1(
    artifact: Dict[str, object],
    X: np.ndarray,
    prefilter_thr: float = 0.0005,
    single_model: bool = False,
    return_stats: bool = False,
):
    """Predict Stage 1 probabilities with per-model timing diagnostics."""
    models: List[object] = artifact["fold_models"]
    t0 = time.perf_counter()
    p0 = models[0].predict_proba(X)[:, 1].astype(np.float32, copy=False)
    t_m0 = time.perf_counter() - t0

    if single_model or len(models) == 1:
        stats = {
            "t_m0": t_m0,
            "t_rest": 0.0,
            "n_total": len(X),
            "n_kept_5avg": 0,
        }
        return (p0, stats) if return_stats else p0

    t1 = time.perf_counter()
    if prefilter_thr <= 0.0:
        preds = p0.copy()
        for m in models[1:]:
            preds += m.predict_proba(X)[:, 1].astype(np.float32, copy=False)
        preds /= float(len(models))
        n_kept = len(X)
    else:
        preds = p0.copy()
        keep = p0 >= prefilter_thr
        n_kept = int(keep.sum())
        if n_kept > 0:
            X_sub = X[keep]
            acc = p0[keep].copy()
            for m in models[1:]:
                acc += m.predict_proba(X_sub)[:, 1].astype(np.float32, copy=False)
            acc /= float(len(models))
            preds[keep] = acc
    t_rest = time.perf_counter() - t1

    stats = {
        "t_m0": t_m0,
        "t_rest": t_rest,
        "n_total": len(X),
        "n_kept_5avg": n_kept,
    }
    return (preds, stats) if return_stats else preds
