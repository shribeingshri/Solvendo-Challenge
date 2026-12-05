"""Full evaluation protocol (Section 12)."""
import json
import random
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from src.blocking import generate_candidates
from src.decide import apply_decisions, load_threshold_config
from src.features import compute_features
from src.io_utils import load_register
from src.normalize import load_token_maps, normalize_dataframe
from src.stage1 import load_stage1, predict_stage1
from src.stage2 import load_stage2, predict_stage2
from train.train_stage1 import best_f1_over_grid

DATA_DIR = Path(__file__).resolve().parents[2] / "solvendo-problem-a"
BASE_DIR = Path(__file__).resolve().parents[1]
CACHE_DIR = BASE_DIR / "train_cache"
ARTIFACTS_DIR = BASE_DIR / "artifacts"


def corrupt_dataframe(df: pd.DataFrame, seed: int = 123) -> pd.DataFrame:
    """Create a corrupted copy with extra random typos and dropped city/address."""
    rng = random.Random(seed)
    out = df.copy()
    names = out["name"].tolist()
    cities = out["city"].tolist()
    addrs = out["address_line"].tolist()

    for i in range(len(out)):
        if cities[i] and rng.random() < 0.20:
            cities[i] = ""
        if addrs[i] and rng.random() < 0.20:
            addrs[i] = ""
        nm = names[i]
        if len(nm) > 6 and rng.random() < 0.15:
            pos = rng.randint(1, len(nm) - 2)
            # swap adjacent chars or drop a char
            if rng.random() < 0.5:
                nm = nm[:pos] + nm[pos + 1] + nm[pos] + nm[pos + 2 :]
            else:
                nm = nm[:pos] + nm[pos + 1 :]
            names[i] = nm

    out["name"] = names
    out["city"] = cities
    out["address_line"] = addrs
    return out


