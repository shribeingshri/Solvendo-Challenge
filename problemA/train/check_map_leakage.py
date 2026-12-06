"""Check candidate recall with blanked registry_ref and nested CV with in-fold learned maps."""
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.model_selection import KFold

from src.blocking import generate_candidates
from src.features import compute_features
from src.io_utils import load_register
from src.normalize import normalize_dataframe
from src.stage2 import compute_competition_features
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


def learn_maps_from_pos(df_a_idx, df_b_idx, pos_df):
    pair_counts = Counter()
    city_pairs = Counter()
    for _, row in pos_df.iterrows():
        ra = df_a_idx.loc[row["a_record_id"]]
        rb = df_b_idx.loc[row["b_record_id"]]
        na = strip_legal(basic_clean(ra["name"]))
        nb = strip_legal(basic_clean(rb["name"]))
        ta = set(na.split()) - {"the", "and", "of"}
        tb = set(nb.split()) - {"the", "and", "of"}
        for wa in ta - tb:
            for wb in tb - ta:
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

    by_abbr = defaultdict(Counter)
    for (abbr, exp), cnt in pair_counts.items():
        if cnt >= 3:
            by_abbr[abbr][exp] = cnt
    tm = dict(SEED_TOKEN_MAP)
    for abbr, exps in by_abbr.items():
        best_exp, best_cnt = exps.most_common(1)[0]
        if best_cnt / sum(exps.values()) >= 0.8 and abbr not in tm:
            tm[abbr] = best_exp

    by_city = defaultdict(Counter)
    for (sc, lc), cnt in city_pairs.items():
        if cnt >= 3:
            by_city[sc][lc] = cnt
    cm = dict(SEED_CITY_MAP)
    for sc, lcs in by_city.items():
        best_lc, best_cnt = lcs.most_common(1)[0]
        if best_cnt / sum(lcs.values()) >= 0.8 and sc not in cm:
            cm[sc] = best_lc
    return tm, cm


