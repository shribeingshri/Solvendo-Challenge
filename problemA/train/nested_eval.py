"""Strictly leakage-safe outer 5-fold nested CV and held-out robustness evaluation."""
import gc
import time
from collections import Counter, defaultdict
from pathlib import Path
from typing import Dict, List, Set, Tuple

import numpy as np
import pandas as pd
from sklearn.model_selection import KFold

from src.blocking import generate_candidates
from src.decide import apply_decisions
from src.features import compute_features
from src.io_utils import load_register
from src.normalize import normalize_dataframe
from src.stage2 import compute_competition_features
from train.evaluate import corrupt_dataframe
from train.learn_maps import (
    SEED_CITY_MAP,
    SEED_TOKEN_MAP,
    basic_clean,
    is_subsequence,
    strip_legal,
)
from train.train_stage1 import best_f1_over_grid, make_model
from train.train_stage2 import make_stage2_model

DATA_DIR = Path(__file__).resolve().parents[2] / "solvendo-problem-a"
BASE_DIR = Path(__file__).resolve().parents[1]


def build_connected_components(df_k: pd.DataFrame) -> List[List[str]]:
    """Group sampled a_record_ids by connected components over shared b_record_ids."""
    adj: Dict[str, Set[str]] = defaultdict(set)
    b_to_a: Dict[str, List[str]] = defaultdict(list)
    all_a: Set[str] = set()

    for _, r in df_k.iterrows():
        aid = r["a_record_id"].strip()
        bid = r["b_record_id"].strip()
        all_a.add(aid)
        if bid:
            b_to_a[bid].append(aid)

    for a_list in b_to_a.values():
        if len(a_list) > 1:
            root = a_list[0]
            for other in a_list[1:]:
                adj[root].add(other)
                adj[other].add(root)

    visited: Set[str] = set()
    comps: List[List[str]] = []
    for aid in sorted(all_a):
        if aid in visited:
            continue
        stack = [aid]
        comp = []
        visited.add(aid)
        while stack:
            cur = stack.pop()
            comp.append(cur)
            for nxt in sorted(adj.get(cur, ())):
                if nxt not in visited:
                    visited.add(nxt)
                    stack.append(nxt)
        comps.append(sorted(comp))
    return comps


def learn_maps_from_pos_df(
    df_a_idx: pd.DataFrame, df_b_idx: pd.DataFrame, pos_df: pd.DataFrame
) -> Tuple[Dict[str, str], Dict[str, str]]:
    """Learn token and city alias maps strictly from provided training positive pairs."""
    pair_counts: Counter = Counter()
    city_pairs: Counter = Counter()
    for _, row in pos_df.iterrows():
        ra = df_a_idx.loc[row["a_record_id"]]
        rb = df_b_idx.loc[row["b_record_id"]]
        na = strip_legal(basic_clean(ra["name"]))
        nb = strip_legal(basic_clean(rb["name"]))
        ta = set(na.split()) - {"the", "and", "of"}
        tb = set(nb.split()) - {"the", "and", "of"}
        for wa in sorted(ta - tb):
            for wb in sorted(tb - ta):
                if is_subsequence(wa, wb):
                    pair_counts[(wa, wb)] += 1
                elif is_subsequence(wb, wa):
                    pair_counts[(wb, wa)] += 1
        ca = basic_clean(ra["city"])
        cb = basic_clean(rb["city"])
        if ca and cb and ca != cb:
            if len(ca) < len(cb) and (cb.startswith(ca) or is_subsequence(ca, cb)):
                city_pairs[(ca, cb)] += 1
            elif len(cb) < len(ca) and (ca.startswith(cb) or is_subsequence(cb, ca)):
                city_pairs[(cb, ca)] += 1

    by_abbr: Dict[str, Counter] = defaultdict(Counter)
    for (abbr, exp), cnt in pair_counts.items():
        if cnt >= 3:
            by_abbr[abbr][exp] = cnt
    tm = dict(SEED_TOKEN_MAP)
    for abbr in sorted(by_abbr):
        best_exp, best_cnt = by_abbr[abbr].most_common(1)[0]
        if best_cnt / sum(by_abbr[abbr].values()) >= 0.8 and abbr not in tm:
            tm[abbr] = best_exp

    by_city: Dict[str, Counter] = defaultdict(Counter)
    for (sc, lc), cnt in city_pairs.items():
        if cnt >= 3:
            by_city[sc][lc] = cnt
    cm = dict(SEED_CITY_MAP)
    for sc in sorted(by_city):
        best_lc, best_cnt = by_city[sc].most_common(1)[0]
        if best_cnt / sum(by_city[sc].values()) >= 0.8 and sc not in cm:
            cm[sc] = best_lc
    return tm, cm


