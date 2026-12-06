"""Pairwise feature computation (Section 8)."""
from typing import Dict, List, Tuple

import numpy as np
from rapidfuzz import fuzz
from rapidfuzz.distance import JaroWinkler


FEATURE_NAMES: List[str] = [
    # Name similarity
    "ratio",
    "partial_ratio",
    "token_sort_ratio",
    "token_set_ratio",
    "jaro_winkler",
    "char3_cosine",
    "idf_overlap_a",
    "idf_overlap_b",
    "fuzzy_cov_a",
    "fuzzy_cov_b",
    "extra_tokens_a",
    "extra_tokens_b",
    "extra_idf_a",
    "extra_idf_b",
    "prefix_relation",
    "acronym_match",
    "compact_equal",
    "n_tokens_a",
    "n_tokens_b",
    "len_diff",
    # Legal form
    "legal_agree",
    "legal_conflict",
    "legal_missing",
    # Jurisdiction
    "jur_agree",
    "jur_conflict",
    "jur_missing",
    # City
    "city_agree",
    "city_conflict",
    "city_missing",
    "city_ratio",
    # Address
    "addr_ratio",
    "addr_number_agree",
    "addr_number_conflict",
    "addr_street_overlap",
    "addr_missing",
    # Date
    "date_year_agree",
    "date_year_conflict",
    "date_full_agree",
    "date_full_conflict",
    "date_missing",
    # Registry ref
    "ref_both_present",
    "ref_equal",
    # Retrieval
    "c1_hit",
    "c2_fwd_hit",
    "c2_rev_hit",
    "c3_fwd_hit",
    "c3_rev_hit",
    "c2_rank",
    "c3_rank",
    "best_rank",
    "n_channels_hit",
    # Record flags
    "is_all_caps_a",
    "is_all_caps_b",
    "has_abbrev_a",
    "has_abbrev_b",
    "missing_jur_a",
    "missing_jur_b",
    "missing_city_a",
    "missing_city_b",
    "missing_addr_a",
    "missing_addr_b",
    "missing_date_a",
    "missing_date_b",
    "missing_ref_a",
    "missing_ref_b",
]


def _dates_match_full(da: tuple, db: tuple) -> bool:
    """Check if two full dates match, accounting for DD/MM vs MM/DD ambiguity."""
    ya, m1a, d1a, m2a, d2a, _ = da
    yb, m1b, d1b, m2b, d2b, _ = db
    if ya != yb:
        return False
    cands_a = [(m1a, d1a)]
    if m2a > 0:
        cands_a.append((m2a, d2a))
    cands_b = [(m1b, d1b)]
    if m2b > 0:
        cands_b.append((m2b, d2b))
    for ca in cands_a:
        if ca in cands_b:
            return True
    return False


