"""Train Stage 2 model on p1 + competition features (Section 10)."""
import pickle
from pathlib import Path

import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import average_precision_score, roc_auc_score

from src.stage2 import compute_competition_features
from train.train_stage1 import best_f1_over_grid

BASE_DIR = Path(__file__).resolve().parents[1]
CACHE_DIR = BASE_DIR / "train_cache"
ARTIFACTS_DIR = BASE_DIR / "artifacts"


def make_stage2_model(seed: int = 42) -> HistGradientBoostingClassifier:
    return HistGradientBoostingClassifier(
        max_depth=4,
        learning_rate=0.06,
        max_iter=200,
        l2_regularization=2.0,
        early_stopping=True,
        random_state=seed,
    )


def main():
    cands = np.load(CACHE_DIR / "candidates_cache.npz")
    s1 = np.load(CACHE_DIR / "stage1_preds.npz")

    a_idx = cands["a_idx"]
    b_idx = cands["b_idx"]
    is_sampled = cands["is_sampled"]
    y_smp = cands["y_sampled"]
    n_pos_total = int(cands["n_pos_total"][0])

    p1_all = s1["p1_all"]
    fold_id = s1["fold_id"]

    # Compute competition features over FULL candidate set before p1 filter
    X2_all = compute_competition_features(a_idx, b_idx, p1_all)
    X2_smp = X2_all[is_sampled]
    p1_smp = X2_smp[:, 0]

    keep_smp = p1_smp >= 0.01
    oof_p2 = np.zeros(len(y_smp), dtype=np.float32)
    fold_models = []

    for fold in range(5):
        tr_mask = (fold_id != fold) & keep_smp
        va_mask = (fold_id == fold) & keep_smp
        model = make_stage2_model(seed=100 + fold)
        model.fit(X2_smp[tr_mask], y_smp[tr_mask])
        if np.any(va_mask):
            oof_p2[va_mask] = model.predict_proba(X2_smp[va_mask])[:, 1].astype(np.float32)
        fold_models.append(model)

    final_model = make_stage2_model(seed=199)
    final_model.fit(X2_smp[keep_smp], y_smp[keep_smp])

    roc = roc_auc_score(y_smp, oof_p2)
    ap = average_precision_score(y_smp, oof_p2)
    f1_cand, t_cand, p_cand, r_cand = best_f1_over_grid(y_smp, oof_p2, int(y_smp.sum()))
    f1_all, t_all, p_all, r_all = best_f1_over_grid(y_smp, oof_p2, n_pos_total)

    print(f"Stage 2 OOF ROC-AUC: {roc:.5f} | PR-AUC: {ap:.5f}")
    print(f"Stage 2 OOF Best F1 (in-candidate): F1={f1_cand:.4f} (P={p_cand:.4f}, R={r_cand:.4f}) at t={t_cand:.2f}")
    print(f"Stage 2 OOF Best F1 (overall incl. blocker misses): F1={f1_all:.4f} (P={p_all:.4f}, R={r_all:.4f}) at t={t_all:.2f}")

    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
    with open(ARTIFACTS_DIR / "stage2.pkl", "wb") as f:
        pickle.dump({"fold_models": fold_models, "final_model": final_model}, f)
    print(f"Saved {ARTIFACTS_DIR / 'stage2.pkl'}")

    np.savez(CACHE_DIR / "stage2_preds.npz", oof_p2=oof_p2)
    print(f"Saved {CACHE_DIR / 'stage2_preds.npz'}")


if __name__ == "__main__":
    main()