def cross_fit_stage1_inner(
    X_tr: np.ndarray,
    y_tr: np.ndarray,
    groups_tr: np.ndarray,
    n_splits: int = 5,
    seed: int = 42,
) -> Tuple[np.ndarray, np.ndarray, List[object]]:
    """Inner cross-fit Stage 1 strictly within outer_train (no outer_val leakage).

    Returns (inner_oof_p1, inner_fold_id, inner_models).
    """
    uniq_groups = np.unique(groups_tr)
    kf = KFold(n_splits=n_splits, shuffle=True, random_state=seed)
    inner_oof_p1 = np.zeros(len(y_tr), dtype=np.float32)
    inner_fold_id = np.zeros(len(y_tr), dtype=np.int8)
    inner_models: List[object] = []

    for infold, (itr_g, iva_g) in enumerate(kf.split(uniq_groups)):
        va_set = set(uniq_groups[iva_g].tolist())
        va_mask = np.array([int(g) in va_set for g in groups_tr], dtype=bool)
        tr_mask = ~va_mask
        model = make_model(seed=seed + infold)
        model.fit(X_tr[tr_mask], y_tr[tr_mask])
        inner_oof_p1[va_mask] = model.predict_proba(X_tr[va_mask])[:, 1].astype(np.float32)
        inner_fold_id[va_mask] = infold
        inner_models.append(model)

    return inner_oof_p1, inner_fold_id, inner_models


def score_stage1_ensemble(
    models: List[object], X: np.ndarray, prefilter_thr: float = 0.001
) -> np.ndarray:
    """Average inner Stage 1 models on non-trivial rows (matching src/stage1.py)."""
    p0 = models[0].predict_proba(X)[:, 1].astype(np.float32, copy=False)
    if len(models) == 1:
        return p0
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