def main():
    df_a = load_register(DATA_DIR / "register_a.csv")
    df_b = load_register(DATA_DIR / "register_b.csv")
    df_k = pd.read_csv(DATA_DIR / "sample_key.csv", dtype=str, keep_default_na=False)
    pos_df = df_k[df_k["b_record_id"].str.strip() != ""]

    a_map = {rid: i for i, rid in enumerate(df_a["record_id"])}
    b_map = {rid: i for i, rid in enumerate(df_b["record_id"])}
    pos_pairs = {(a_map[r["a_record_id"]], b_map[r["b_record_id"]]) for _, r in pos_df.iterrows()}

    # 3. Blanked registry_ref candidate recall
    from src.normalize import load_token_maps
    tm_g, cm_g = load_token_maps(Path(__file__).resolve().parents[1] / "artifacts" / "token_maps.json")
    df_a_blank = df_a.copy()
    df_b_blank = df_b.copy()
    df_a_blank["registry_ref"] = ""
    df_b_blank["registry_ref"] = ""
    na_b = normalize_dataframe(df_a_blank, tm_g, cm_g)
    nb_b = normalize_dataframe(df_b_blank, tm_g, cm_g)
    cands_b = generate_candidates(na_b, nb_b)
    cand_set_b = set(zip(cands_b["a_idx"].tolist(), cands_b["b_idx"].tolist()))
    hits_b = sum(1 for p in pos_pairs if p in cand_set_b)
    print(f"Blanked registry_ref candidate recall: {hits_b}/{len(pos_pairs)} = {hits_b/len(pos_pairs):.4f}")

    # 4. In-fold map learning nested CV (5 folds, seed=42)
    df_a_idx = df_a.set_index("record_id")
    df_b_idx = df_b.set_index("record_id")
    a_pos_cnt = {}
    for _, r in df_k.iterrows():
        aid = r["a_record_id"].strip()
        a_pos_cnt.setdefault(aid, 0)
        if r["b_record_id"].strip():
            a_pos_cnt[aid] += 1
    uniq_a_rids = np.array(sorted(a_pos_cnt.keys()))
    sampled_a_set = {a_map[rid] for rid in uniq_a_rids}

    kf = KFold(n_splits=5, shuffle=True, random_state=42)
    fold_f1s = []
    fold_ps = []
    fold_rs = []

    for fold, (tr_u, va_u) in enumerate(kf.split(uniq_a_rids)):
        tr_rids = set(uniq_a_rids[tr_u].tolist())
        va_rids = set(uniq_a_rids[va_u].tolist())
        pos_tr_df = pos_df[pos_df["a_record_id"].isin(tr_rids)]
        tm_f, cm_f = learn_maps_from_pos(df_a_idx, df_b_idx, pos_tr_df)

        na_f = normalize_dataframe(df_a, tm_f, cm_f)
        nb_f = normalize_dataframe(df_b, tm_f, cm_f)
        cands_f = generate_candidates(na_f, nb_f)
        X_f, _ = compute_features(na_f, nb_f, cands_f)

        a_idx = cands_f["a_idx"]
        b_idx = cands_f["b_idx"]
        tr_a_idx = {a_map[r] for r in tr_rids}
        va_a_idx = {a_map[r] for r in va_rids}

        is_tr = np.array([ai in tr_a_idx for ai in a_idx], dtype=bool)
        is_va = np.array([ai in va_a_idx for ai in a_idx], dtype=bool)
        y_tr = np.array([1 if (int(ai), int(bi)) in pos_pairs else 0 for ai, bi in zip(a_idx[is_tr], b_idx[is_tr])], dtype=np.int8)
        y_va = np.array([1 if (int(ai), int(bi)) in pos_pairs else 0 for ai, bi in zip(a_idx[is_va], b_idx[is_va])], dtype=np.int8)

        m1 = make_model(seed=42 + fold)
        m1.fit(X_f[is_tr], y_tr)
        p1_all = m1.predict_proba(X_f)[:, 1].astype(np.float32)

        X2_all = compute_competition_features(a_idx, b_idx, p1_all)
        keep_tr = is_tr & (p1_all >= 0.01)
        m2 = make_stage2_model(seed=100 + fold)
        m2.fit(X2_all[keep_tr], y_tr[p1_all[is_tr] >= 0.01])

        p2_tr = np.zeros(is_tr.sum(), dtype=np.float32)
        m_tr_k = p1_all[is_tr] >= 0.01
        if np.any(m_tr_k):
            p2_tr[m_tr_k] = m2.predict_proba(X2_all[is_tr][m_tr_k])[:, 1].astype(np.float32)

        p2_va = np.zeros(is_va.sum(), dtype=np.float32)
        m_va_k = p1_all[is_va] >= 0.01
        if np.any(m_va_k):
            p2_va[m_va_k] = m2.predict_proba(X2_all[is_va][m_va_k])[:, 1].astype(np.float32)

        pos_tr_cnt = sum(a_pos_cnt[r] for r in tr_rids)
        pos_va_cnt = sum(a_pos_cnt[r] for r in va_rids)
        _, t_f, _, _ = best_f1_over_grid(y_tr, p2_tr, pos_tr_cnt)
        pred_va = p2_va >= t_f
        tp = int((pred_va & (y_va == 1)).sum())
        fp = int((pred_va & (y_va == 0)).sum())
        p = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        r = tp / pos_va_cnt if pos_va_cnt > 0 else 0.0
        f1 = 2 * p * r / (p + r) if (p + r) > 0 else 0.0
        fold_ps.append(p); fold_rs.append(r); fold_f1s.append(f1)
        print(f"In-fold maps Fold {fold}: t={t_f:.2f}, P={p:.4f}, R={r:.4f}, F1={f1:.4f}")

    print(f"In-fold maps Nested CV Mean: P={np.mean(fold_ps):.4f}, R={np.mean(fold_rs):.4f}, F1={np.mean(fold_f1s):.4f}")


if __name__ == "__main__":
    main()
