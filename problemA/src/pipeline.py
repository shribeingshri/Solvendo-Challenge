"""Inference pipeline orchestration with adaptive time guard (Sections 13 & 14)."""
import os
import sys
import time
from pathlib import Path
from typing import Dict

import numpy as np

from src.blocking import generate_candidates
from src.decide import apply_decisions, load_threshold_config
from src.features import compute_features
from src.io_utils import load_register, write_matches
from src.normalize import load_token_maps, normalize_dataframe
from src.stage1 import load_stage1, predict_stage1
from src.stage2 import load_stage2, predict_stage2


def _cap_candidates_per_a(cands: Dict[str, object], max_per_a: int) -> Dict[str, object]:
    """Tighten candidate cap per A row in-place by (best_rank, -char3_cos)."""
    a_idx = cands["a_idx"]
    m = len(a_idx)
    if m == 0:
        return cands
    order = np.lexsort((-cands["char3_cos"], cands["best_rank"], a_idx))
    a_sorted = a_idx[order]
    keep_mask = np.zeros(m, dtype=bool)
    changes = np.flatnonzero(np.diff(a_sorted)) + 1
    starts = np.concatenate(([0], changes))
    ends = np.concatenate((changes, [m]))
    for s, e in zip(starts, ends):
        keep_mask[s : min(s + max_per_a, e)] = True
    sel = order[keep_mask]
    out = {}
    for k, v in cands.items():
        if isinstance(v, np.ndarray) and len(v) == m:
            out[k] = v[sel]
        else:
            out[k] = v
    return out


def run_pipeline(a_path: str | Path, b_path: str | Path, out_path: str | Path) -> None:
    t_start = time.perf_counter()
    budget = float(os.environ.get("TIME_BUDGET_SEC", "55.0"))
    run_epoch = os.environ.get("RUN_START_EPOCH")
    pre_elapsed = max(0.0, time.time() - float(run_epoch)) if run_epoch else 0.0
    guard_triggered = []

    def total_elapsed() -> float:
        return pre_elapsed + (time.perf_counter() - t_start)

    base_dir = Path(__file__).resolve().parents[1]
    art_dir = base_dir / "artifacts"

    # Load artifacts
    tm, cm = load_token_maps(art_dir / "token_maps.json")
    s1_art = load_stage1(art_dir / "stage1.pkl")
    s2_art = load_stage2(art_dir / "stage2.pkl")
    cfg = load_threshold_config(art_dir / "threshold.json")

    # 1. Load + Normalize
    t0 = time.perf_counter()
    df_a = load_register(a_path)
    df_b = load_register(b_path)
    na = normalize_dataframe(df_a, tm, cm)
    nb = normalize_dataframe(df_b, tm, cm)
    t1 = time.perf_counter()

    # 2. Blocking (with time guard)
    c3_topk, cap_per_a = 8, 15
    el1 = total_elapsed()
    if el1 > budget * 0.35:
        c3_topk, cap_per_a = 5, 10
        guard_triggered.append("blocking_tightened")
        print(f"WARNING: Time guard triggered before blocking ({el1:.2f}s > {budget*0.35:.1f}s); using c3_topk=5, cap=10")

    cands = generate_candidates(na, nb, c3_topk=c3_topk, cap_per_a=cap_per_a)
    t2 = time.perf_counter()

    # 3. Features (with time guard)
    el2 = total_elapsed()
    if el2 > budget * 0.55:
        cands = _cap_candidates_per_a(cands, max_per_a=10)
        guard_triggered.append("features_cap_10")
        print(f"WARNING: Time guard triggered before features ({el2:.2f}s > {budget*0.55:.1f}s); capped candidates to 10/A")

    X, _ = compute_features(na, nb, cands)
    t3 = time.perf_counter()

    # 4. Stage 1 & Stage 2 (with time guard)
    single_s1 = False
    el3 = total_elapsed()
    if el3 > budget * 0.78:
        single_s1 = True
        guard_triggered.append("stage1_single_model")
        print(f"WARNING: Time guard triggered before Stage 1 ({el3:.2f}s > {budget*0.78:.1f}s); using single Stage 1 model")

    p1, s1_stats = predict_stage1(
        s1_art, X, prefilter_thr=0.001, single_model=single_s1, return_stats=True
    )
    t_s2_0 = time.perf_counter()
    p2 = predict_stage2(s2_art, cands["a_idx"], cands["b_idx"], p1)
    t_s2 = time.perf_counter() - t_s2_0
    t4 = time.perf_counter()

    # 5. Decide & Write
    pairs = apply_decisions(
        cands["a_idx"],
        cands["b_idx"],
        p2,
        na["record_id"],
        nb["record_id"],
        threshold=cfg["threshold"],
        enforce_b_ownership=cfg.get("enforce_b_ownership", False),
        cap_per_a=cfg.get("cap_per_a", 5),
    )
    n_written = write_matches(out_path, pairs)
    t5 = time.perf_counter()

    print("Stage timings (single-threaded):")
    print(f"  Load + Normalize : {t1 - t0:6.2f}s ({na['n']:,} A, {nb['n']:,} B)")
    print(f"  Blocking         : {t2 - t1:6.2f}s ({len(cands['a_idx']):,} candidates)")
    print(f"  Features         : {t3 - t2:6.2f}s ({X.shape[1]} features)")
    print(
        f"  Stage 1 + 2      : {t4 - t3:6.2f}s "
        f"(m0={s1_stats['t_m0']:.2f}s, m1..4={s1_stats['t_rest']:.2f}s on {s1_stats['n_kept_5avg']:,}/{s1_stats['n_total']:,}, s2={t_s2:.2f}s)"
    )
    print(f"  Decide + Write   : {t5 - t4:6.2f}s ({n_written:,} matches written)")
    print(f"  Total (pipeline) : {t5 - t_start:6.2f}s")
    if pre_elapsed > 0:
        print(f"  Total (run.sh)   : {total_elapsed():6.2f}s (pre-pipeline={pre_elapsed:.2f}s)")
    print(f"  Time guard       : {guard_triggered if guard_triggered else 'none'}")


def main():
    if len(sys.argv) != 4:
        print("Usage: python -m src.pipeline <register_a.csv> <register_b.csv> <matches.csv>")
        sys.exit(2)
    run_pipeline(sys.argv[1], sys.argv[2], sys.argv[3])


if __name__ == "__main__":
    main()
