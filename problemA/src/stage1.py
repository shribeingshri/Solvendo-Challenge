"""Stage 1 pair scorer inference (Section 9)."""
import pickle
from pathlib import Path
from typing import Dict, List

import numpy as np


def load_stage1(path: str | Path) -> Dict[str, object]:
    with open(path, "rb") as f:
        return pickle.load(f)


def predict_stage1(
    artifact: Dict[str, object],
    X: np.ndarray,
    prefilter_thr: float = 0.0005,
    single_model: bool = False,
) -> np.ndarray:
    """Predict Stage 1 probabilities.

    Runs fold_models[0] first; if single_model is False, averages all 5 fold
    models on pairs where fold_models[0] >= prefilter_thr (which preserves all
    pairs near Stage 2's p1 >= 0.01 cutoff at ~4.4x lower runtime).
    """
    models: List[object] = artifact["fold_models"]
    p0 = models[0].predict_proba(X)[:, 1].astype(np.float32, copy=False)
    if single_model or len(models) == 1:
        return p0

    if prefilter_thr <= 0.0:
        preds = p0.copy()
        for m in models[1:]:
            preds += m.predict_proba(X)[:, 1].astype(np.float32, copy=False)
        preds /= float(len(models))
        return preds

    preds = p0.copy()
    keep = p0 >= prefilter_thr
    if np.any(keep):
        X_sub = X[keep]
        acc = p0[keep].copy()
        for m in models[1:]:
            acc += m.predict_proba(X_sub)[:, 1].astype(np.float32, copy=False)
        acc /= float(len(models))
        preds[keep] = acc
    return preds