def run_outer_cv_for_seed(
    seed: int,
    df_a: pd.DataFrame,
    df_b: pd.DataFrame,
    df_k: pd.DataFrame,
    comps: List[List[str]],
    save_fold_bundles: bool = False,
) -> Dict[str, object]:
    """Run strictly leakage-safe outer 5-fold nested CV for one random seed."""
    df_a_idx = df_a.set_index("record_id")
    df_b_idx = df_b.set_index("record_id")
    pos_df = df_k[df_k["b_record_id"].str.strip() != ""]

    a_map = {rid: i for i, rid in enumerate(df_a["record_id"])}
    b_map = {rid: i for i, rid in enumerate(df_b["record_id"])}
    pos_pairs = {(a_map[r["a_record_id"]], b_map[r["b_record_id"]]) for _, r in pos_df.iterrows()}

    a_pos_cnt: Dict[str, int] = {}
    for _, r in df_k.iterrows():
        aid = r["a_record_id"].strip()
        a_pos_cnt.setdefault(aid, 0)
        if r["b_record_id"].strip():
            a_pos_cnt[aid] += 1

    comp_arr = np.arange(len(comps))
    outer_kf = KFold(n_splits=5, shuffle=True, random_state=seed)

    fold_rows = []
    tot_tp = tot_fp = tot_pos = tot_cand_hits = tot_zero_fp_rows = tot_zero_rows = 0
    bundles = []

    for f, (tr_c, va_c) in enumerate(outer_kf.split(comp_arr)):
        tr_rids = {aid for ci in tr_c for aid in comps[ci]}
        va_rids = {aid for ci in va_c for aid in comps[ci]}
        assert tr_rids.isdisjoint(va_rids)

        pos_tr_df = pos_df[pos_df["a_record_id"].isin(tr_rids)]
        tm_f, cm_f = learn_maps_from_pos_df(df_a_idx, df_b_idx, pos_tr_df)

        na = normalize_dataframe(df_a, tm_f, cm_f)
        nb = normalize_dataframe(df_b, tm_f, cm_f)
        cands = generate_candidates(na, nb)
        X, _ = compute_features(na, nb, cands)

        a_idx = cands["a_idx"]
        b_idx = cands["b_idx"]
        tr_a_set = {a_map[r] for r in tr_rids}
        va_a_set = {a_map[r] for r in va_rids}

        is_tr = np.array([int(ai) in tr_a_set for ai in a_idx], dtype=bool)
        is_va = np.array([int(ai) in va_a_set for ai in a_idx], dtype=bool)
        y_tr = np.array(
            [1 if (int(ai), int(bi)) in pos_pairs else 0 for ai, bi in zip(a_idx[is_tr], b_idx[is_tr])],
            dtype=np.int8,
        )
        y_va = np.array(
            [1 if (int(ai), int(bi)) in pos_pairs else 0 for ai, bi in zip(a_idx[is_va], b_idx[is_va])],
            dtype=np.int8,
        )

        # Inner 5-fold cross-fitting strictly inside outer_train
        inner_oof_p1, inner_fold_id, s1_models = cross_fit_stage1_inner(
            X[is_tr], y_tr, a_idx[is_tr], n_splits=5, seed=seed * 10 + f
        )

        # Score non-train rows (outer_val + unsampled rivals) with outer_train ensemble only
        p1_all = np.zeros(len(X), dtype=np.float32)
        p1_all[is_tr] = inner_oof_p1
        non_tr = ~is_tr
        if np.any(non_tr):
            p1_all[non_tr] = score_stage1_ensemble(s1_models, X[non_tr], prefilter_thr=0.001)

        X2_all = compute_competition_features(a_idx, b_idx, p1_all)
        X2_tr = X2_all[is_tr]
        X2_va = X2_all[is_va]

        # Inner Stage 2 cross-fitting strictly inside outer_train for threshold tuning
        keep_tr = X2_tr[:, 0] >= 0.01
        inner_oof_p2 = np.zeros(len(y_tr), dtype=np.float32)
        s2_models = []
        for infold in range(5):
            itr_m = (inner_fold_id != infold) & keep_tr
            iva_m = (inner_fold_id == infold) & keep_tr
            m2 = make_stage2_model(seed=seed * 100 + f * 10 + infold)
            m2.fit(X2_tr[itr_m], y_tr[itr_m])
            if np.any(iva_m):
                inner_oof_p2[iva_m] = m2.predict_proba(X2_tr[iva_m])[:, 1].astype(np.float32)
            s2_models.append(m2)

        pos_tr_tot = sum(a_pos_cnt[r] for r in tr_rids)
        pos_va_tot = sum(a_pos_cnt[r] for r in va_rids)
        _, t_f, _, _ = best_f1_over_grid(y_tr, inner_oof_p2, pos_tr_tot)

        # Score outer_val with averaged inner Stage 2 models
        p2_va = np.zeros(len(y_va), dtype=np.float32)
        keep_va = X2_va[:, 0] >= 0.01
        if np.any(keep_va):
            acc = np.zeros(int(keep_va.sum()), dtype=np.float32)
            for m2 in s2_models:
                acc += m2.predict_proba(X2_va[keep_va])[:, 1].astype(np.float32)
            p2_va[keep_va] = acc / float(len(s2_models))

        # Apply decision rule (threshold t_f + cap_per_a=5) strictly on outer_val pairs
        va_pairs = apply_decisions(
            a_idx[is_va],
            b_idx[is_va],
            p2_va,
            na["record_id"],
            nb["record_id"],
            threshold=t_f,
            enforce_b_ownership=False,
            cap_per_a=5,
        )
        va_pos_set = {(r["a_record_id"], r["b_record_id"]) for _, r in pos_df[pos_df["a_record_id"].isin(va_rids)].iterrows()}
        pred_set = set(va_pairs)

        tp = len(pred_set & va_pos_set)
        fp = len(pred_set - va_pos_set)
        cand_hits = int(y_va.sum())
        zero_va = {r for r in va_rids if a_pos_cnt[r] == 0}
        zero_fp_rids = {a for a, b in pred_set if a in zero_va}

        p_f = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        r_f = tp / pos_va_tot if pos_va_tot > 0 else 0.0
        f1_f = 2 * p_f * r_f / (p_f + r_f) if (p_f + r_f) > 0 else 0.0

        fold_rows.append(
            {
                "fold": f,
                "t": t_f,
                "cand_recall": cand_hits / pos_va_tot,
                "precision": p_f,
                "recall": r_f,
                "f1": f1_f,
                "tp": tp,
                "fp": fp,
                "pos": pos_va_tot,
                "zero_fp_rows": len(zero_fp_rids),
                "zero_rows": len(zero_va),
            }
        )
        tot_tp += tp
        tot_fp += fp
        tot_pos += pos_va_tot
        tot_cand_hits += cand_hits
        tot_zero_fp_rows += len(zero_fp_rids)
        tot_zero_rows += len(zero_va)

        if save_fold_bundles:
            bundles.append(
                {
                    "fold": f,
                    "va_rids": va_rids,
                    "tm": tm_f,
                    "cm": cm_f,
                    "s1_models": s1_models,
                    "s2_models": s2_models,
                    "t": t_f,
                }
            )

        del na, nb, cands, X, X2_all, X2_tr, X2_va, p1_all
        gc.collect()

    agg_p = tot_tp / (tot_tp + tot_fp) if (tot_tp + tot_fp) > 0 else 0.0
    agg_r = tot_tp / tot_pos if tot_pos > 0 else 0.0
    agg_f1 = 2 * agg_p * agg_r / (agg_p + agg_r) if (agg_p + agg_r) > 0 else 0.0
    return {
        "seed": seed,
        "folds": fold_rows,
        "cand_recall": tot_cand_hits / tot_pos,
        "precision": agg_p,
        "recall": agg_r,
        "f1": agg_f1,
        "tp": tot_tp,
        "fp": tot_fp,
        "pos": tot_pos,
        "zero_fp_rows": tot_zero_fp_rows,
        "zero_rows": tot_zero_rows,
        "bundles": bundles,
    }


