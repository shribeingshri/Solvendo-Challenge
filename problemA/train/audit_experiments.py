"""Phase 5 (registry_ref audit) and Phase 6 (Stage 1 feature-group ablation & leakage check)."""
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.model_selection import GroupKFold

from src.blocking import generate_candidates
from src.decide import apply_decisions, load_threshold_config
from src.features import FEATURE_NAMES, compute_features
from src.io_utils import load_register
from src.normalize import load_token_maps, normalize_dataframe
from src.stage1 import load_stage1, predict_stage1
from src.stage2 import compute_competition_features, load_stage2, predict_stage2
from train.train_stage1 import best_f1_over_grid, make_model
from train.train_stage2 import make_stage2_model

DATA_DIR = Path(__file__).resolve().parents[2] / "solvendo-problem-a"
BASE_DIR = Path(__file__).resolve().parents[1]
CACHE_DIR = BASE_DIR / "train_cache"
ARTIFACTS_DIR = BASE_DIR / "artifacts"

FEATURE_GROUPS = {
    "name": list(range(0, 20)),
    "legal_form": [20, 21, 22],
    "jurisdiction": [23, 24, 25],
    "city": [26, 27, 28, 29],
    "address": [30, 31, 32, 33, 34],
    "date": [35, 36, 37, 38, 39],
    "registry_ref": [40, 41, 63, 64],
    "retrieval": list(range(42, 51)),
    "record_flags": list(range(51, 63)),
}


def run_stage1_oof(X_smp: np.ndarray, y_smp: np.ndarray, groups: np.ndarray, n_pos_total: int):
    gkf = GroupKFold(n_splits=5)
    oof = np.zeros(len(y_smp), dtype=np.float32)
    fold_id = np.zeros(len(y_smp), dtype=np.int8)
    for fold, (tr, va) in enumerate(gkf.split(X_smp, y_smp, groups)):
        m = make_model(seed=42 + fold)
        m.fit(X_smp[tr], y_smp[tr])
        oof[va] = m.predict_proba(X_smp[va])[:, 1].astype(np.float32)
        fold_id[va] = fold
    roc = roc_auc_score(y_smp, oof)
    ap = average_precision_score(y_smp, oof)
    f1, t, p, r = best_f1_over_grid(y_smp, oof, n_pos_total)
    return roc, ap, f1, t, p, r, oof, fold_id


