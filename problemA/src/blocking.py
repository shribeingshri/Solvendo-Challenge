"""Multi-channel blocking (Section 7)."""
from collections import Counter, defaultdict
import math
from typing import Dict, List, Tuple

import numpy as np
from scipy import sparse
from sklearn.feature_extraction.text import TfidfVectorizer


def compute_token_idf(
    tokens_a: List[List[str]], tokens_b: List[List[str]]
) -> Tuple[Dict[str, int], Dict[str, float]]:
    """Compute document frequency and smooth IDF over A and B combined."""
    df: Counter = Counter()
    for toks in tokens_a:
        if toks:
            df.update(set(toks))
    for toks in tokens_b:
        if toks:
            df.update(set(toks))
    n_docs = len(tokens_a) + len(tokens_b)
    idf = {tok: math.log((n_docs + 1.0) / (cnt + 1.0)) + 1.0 for tok, cnt in df.items()}
    return dict(df), idf


def _channel1_exact(
    na: Dict[str, object], nb: Dict[str, object]
) -> Tuple[np.ndarray, np.ndarray]:
    """Channel 1: exact normalized core name + jurisdiction, and name_core with fan-out cap."""
    name_a = na["name_core"]
    jur_a = na["jurisdiction"]
    name_b = nb["name_core"]
    jur_b = nb["jurisdiction"]

    b_key1 = defaultdict(list)
    b_key2 = defaultdict(list)
    for j, (nm, jr) in enumerate(zip(name_b, jur_b)):
        if not nm:
            continue
        if jr:
            b_key1[f"{nm}|{jr}"].append(j)
        b_key2[nm].append(j)

    a_key2 = defaultdict(list)
    for i, nm in enumerate(name_a):
        if nm:
            a_key2[nm].append(i)

    pairs_a = []
    pairs_b = []

    for i, (nm, jr) in enumerate(zip(name_a, jur_a)):
        if not nm:
            continue
        if jr:
            hits = b_key1.get(f"{nm}|{jr}")
            if hits and len(hits) <= 20:
                for j in hits:
                    pairs_a.append(i)
                    pairs_b.append(j)

    # key2: name_core alone, fan-out cap <= 10 on each side
    for nm, a_list in a_key2.items():
        if len(a_list) > 10:
            continue
        b_list = b_key2.get(nm)
        if b_list and len(b_list) <= 10:
            for i in a_list:
                for j in b_list:
                    pairs_a.append(i)
                    pairs_b.append(j)

    # key3: registry_ref body (from Phase 0 item 9), fan-out cap <= 5
    b_ref = defaultdict(list)
    for j, rb in enumerate(nb["ref_body"]):
        if rb:
            b_ref[rb].append(j)
    for i, ra in enumerate(na["ref_body"]):
        if ra:
            hits = b_ref.get(ra)
            if hits and len(hits) <= 5:
                for j in hits:
                    pairs_a.append(i)
                    pairs_b.append(j)

    return np.array(pairs_a, dtype=np.int32), np.array(pairs_b, dtype=np.int32)