def eval_degraded_heldout(
    df_a_deg: pd.DataFrame,
    df_b_deg: pd.DataFrame,
    df_k: pd.DataFrame,
    bundles: List[Dict[str, object]],
) -> Dict[str, float]:
    """Score degraded registers strictly on each outer fold's held-out validation A rows."""
    pos_df = df_k[df_k["b_record_id"].str.strip() != ""]
    a_map = {rid: i for i, rid in enumerate(df_a_deg["record_id"])}
    b_map = {rid: i for i, rid in enumerate(df_b_deg["record_id"])}
    pos_pairs = {(a_map[r["a_record_id"]], b_map[r["b_record_id"]]) for _, r in pos_df.iterrows()}

    tot_tp = tot_fp = tot_pos = tot_cand_hits = 0
    for b in bundles:
        va_rids = b["va_rids"]
        na = normalize_dataframe(df_a_deg, b["tm"], b["cm"])
        nb = normalize_dataframe(df_b_deg, b["tm"], b["cm"])
        cands = generate_candidates(na, nb)
        X, _ = compute_features(na, nb, cands)

        a_idx = cands["a_idx"]
        b_idx = cands["b_idx"]
        va_a_set = {a_map[r] for r in va_rids}
        is_va = np.array([int(ai) in va_a_set for ai in a_idx], dtype=bool)
        cand_hits = sum(
            1 for ai, bi in zip(a_idx[is_va], b_idx[is_va]) if (int(ai), int(bi)) in pos_pairs
        )

        p1 = score_stage1_ensemble(b["s1_models"], X, prefilter_thr=0.001)
        X2_all = compute_competition_features(a_idx, b_idx, p1)
        X2_va = X2_all[is_va]
        p2_va = np.zeros(int(is_va.sum()), dtype=np.float32)
        keep_va = X2_va[:, 0] >= 0.01
        if np.any(keep_va):
            acc = np.zeros(int(keep_va.sum()), dtype=np.float32)
            for m2 in b["s2_models"]:
                acc += m2.predict_proba(X2_va[keep_va])[:, 1].astype(np.float32)
            p2_va[keep_va] = acc / float(len(b["s2_models"]))

        va_pairs = apply_decisions(
            a_idx[is_va],
            b_idx[is_va],
            p2_va,
            na["record_id"],
            nb["record_id"],
            threshold=b["t"],
            enforce_b_ownership=False,
            cap_per_a=5,
        )
        va_pos_set = {(r["a_record_id"], r["b_record_id"]) for _, r in pos_df[pos_df["a_record_id"].isin(va_rids)].iterrows()}
        pred_set = set(va_pairs)
        tot_tp += len(pred_set & va_pos_set)
        tot_fp += len(pred_set - va_pos_set)
        tot_pos += len(va_pos_set)
        tot_cand_hits += cand_hits

        del na, nb, cands, X, X2_all, X2_va
        gc.collect()

    p = tot_tp / (tot_tp + tot_fp) if (tot_tp + tot_fp) > 0 else 0.0
    r = tot_tp / tot_pos if tot_pos > 0 else 0.0
    f1 = 2 * p * r / (p + r) if (p + r) > 0 else 0.0
    return {
        "cand_recall": tot_cand_hits / tot_pos,
        "precision": p,
        "recall": r,
        "f1": f1,
        "tp": tot_tp,
        "fp": tot_fp,
        "pos": tot_pos,
    }


