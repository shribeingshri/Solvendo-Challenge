"""Train Stage 1 HistGradientBoostingClassifier with 5-fold GroupKFold (Section 9)."""
import pickle
from pathlib import Path

import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.model_selection import GroupKFold

BASE_DIR = Path(__file__).resolve().parents[1]
CACHE_DIR = BASE_DIR / "train_cache"
ARTIFACTS_DIR = BASE_DIR / "artifacts"


def make_model(seed: int = 42) -> HistGradientBoostingClassifier:
    return HistGradientBoostingClassifier(
        max_depth=6,
        learning_rate=0.08,
        max_iter=300,
        l2_regularization=1.0,
        early_stopping=True,
        random_state=seed,
    )


def best_f1_over_grid(y_true: np.ndarray, probs: np.ndarray, n_pos_total: int):
    best_f1, best_t, best_p, best_r = 0.0, 0.5, 0.0, 0.0
    for t in np.arange(0.20, 0.91, 0.01):
        pred = probs >= t
        tp = int((pred & (y_true == 1)).sum())
        fp = int((pred & (y_true == 0)).sum())
        prec = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        rec = tp / n_pos_total if n_pos_total > 0 else 0.0
        f1 = 2 * prec * rec / (prec + rec) if (prec + rec) > 0 else 0.0
        if f1 > best_f1:
            best_f1, best_t, best_p, best_r = f1, float(t), prec, rec
    return best_f1, best_t, best_p, best_r


def main():
    data = np.load(CACHE_DIR / "candidates_cache.npz")
    a_idx = data["a_idx"]
    X = data["X"]
    is_sampled = data["is_sampled"]
    y_smp = data["y_sampled"]
    n_pos_total = int(data["n_pos_total"][0])

    X_smp = X[is_sampled]
    groups = a_idx[is_sampled]

    gkf = GroupKFold(n_splits=5)
    oof_p1 = np.zeros(len(y_smp), dtype=np.float32)
    fold_id = np.zeros(len(y_smp), dtype=np.int8)
    fold_models = []

    for fold, (tr_idx, va_idx) in enumerate(gkf.split(X_smp, y_smp, groups)):
        model = make_model(seed=42 + fold)
        model.fit(X_smp[tr_idx], y_smp[tr_idx])
        oof_p1[va_idx] = model.predict_proba(X_smp[va_idx])[:, 1].astype(np.float32)
        fold_id[va_idx] = fold
        fold_models.append(model)

    final_model = make_model(seed=99)
    final_model.fit(X_smp, y_smp)

    roc = roc_auc_score(y_smp, oof_p1)
    ap = average_precision_score(y_smp, oof_p1)
    f1_cand, t_cand, p_cand, r_cand = best_f1_over_grid(y_smp, oof_p1, int(y_smp.sum()))
    f1_all, t_all, p_all, r_all = best_f1_over_grid(y_smp, oof_p1, n_pos_total)

    print(f"Stage 1 OOF ROC-AUC: {roc:.5f} | PR-AUC: {ap:.5f}")
    print(f"Stage 1 OOF Best F1 (in-candidate): F1={f1_cand:.4f} (P={p_cand:.4f}, R={r_cand:.4f}) at t={t_cand:.2f}")
    print(f"Stage 1 OOF Best F1 (overall incl. blocker misses): F1={f1_all:.4f} (P={p_all:.4f}, R={r_all:.4f}) at t={t_all:.2f}")

    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
    with open(ARTIFACTS_DIR / "stage1.pkl", "wb") as f:
        pickle.dump({"fold_models": fold_models, "final_model": final_model}, f)
    print(f"Saved {ARTIFACTS_DIR / 'stage1.pkl'}")

    # Score all candidates using averaged fold models for unsampled rows, OOF for sampled rows
    unsampled_mask = ~is_sampled
    p1_all = np.zeros(len(X), dtype=np.float32)
    p1_all[is_sampled] = oof_p1
    if np.any(unsampled_mask):
        X_unsmp = X[unsampled_mask]
        preds = np.zeros(len(X_unsmp), dtype=np.float32)
        for m in fold_models:
            preds += m.predict_proba(X_unsmp)[:, 1].astype(np.float32)
        preds /= float(len(fold_models))
        p1_all[unsampled_mask] = preds

    np.savez(
        CACHE_DIR / "stage1_preds.npz",
        oof_p1=oof_p1,
        fold_id=fold_id,
        p1_all=p1_all,
    )
    print(f"Saved {CACHE_DIR / 'stage1_preds.npz'}")


if __name__ == "__main__":
    main()