def _channel2_rare_tokens(
    tokens_src: List[List[str]],
    tokens_dst: List[List[str]],
    df: Dict[str, int],
    idf: Dict[str, float],
    max_df: int = 400,
    top_rare: int = 3,
    top_k: int = 15,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Channel 2: rare-token inverted index from src -> dst."""
    inv = defaultdict(list)
    for j, toks in enumerate(tokens_dst):
        if not toks:
            continue
        for t in set(toks):
            if df.get(t, 0) <= max_df:
                inv[t].append(j)

    src_idx = []
    dst_idx = []
    ranks = []

    for i, toks in enumerate(tokens_src):
        if not toks:
            continue
        elig = [t for t in set(toks) if df.get(t, 0) <= max_df]
        if not elig:
            continue
        elig.sort(key=lambda t: idf[t], reverse=True)
        rarest = elig[:top_rare]

        scores: Dict[int, float] = {}
        for t in rarest:
            w = idf[t]
            for j in inv.get(t, ()):
                scores[j] = scores.get(j, 0.0) + w
        if not scores:
            continue

        if len(scores) > top_k:
            top_hits = sorted(scores.items(), key=lambda x: x[1], reverse=True)[:top_k]
        else:
            top_hits = sorted(scores.items(), key=lambda x: x[1], reverse=True)

        for r, (j, _) in enumerate(top_hits, start=1):
            src_idx.append(i)
            dst_idx.append(j)
            ranks.append(r)

    return (
        np.array(src_idx, dtype=np.int32),
        np.array(dst_idx, dtype=np.int32),
        np.array(ranks, dtype=np.int16),
    )


def _sparse_topk(
    X_src: sparse.csr_matrix,
    X_dst_T: sparse.csc_matrix,
    top_k: int = 10,
    chunk_size: int = 2000,
    min_sim: float = 0.15,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Compute top-k cosine similarities from X_src to X_dst in chunks."""
    n_src = X_src.shape[0]
    src_list = []
    dst_list = []
    rank_list = []
    sim_list = []

    for start in range(0, n_src, chunk_size):
        end = min(start + chunk_size, n_src)
        S = (X_src[start:end] @ X_dst_T).tocsr()
        indptr = S.indptr
        indices = S.indices
        data = S.data

        for row_local in range(end - start):
            p0, p1 = indptr[row_local], indptr[row_local + 1]
            if p0 == p1:
                continue
            row_idx = indices[p0:p1]
            row_val = data[p0:p1]
            if min_sim > 0:
                mask = row_val >= min_sim
                if not np.any(mask):
                    continue
                row_idx = row_idx[mask]
                row_val = row_val[mask]

            m = len(row_val)
            if m > top_k:
                part = np.argpartition(row_val, m - top_k)[m - top_k :]
                sel_idx = row_idx[part]
                sel_val = row_val[part]
                order = np.argsort(-sel_val)
                sel_idx = sel_idx[order]
                sel_val = sel_val[order]
            else:
                order = np.argsort(-row_val)
                sel_idx = row_idx[order]
                sel_val = row_val[order]

            g_row = start + row_local
            k_actual = len(sel_idx)
            src_list.append(np.full(k_actual, g_row, dtype=np.int32))
            dst_list.append(sel_idx.astype(np.int32, copy=False))
            rank_list.append(np.arange(1, k_actual + 1, dtype=np.int16))
            sim_list.append(sel_val.astype(np.float32, copy=False))

    if not src_list:
        return (
            np.empty(0, dtype=np.int32),
            np.empty(0, dtype=np.int32),
            np.empty(0, dtype=np.int16),
            np.empty(0, dtype=np.float32),
        )
    return (
        np.concatenate(src_list),
        np.concatenate(dst_list),
        np.concatenate(rank_list),
        np.concatenate(sim_list),
    )


def generate_candidates(
    na: Dict[str, object],
    nb: Dict[str, object],
    c3_topk: int = 10,
    cap_per_a: int = 30,
) -> Dict[str, np.ndarray]:
    """Run all 3 blocking channels (forward + reverse), union, dedupe, rank, and cap."""
    n_a = na["n"]
    n_b = nb["n"]

    df, idf = compute_token_idf(na["tokens_core"], nb["tokens_core"])

    # Channel 1
    c1_a, c1_b = _channel1_exact(na, nb)

    # Channel 2 (forward & reverse)
    c2f_a, c2f_b, c2f_r = _channel2_rare_tokens(
        na["tokens_core"], nb["tokens_core"], df, idf
    )
    c2r_b, c2r_a, c2r_r = _channel2_rare_tokens(
        nb["tokens_core"], na["tokens_core"], df, idf
    )

    # Channel 3: char 3-gram TF-IDF
    all_names = na["name_core"] + nb["name_core"]
    n_docs = len(all_names)
    vec = TfidfVectorizer(
        analyzer="char_wb",
        ngram_range=(3, 3),
        min_df=3 if n_docs >= 200 else 1,
        max_df=0.05 if n_docs >= 200 else 1.0,
        sublinear_tf=True,
        dtype=np.float32,
    )
    if any(all_names):
        X_all = vec.fit_transform(all_names)
        X_a = X_all[:n_a].tocsr()
        X_b = X_all[n_a:].tocsr()
        c3f_a, c3f_b, c3f_r, c3f_s = _sparse_topk(X_a, X_b.T.tocsc(), top_k=c3_topk)
        c3r_b, c3r_a, c3r_r, c3r_s = _sparse_topk(X_b, X_a.T.tocsc(), top_k=c3_topk)
    else:
        X_a = None
        X_b = None
        c3f_a = c3f_b = c3r_b = c3r_a = np.empty(0, dtype=np.int32)
        c3f_r = c3r_r = np.empty(0, dtype=np.int16)
        c3f_s = c3r_s = np.empty(0, dtype=np.float32)

    # Encode (a_idx, b_idx) as int64 keys for fast vectorized union/dedupe
    stride = np.int64(n_b)

    def encode(ai: np.ndarray, bi: np.ndarray) -> np.ndarray:
        return ai.astype(np.int64) * stride + bi.astype(np.int64)

    all_keys = np.unique(
        np.concatenate(
            [
                encode(c1_a, c1_b),
                encode(c2f_a, c2f_b),
                encode(c2r_a, c2r_b),
                encode(c3f_a, c3f_b),
                encode(c3r_a, c3r_b),
            ]
        )
    )
    m = len(all_keys)
    a_idx = (all_keys // stride).astype(np.int32)
    b_idx = (all_keys % stride).astype(np.int32)

    # Map channel attributes onto all_keys via searchsorted
    c1_hit = np.zeros(m, dtype=np.int8)
    if len(c1_a):
        pos = np.searchsorted(all_keys, encode(c1_a, c1_b))
        c1_hit[pos] = 1

    c2_fwd_hit = np.zeros(m, dtype=np.int8)
    c2_rev_hit = np.zeros(m, dtype=np.int8)
    c2_rank = np.full(m, 999, dtype=np.int16)
    if len(c2f_a):
        pos = np.searchsorted(all_keys, encode(c2f_a, c2f_b))
        c2_fwd_hit[pos] = 1
        c2_rank[pos] = np.minimum(c2_rank[pos], c2f_r)
    if len(c2r_a):
        pos = np.searchsorted(all_keys, encode(c2r_a, c2r_b))
        c2_rev_hit[pos] = 1
        c2_rank[pos] = np.minimum(c2_rank[pos], c2r_r)

    c3_fwd_hit = np.zeros(m, dtype=np.int8)
    c3_rev_hit = np.zeros(m, dtype=np.int8)
    c3_rank = np.full(m, 999, dtype=np.int16)
    char3_cos = np.full(m, -1.0, dtype=np.float32)
    if len(c3f_a):
        pos = np.searchsorted(all_keys, encode(c3f_a, c3f_b))
        c3_fwd_hit[pos] = 1
        c3_rank[pos] = np.minimum(c3_rank[pos], c3f_r)
        char3_cos[pos] = np.maximum(char3_cos[pos], c3f_s)
    if len(c3r_a):
        pos = np.searchsorted(all_keys, encode(c3r_a, c3r_b))
        c3_rev_hit[pos] = 1
        c3_rank[pos] = np.minimum(c3_rank[pos], c3r_r)
        char3_cos[pos] = np.maximum(char3_cos[pos], c3r_s)

    # Compute missing char3_cos for pairs from c1/c2 only
    need_cos = np.where(char3_cos < 0)[0]
    if len(need_cos) and X_a is not None and X_b is not None:
        # Batch sparse row dot product
        dots = X_a[a_idx[need_cos]].multiply(X_b[b_idx[need_cos]]).sum(axis=1)
        char3_cos[need_cos] = np.asarray(dots, dtype=np.float32).ravel()
    elif len(need_cos):
        char3_cos[need_cos] = 0.0

    c1_rank = np.where(c1_hit == 1, 1, 999).astype(np.int16)
    best_rank = np.minimum(c1_rank, np.minimum(c2_rank, c3_rank))

    # Cap at cap_per_a per A row, ordered by (best_rank ascending, char3_cos descending)
    # Since all_keys is already sorted by a_idx, we can sort within each a_idx or lexsort
    order = np.lexsort((-char3_cos, best_rank, a_idx))
    a_sorted = a_idx[order]

    # Keep first cap_per_a per a_idx
    keep_mask = np.zeros(m, dtype=bool)
    # Find group boundaries
    if m > 0:
        changes = np.flatnonzero(np.diff(a_sorted)) + 1
        starts = np.concatenate(([0], changes))
        ends = np.concatenate((changes, [m]))
        for s, e in zip(starts, ends):
            keep_mask[s : min(s + cap_per_a, e)] = True

    sel = order[keep_mask]

    return {
        "a_idx": a_idx[sel],
        "b_idx": b_idx[sel],
        "c1_hit": c1_hit[sel],
        "c2_fwd_hit": c2_fwd_hit[sel],
        "c2_rev_hit": c2_rev_hit[sel],
        "c3_fwd_hit": c3_fwd_hit[sel],
        "c3_rev_hit": c3_rev_hit[sel],
        "c2_rank": c2_rank[sel],
        "c3_rank": c3_rank[sel],
        "best_rank": best_rank[sel],
        "char3_cos": char3_cos[sel],
        "idf": idf,
    }
