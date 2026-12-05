"""Build training data: run blocking and features on full A/B, label sampled A rows (Section 9)."""
import time
from pathlib import Path

import numpy as np
import pandas as pd

from src.blocking import generate_candidates
from src.features import compute_features
from src.io_utils import load_register
from src.normalize import load_token_maps, normalize_dataframe

DATA_DIR = Path(__file__).resolve().parents[2] / "solvendo-problem-a"
BASE_DIR = Path(__file__).resolve().parents[1]
CACHE_DIR = BASE_DIR / "train_cache"


def main():
    t0 = time.perf_counter()
    df_a = load_register(DATA_DIR / "register_a.csv")
    df_b = load_register(DATA_DIR / "register_b.csv")
    tm, cm = load_token_maps(BASE_DIR / "artifacts" / "token_maps.json")

    na = normalize_dataframe(df_a, tm, cm)
    nb = normalize_dataframe(df_b, tm, cm)
    cands = generate_candidates(na, nb)
    X, fnames = compute_features(na, nb, cands)
    t1 = time.perf_counter()

    df_k = pd.read_csv(DATA_DIR / "sample_key.csv", dtype=str, keep_default_na=False)
    a_map = {rid: i for i, rid in enumerate(na["record_id"])}
    b_map = {rid: i for i, rid in enumerate(nb["record_id"])}

    sampled_a_set = {a_map[rid] for rid in df_k["a_record_id"] if rid in a_map}
    pos_pairs = set()
    for _, r in df_k.iterrows():
        b_id = r["b_record_id"].strip()
        if b_id:
            pos_pairs.add((a_map[r["a_record_id"]], b_map[b_id]))

    a_idx = cands["a_idx"]
    b_idx = cands["b_idx"]

    is_sampled = np.array([ai in sampled_a_set for ai in a_idx], dtype=bool)
    y_sampled = np.array(
        [1 if (int(ai), int(bi)) in pos_pairs else 0 for ai, bi in zip(a_idx[is_sampled], b_idx[is_sampled])],
        dtype=np.int8,
    )

    cand_recall = y_sampled.sum() / len(pos_pairs) if pos_pairs else 0.0
    print(f"Built features for {len(X):,} candidates in {t1-t0:.2f}s.")
    print(f"Sampled candidates: {is_sampled.sum():,} | Positives in cands: {y_sampled.sum():,} / {len(pos_pairs):,} (recall={cand_recall:.4f})")

    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    np.savez(
        CACHE_DIR / "candidates_cache.npz",
        a_idx=a_idx,
        b_idx=b_idx,
        X=X,
        is_sampled=is_sampled,
        y_sampled=y_sampled,
        n_pos_total=np.array([len(pos_pairs)], dtype=np.int32),
        n_a=np.array([na["n"]], dtype=np.int32),
        n_b=np.array([nb["n"]], dtype=np.int32),
    )
    print(f"Saved cache to {CACHE_DIR / 'candidates_cache.npz'}")


if __name__ == "__main__":
    main()