def compute_features(
    na: Dict[str, object],
    nb: Dict[str, object],
    cands: Dict[str, np.ndarray],
) -> Tuple[np.ndarray, List[str]]:
    """Compute feature matrix X (float32) for all candidate pairs."""
    a_idx = cands["a_idx"]
    b_idx = cands["b_idx"]
    m = len(a_idx)
    n_feat = len(FEATURE_NAMES)
    X = np.zeros((m, n_feat), dtype=np.float32)

    # Pre-bind data lists for fast indexing
    name_a = na["name_core"]
    name_b = nb["name_core"]
    toks_a = na["tokens_core"]
    toks_b = nb["tokens_core"]
    init_a = na["initials"]
    init_b = nb["initials"]
    leg_a = na["legal_form"]
    leg_b = nb["legal_form"]
    jur_a = na["jurisdiction"]
    jur_b = nb["jurisdiction"]
    city_a = na["city_norm"]
    city_b = nb["city_norm"]
    cp4_a = na["city_prefix4"]
    cp4_b = nb["city_prefix4"]
    addr_a = na["addr_norm"]
    addr_b = nb["addr_norm"]
    anum_a = na["addr_nums"]
    anum_b = nb["addr_nums"]
    ast_a = na["addr_streets"]
    ast_b = nb["addr_streets"]
    date_a = na["date_parsed"]
    date_b = nb["date_parsed"]
    ref_a = na["ref_clean"]
    ref_b = nb["ref_clean"]
    refb_a = na["ref_body"]
    refb_b = nb["ref_body"]
    idf = cands["idf"]

    # Vectorized retrieval & record flag columns
    X[:, 5] = cands["char3_cos"]
    X[:, 17] = na["n_core_tokens"][a_idx]
    X[:, 18] = nb["n_core_tokens"][b_idx]

    c1_h = cands["c1_hit"]
    c2f_h = cands["c2_fwd_hit"]
    c2r_h = cands["c2_rev_hit"]
    c3f_h = cands["c3_fwd_hit"]
    c3r_h = cands["c3_rev_hit"]
    X[:, 42] = c1_h
    X[:, 43] = c2f_h
    X[:, 44] = c2r_h
    X[:, 45] = c3f_h
    X[:, 46] = c3r_h
    X[:, 47] = cands["c2_rank"]
    X[:, 48] = cands["c3_rank"]
    X[:, 49] = cands["best_rank"]
    X[:, 50] = c1_h + np.maximum(c2f_h, c2r_h) + np.maximum(c3f_h, c3r_h)

    X[:, 51] = na["is_all_caps"][a_idx]
    X[:, 52] = nb["is_all_caps"][b_idx]
    X[:, 53] = na["has_abbrev_token"][a_idx]
    X[:, 54] = nb["has_abbrev_token"][b_idx]
    X[:, 55] = na["missing_jur"][a_idx]
    X[:, 56] = nb["missing_jur"][b_idx]
    X[:, 57] = na["missing_city"][a_idx]
    X[:, 58] = nb["missing_city"][b_idx]
    X[:, 59] = na["missing_addr"][a_idx]
    X[:, 60] = nb["missing_addr"][b_idx]
    X[:, 61] = na["missing_date"][a_idx]
    X[:, 62] = nb["missing_date"][b_idx]
    X[:, 63] = na["missing_ref"][a_idx]
    X[:, 64] = nb["missing_ref"][b_idx]

    # Pre-bind rapidfuzz C++ functions
    f_ratio = fuzz.ratio
    f_pratio = fuzz.partial_ratio
    f_tsort = fuzz.token_sort_ratio
    f_tset = fuzz.token_set_ratio
    f_jw = JaroWinkler.similarity

    a_list = a_idx.tolist()
    b_list = b_idx.tolist()

    for k in range(m):
        i = a_list[k]
        j = b_list[k]

        sa = name_a[i]
        sb = name_b[j]
        if sa and sb:
            if sa == sb:
                X[k, 0] = 100.0
                X[k, 1] = 100.0
                X[k, 2] = 100.0
                X[k, 3] = 100.0
                X[k, 4] = 1.0
                X[k, 6] = 1.0
                X[k, 7] = 1.0
                X[k, 8] = 1.0
                X[k, 9] = 1.0
                X[k, 16] = 1.0
            else:
                X[k, 0] = f_ratio(sa, sb)
                X[k, 1] = f_pratio(sa, sb)
                X[k, 2] = f_tsort(sa, sb)
                X[k, 3] = f_tset(sa, sb)
                X[k, 4] = f_jw(sa, sb)

                ta = toks_a[i]
                tb = toks_b[j]
                set_a = set(ta)
                set_b = set(tb)
                shared = set_a & set_b

                sum_idf_a = sum(idf.get(t, 1.0) for t in set_a)
                sum_idf_b = sum(idf.get(t, 1.0) for t in set_b)
                sum_idf_sh = sum(idf.get(t, 1.0) for t in shared)
                X[k, 6] = sum_idf_sh / sum_idf_a if sum_idf_a > 0 else 0.0
                X[k, 7] = sum_idf_sh / sum_idf_b if sum_idf_b > 0 else 0.0

                unm_a = [t for t in set_a if t not in shared]
                unm_b = [t for t in set_b if t not in shared]

                matched_a = len(shared)
                extra_a = 0
                extra_idf_a = 0.0
                for t in unm_a:
                    if any(f_ratio(t, tb_tok) >= 85.0 for tb_tok in unm_b):
                        matched_a += 1
                    else:
                        extra_a += 1
                        extra_idf_a += idf.get(t, 1.0)

                matched_b = len(shared)
                extra_b = 0
                extra_idf_b = 0.0
                for t in unm_b:
                    if any(f_ratio(t, ta_tok) >= 85.0 for ta_tok in unm_a):
                        matched_b += 1
                    else:
                        extra_b += 1
                        extra_idf_b += idf.get(t, 1.0)

                X[k, 8] = matched_a / len(set_a) if set_a else 0.0
                X[k, 9] = matched_b / len(set_b) if set_b else 0.0
                X[k, 10] = extra_a
                X[k, 11] = extra_b
                X[k, 12] = extra_idf_a
                X[k, 13] = extra_idf_b

                # Prefix relation
                la, lb = len(ta), len(tb)
                if la < lb and tb[:la] == ta:
                    X[k, 14] = 1.0
                elif lb < la and ta[:lb] == tb:
                    X[k, 14] = 1.0

                # Acronym match & compact equal
                ca = sa.replace(" ", "")
                cb = sb.replace(" ", "")
                if ca == cb:
                    X[k, 16] = 1.0
                ia, ib = init_a[i], init_b[j]
                if (len(ia) >= 2 and ia == cb) or (len(ib) >= 2 and ib == ca):
                    X[k, 15] = 1.0

                X[k, 19] = abs(len(sa) - len(sb))

        # Legal form
        lfa, lfb = leg_a[i], leg_b[j]
        if not lfa or not lfb:
            X[k, 22] = 1.0
        elif lfa == lfb:
            X[k, 20] = 1.0
        else:
            X[k, 21] = 1.0

        # Jurisdiction
        ja, jb = jur_a[i], jur_b[j]
        if not ja or not jb:
            X[k, 25] = 1.0
        elif ja == jb:
            X[k, 23] = 1.0
        else:
            X[k, 24] = 1.0

        # City
        ca_n, cb_n = city_a[i], city_b[j]
        if not ca_n or not cb_n:
            X[k, 28] = 1.0
            X[k, 29] = -1.0
        elif ca_n == cb_n:
            X[k, 26] = 1.0
            X[k, 29] = 100.0
        elif len(ca_n) >= 3 and len(cb_n) >= 3 and (ca_n.startswith(cb_n) or cb_n.startswith(ca_n)):
            X[k, 26] = 1.0
            X[k, 29] = f_ratio(ca_n, cb_n)
        else:
            X[k, 27] = 1.0
            X[k, 29] = f_ratio(ca_n, cb_n)

        # Address
        aa_n, ab_n = addr_a[i], addr_b[j]
        if not aa_n or not ab_n:
            X[k, 34] = 1.0
            X[k, 30] = -1.0
        else:
            X[k, 30] = 100.0 if aa_n == ab_n else f_ratio(aa_n, ab_n)
            na_s, nb_s = anum_a[i], anum_b[j]
            if na_s and nb_s:
                if na_s & nb_s:
                    X[k, 31] = 1.0
                else:
                    X[k, 32] = 1.0
            sta, stb = ast_a[i], ast_b[j]
            if sta and stb:
                X[k, 33] = len(sta & stb) / max(len(sta), len(stb))

        # Date
        da, db = date_a[i], date_b[j]
        pa, pb = da[5], db[5]
        if pa == "none" or pb == "none":
            X[k, 39] = 1.0
        else:
            if da[0] == db[0]:
                X[k, 35] = 1.0
            else:
                X[k, 36] = 1.0
            if pa == "full" and pb == "full":
                if _dates_match_full(da, db):
                    X[k, 37] = 1.0
                else:
                    X[k, 38] = 1.0

        # Registry ref
        if ref_a[i] and ref_b[j]:
            X[k, 40] = 1.0
            if refb_a[i] and refb_a[i] == refb_b[j]:
                X[k, 41] = 1.0

    return X, FEATURE_NAMES
