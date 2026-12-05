"""Tune decision threshold on Stage 2 OOF predictions (Section 11)."""
import json
from pathlib import Path

import numpy as np

from train.train_stage1 import best_f1_over_grid

BASE_DIR = Path(__file__).resolve().parents[1]
CACHE_DIR = BASE_DIR / "train_cache"
ARTIFACTS_DIR = BASE_DIR / "artifacts"


def main():
    cands = np.load(CACHE_DIR / "candidates_cache.npz")
    s2 = np.load(CACHE_DIR / "stage2_preds.npz")

    y_smp = cands["y_sampled"]
    n_pos_total = int(cands["n_pos_total"][0])
    oof_p2 = s2["oof_p2"]

    best_f1, best_t, best_p, best_r = best_f1_over_grid(y_smp, oof_p2, n_pos_total)

    cfg = {
        "threshold": round(best_t, 2),
        "enforce_b_ownership": False,
        "ownership_note": "Skipped per Section 11: Phase 0 item 5 found 2 B rows mapped to >1 A row.",
        "cap_per_a": 5,
        "cap_note": "Enabled per Section 11: Phase 0 item 4 found max 3 matches per A row.",
        "oof_f1_at_threshold": round(best_f1, 6),
        "oof_precision_at_threshold": round(best_p, 6),
        "oof_recall_at_threshold": round(best_r, 6),
    }

    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
    out_path = ARTIFACTS_DIR / "threshold.json"
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)
    print(f"Tuned threshold={cfg['threshold']:.2f} -> OOF F1={best_f1:.4f} (P={best_p:.4f}, R={best_r:.4f})")
    print(f"Saved {out_path}")


if __name__ == "__main__":
    main()