def main():
    cands = np.load(CACHE_DIR / "candidates_cache.npz")
    s1_preds = np.load(CACHE_DIR / "stage1_preds.npz")
    s2_preds = np.load(CACHE_DIR / "stage2_preds.npz")

    a_idx = cands["a_idx"]
    b_idx = cands["b_idx"]
    X = cands["X"]
    is_sampled = cands["is_sampled"]
    y_smp = cands["y_sampled"]
    n_pos_total = int(cands["n_pos_total"][0])

    X_smp = X[is_sampled]
    groups = a_idx[is_sampled]

    print("=== PHASE 5: REGISTRY_REF AUDIT ===")
    # 1. Current Stage 2 OOF
    f1_cur, t_cur, p_cur, r_cur = best_f1_over_grid(y_smp, s2_preds["oof_p2"], n_pos_total)
    fp_cur = int(((s2_preds["oof_p2"] >= t_cur) & (y_smp == 0)).sum())
    print(f"Current (with registry_ref): P={p_cur:.4f}, R={r_cur:.4f}, F1={f1_cur:.4f}, FP={fp_cur} (t={t_cur:.2f})")

    # 2. Without registry_ref features (retrain Stage 1 + Stage 2)
    keep_cols = [i for i in range(X.shape[1]) if i not in FEATURE_GROUPS["registry_ref"]]
    _, _, _, _, _, _, oof_p1_noref, fold_id = run_stage1_oof(X_smp[:, keep_cols], y_smp, groups, n_pos_total)
    # Approximate Stage 2 without ref using oof_p1_noref for sampled and existing p1 for unsampled
    p1_all_noref = s1_preds["p1_all"].copy()
    p1_all_noref[is_sampled] = oof_p1_noref
    X2_noref = compute_competition_features(a_idx, b_idx, p1_all_noref)[is_sampled]
    oof_p2_noref = np.zeros(len(y_smp), dtype=np.float32)
    keep_s2 = X2_noref[:, 0] >= 0.01
    for f in range(5):
        tr = (fold_id != f) & keep_s2
        va = (fold_id == f) & keep_s2
        m2 = make_stage2_model(seed=100 + f)
        m2.fit(X2_noref[tr], y_smp[tr])
        if np.any(va):
            oof_p2_noref[va] = m2.predict_proba(X2_noref[va])[:, 1].astype(np.float32)
    f1_nr, t_nr, p_nr, r_nr = best_f1_over_grid(y_smp, oof_p2_noref, n_pos_total)
    fp_nr = int(((oof_p2_noref >= t_nr) & (y_smp == 0)).sum())
    print(f"Retrained WITHOUT registry_ref features: P={p_nr:.4f}, R={r_nr:.4f}, F1={f1_nr:.4f}, FP={fp_nr} (t={t_nr:.2f})")

    # 3. Blanked registry_ref in BOTH input files at inference
    df_a = load_register(DATA_DIR / "register_a.csv")
    df_b = load_register(DATA_DIR / "register_b.csv")
    df_k = pd.read_csv(DATA_DIR / "sample_key.csv", dtype=str, keep_default_na=False)
    df_a["registry_ref"] = ""
    df_b["registry_ref"] = ""
    tm, cm = load_token_maps(ARTIFACTS_DIR / "token_maps.json")
    na_b = normalize_dataframe(df_a, tm, cm)
    nb_b = normalize_dataframe(df_b, tm, cm)
    cands_b = generate_candidates(na_b, nb_b)
    X_b, _ = compute_features(na_b, nb_b, cands_b)
    s1_art = load_stage1(ARTIFACTS_DIR / "stage1.pkl")
    s2_art = load_stage2(ARTIFACTS_DIR / "stage2.pkl")
    cfg = load_threshold_config(ARTIFACTS_DIR / "threshold.json")
    p1_b = predict_stage1(s1_art, X_b)
    p2_b = predict_stage2(s2_art, cands_b["a_idx"], cands_b["b_idx"], p1_b)
    preds_b = apply_decisions(
        cands_b["a_idx"], cands_b["b_idx"], p2_b,
        na_b["record_id"], nb_b["record_id"],
        threshold=cfg["threshold"],
        enforce_b_ownership=cfg["enforce_b_ownership"],
        cap_per_a=cfg["cap_per_a"],
    )
    smp_a_rids = set(df_k["a_record_id"].str.strip())
    pos_set = {(r["a_record_id"].strip(), r["b_record_id"].strip()) for _, r in df_k.iterrows() if r["b_record_id"].strip()}
    pred_smp_b = {(a, b) for a, b in preds_b if a in smp_a_rids}
    tp_b = len(pred_smp_b & pos_set)
    fp_b = len(pred_smp_b - pos_set)
    p_b = tp_b / (tp_b + fp_b) if (tp_b + fp_b) > 0 else 0.0
    r_b = tp_b / len(pos_set)
    f1_b = 2 * p_b * r_b / (p_b + r_b) if (p_b + r_b) > 0 else 0.0
    print(f"Blanked registry_ref at inference: P={p_b:.4f}, R={r_b:.4f}, F1={f1_b:.4f}, TP={tp_b}, FP={fp_b}")

    print("\n=== PHASE 6: STAGE 1 FEATURE-GROUP ABLATION ===")
    roc_full, ap_full, f1_full, _, p_full, r_full, _, _ = run_stage1_oof(X_smp, y_smp, groups, n_pos_total)
    print(f"| Group Removed | ROC-AUC | PR-AUC | F1 (overall) | P | R |")
    print(f"|---|---:|---:|---:|---:|---:|")
    print(f"| None (Full 65 features) | {roc_full:.5f} | {ap_full:.5f} | {f1_full:.4f} | {p_full:.4f} | {r_full:.4f} |")
    for gname, cols in FEATURE_GROUPS.items():
        rem = [i for i in range(X.shape[1]) if i not in cols]
        roc, ap, f1, _, p, r, _, _ = run_stage1_oof(X_smp[:, rem], y_smp, groups, n_pos_total)
        print(f"| -{gname} | {roc:.5f} | {ap:.5f} | {f1:.4f} | {p:.4f} | {r:.4f} |")


if __name__ == "__main__":
    main()