def main():
    t0 = time.perf_counter()
    df_a = load_register(DATA_DIR / "register_a.csv")
    df_b = load_register(DATA_DIR / "register_b.csv")
    df_k = pd.read_csv(DATA_DIR / "sample_key.csv", dtype=str, keep_default_na=False)
    comps = build_connected_components(df_k)

    lines = ["# Evaluation Report (Leakage-Safe Outer 5-Fold Nested CV)\n"]
    lines.append(
        f"- Sampled A rows: `2,500` (`1,649` true pairs, `920` zero-match A rows), grouped into `{len(comps):,}` connected components over `(a_record_id, b_record_id)`."
    )
    lines.append(
        "- Protocol: Within every outer fold, token/city maps, inner 5-fold Stage 1 cross-fitting, Stage 2 training, and threshold selection use ONLY outer-training data. Outer-validation blocker misses are counted as false negatives.\n"
    )

    seed_results = []
    seed42_bundles = None
    for s in (42, 123, 999):
        res = run_outer_cv_for_seed(s, df_a, df_b, df_k, comps, save_fold_bundles=(s == 42))
        seed_results.append(res)
        if s == 42:
            seed42_bundles = res["bundles"]
        lines.append(f"## Seed {s}")
        for fr in res["folds"]:
            lines.append(
                f"- Fold {fr['fold']}: t={fr['t']:.2f}, CandRecall={fr['cand_recall']:.4f}, P={fr['precision']:.4f}, R={fr['recall']:.4f}, F1={fr['f1']:.4f} (zero-match FP={fr['zero_fp_rows']}/{fr['zero_rows']})"
            )
        lines.append(
            f"- **Seed {s} Aggregate**: CandRecall={res['cand_recall']:.4f}, P={res['precision']:.4f}, R={res['recall']:.4f}, F1={res['f1']:.4f} (TP={res['tp']}, FP={res['fp']}, zero-match FP={res['zero_fp_rows']}/{res['zero_rows']})\n"
        )

    mean_cr = float(np.mean([r["cand_recall"] for r in seed_results]))
    mean_p = float(np.mean([r["precision"] for r in seed_results]))
    mean_r = float(np.mean([r["recall"] for r in seed_results]))
    mean_f1 = float(np.mean([r["f1"] for r in seed_results]))
    f1_min = min(r["f1"] for r in seed_results)
    f1_max = max(r["f1"] for r in seed_results)

    lines.append("## 3-Seed Aggregate (Seeds 42, 123, 999)")
    lines.append(
        f"- **Mean**: CandRecall=`{mean_cr:.4f}`, Precision=`{mean_p:.4f}`, Recall=`{mean_r:.4f}`, F1=`{mean_f1:.4f}` (F1 range `[{f1_min:.4f}, {f1_max:.4f}]`)\n"
    )

    # Held-out robustness on Seed 42 outer folds
    df_a_corr = corrupt_dataframe(df_a, seed=123)
    df_b_corr = corrupt_dataframe(df_b, seed=456)
    corr_res = eval_degraded_heldout(df_a_corr, df_b_corr, df_k, seed42_bundles)

    df_a_blank = df_a.copy()
    df_b_blank = df_b.copy()
    df_a_blank["registry_ref"] = ""
    df_b_blank["registry_ref"] = ""
    blank_res = eval_degraded_heldout(df_a_blank, df_b_blank, df_k, seed42_bundles)

    s42_f1 = seed_results[0]["f1"]
    lines.append("## Held-Out Robustness (Evaluated Strictly on Seed 42 Outer Validation Folds)")
    lines.append(
        f"- **Corrupted registers (15% name typos, 20% dropped city/address)**: CandRecall=`{corr_res['cand_recall']:.4f}`, P=`{corr_res['precision']:.4f}`, R=`{corr_res['recall']:.4f}`, F1=`{corr_res['f1']:.4f}` (drop vs Seed 42 clean: `{corr_res['f1'] - s42_f1:+.4f}`)"
    )
    lines.append(
        f"- **Blanked `registry_ref` in both raw registers**: CandRecall=`{blank_res['cand_recall']:.4f}`, P=`{blank_res['precision']:.4f}`, R=`{blank_res['recall']:.4f}`, F1=`{blank_res['f1']:.4f}` (drop vs Seed 42 clean: `{blank_res['f1'] - s42_f1:+.4f}`)"
    )

    elapsed = time.perf_counter() - t0
    lines.append(f"\n_Completed in {elapsed:.1f}s._")

    report_text = "\n".join(lines) + "\n"
    out_path = BASE_DIR / "evaluation_report.md"
    out_path.write_text(report_text, encoding="utf-8")
    print(report_text)
    print(f"Saved {out_path}")


if __name__ == "__main__":
    main()