def run_candidate_recall():
    cands = np.load(CACHE_DIR / "candidates_cache.npz")
    y_smp = cands["y_sampled"]
    n_pos_total = int(cands["n_pos_total"][0])
    hits = int(y_smp.sum())
    print(f"Candidate recall: {hits}/{n_pos_total} = {hits/n_pos_total:.4f}")


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "candidate_recall":
        run_candidate_recall()
        return

    lines = []
    def log(s=""):
        print(s)
        lines.append(s)

    cands = np.load(CACHE_DIR / "candidates_cache.npz")
    s1 = np.load(CACHE_DIR / "stage1_preds.npz")
    s2 = np.load(CACHE_DIR / "stage2_preds.npz")

    a_idx = cands["a_idx"]
    b_idx = cands["b_idx"]
    is_sampled = cands["is_sampled"]
    y_smp = cands["y_sampled"]
    n_pos_total = int(cands["n_pos_total"][0])
    fold_id = s1["fold_id"]
    oof_p2 = s2["oof_p2"]
    a_smp = a_idx[is_sampled]

    df_a = load_register(DATA_DIR / "register_a.csv")
    df_b = load_register(DATA_DIR / "register_b.csv")
    df_k = pd.read_csv(DATA_DIR / "sample_key.csv", dtype=str, keep_default_na=False)
    a_map = {rid: i for i, rid in enumerate(df_a["record_id"])}
    b_map = {rid: i for i, rid in enumerate(df_b["record_id"])}

    # Count positives per fold (including blocker misses!)
    a_to_pos_count = {}
    zero_match_a_ids = set()
    for _, r in df_k.iterrows():
        aid = r["a_record_id"].strip()
        bid = r["b_record_id"].strip()
        a_to_pos_count.setdefault(aid, 0)
        if bid:
            a_to_pos_count[aid] += 1
    for aid, cnt in a_to_pos_count.items():
        if cnt == 0:
            zero_match_a_ids.add(a_map[aid])

    # Map each sampled a_idx to its fold_id
    a_to_fold = {}
    for ai, f in zip(a_smp.tolist(), fold_id.tolist()):
        a_to_fold[ai] = f

    # 1. Candidate recall
    hits = int(y_smp.sum())
    log("# Evaluation Report\n")
    log("## 1. Candidate Recall")
    log(f"- Candidate recall on sampled A rows: {hits} / {n_pos_total} = {hits / n_pos_total:.4f}")

    # 2. Nested 5-fold CV for threshold tuning + F1
    log("\n## 2. Nested 5-Fold CV (Threshold tuned on 4 folds, evaluated on 5th)")
    fold_metrics = []
    for f in range(5):
        tr_mask = fold_id != f
        va_mask = fold_id == f
        # Total positives in train folds and val fold
        pos_tr = sum(
            cnt for aid, cnt in a_to_pos_count.items()
            if a_to_fold.get(a_map[aid], -1) != f
        )
        pos_va = sum(
            cnt for aid, cnt in a_to_pos_count.items()
            if a_to_fold.get(a_map[aid], -1) == f
        )
        _, t_f, _, _ = best_f1_over_grid(y_smp[tr_mask], oof_p2[tr_mask], pos_tr)
        pred_va = oof_p2[va_mask] >= t_f
        tp = int((pred_va & (y_smp[va_mask] == 1)).sum())
        fp = int((pred_va & (y_smp[va_mask] == 0)).sum())
        prec = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        rec = tp / pos_va if pos_va > 0 else 0.0
        f1 = 2 * prec * rec / (prec + rec) if (prec + rec) > 0 else 0.0
        fold_metrics.append((t_f, prec, rec, f1))
        log(f"- Fold {f}: t={t_f:.2f}, Precision={prec:.4f}, Recall={rec:.4f}, F1={f1:.4f}")

    mean_p = float(np.mean([m[1] for m in fold_metrics]))
    mean_r = float(np.mean([m[2] for m in fold_metrics]))
    mean_f1 = float(np.mean([m[3] for m in fold_metrics]))
    log(f"- **Nested CV Mean**: Precision={mean_p:.4f}, Recall={mean_r:.4f}, F1={mean_f1:.4f}")

    # 3. Unmatched-row check
    cfg = load_threshold_config(ARTIFACTS_DIR / "threshold.json")
    t_tuned = cfg["threshold"]
    pred_pos_mask = oof_p2 >= t_tuned
    zero_match_fp_pairs = int(
        sum(
            1
            for ai, pred in zip(a_smp.tolist(), pred_pos_mask.tolist())
            if pred and ai in zero_match_a_ids
        )
    )
    zero_match_fp_rows = len(
        {
            ai
            for ai, pred in zip(a_smp.tolist(), pred_pos_mask.tolist())
            if pred and ai in zero_match_a_ids
        }
    )
    log("\n## 3. Unmatched-Row Check (920 sampled A rows with 0 true matches)")
    log(f"- Sampled A rows with 0 true matches that received >=1 false positive prediction: {zero_match_fp_rows} / {len(zero_match_a_ids)} ({zero_match_fp_rows / len(zero_match_a_ids) * 100:.2f}%)")
    log(f"- Total false positive pairs on zero-match A rows: {zero_match_fp_pairs}")

    # 4. Robustness check on corrupted copy
    log("\n## 4. Robustness Check (Corrupted A & B: 15% name typos, 20% dropped city/address)")
    df_a_corr = corrupt_dataframe(df_a, seed=123)
    df_b_corr = corrupt_dataframe(df_b, seed=456)
    tm, cm = load_token_maps(ARTIFACTS_DIR / "token_maps.json")
    na_c = normalize_dataframe(df_a_corr, tm, cm)
    nb_c = normalize_dataframe(df_b_corr, tm, cm)
    cands_c = generate_candidates(na_c, nb_c)
    X_c, _ = compute_features(na_c, nb_c, cands_c)

    s1_art = load_stage1(ARTIFACTS_DIR / "stage1.pkl")
    s2_art = load_stage2(ARTIFACTS_DIR / "stage2.pkl")
    p1_c = predict_stage1(s1_art, X_c)
    p2_c = predict_stage2(s2_art, cands_c["a_idx"], cands_c["b_idx"], p1_c)

    preds_c = apply_decisions(
        cands_c["a_idx"],
        cands_c["b_idx"],
        p2_c,
        na_c["record_id"],
        nb_c["record_id"],
        threshold=t_tuned,
        enforce_b_ownership=cfg["enforce_b_ownership"],
        cap_per_a=cfg["cap_per_a"],
    )

    sampled_a_rids = set(a_to_pos_count.keys())
    pos_set = {
        (r["a_record_id"].strip(), r["b_record_id"].strip())
        for _, r in df_k.iterrows()
        if r["b_record_id"].strip()
    }
    pred_smp_c = {(a, b) for a, b in preds_c if a in sampled_a_rids}
    tp_c = len(pred_smp_c & pos_set)
    fp_c = len(pred_smp_c - pos_set)
    p_c = tp_c / (tp_c + fp_c) if (tp_c + fp_c) > 0 else 0.0
    r_c = tp_c / len(pos_set) if pos_set else 0.0
    f1_c = 2 * p_c * r_c / (p_c + r_c) if (p_c + r_c) > 0 else 0.0
    log(f"- Corrupted Precision={p_c:.4f}, Recall={r_c:.4f}, F1={f1_c:.4f} (F1 drop vs nested CV: {mean_f1 - f1_c:+.4f})")

    out_path = BASE_DIR / "evaluation_report.md"
    out_path.write_text("\n".join(lines), encoding="utf-8")
    print(f"\nSaved evaluation report to {out_path}")


if __name__ == "__main__":
    main()
