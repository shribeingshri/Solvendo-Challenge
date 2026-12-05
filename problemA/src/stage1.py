"""Stage 1 pair scorer inference (Section 9)."""
import pickle
from pathlib import Path
from typing import Dict, List

import numpy as np


def load_stage1(path: str | Path) -> Dict[str, object]:
    with open(path, "rb") as f:
        return pickle.load(f)


def predict_stage1(artifact: Dict[str, object], X: np.ndarray) -> np.ndarray:
    """Average predicted probabilities across the 5 fold models."""
    models: List[object] = artifact["fold_models"]
    preds = np.zeros(len(X), dtype=np.float32)
    for m in models:
        preds += m.predict_proba(X)[:, 1].astype(np.float32, copy=False)
    preds /= float(len(models))
    return preds
