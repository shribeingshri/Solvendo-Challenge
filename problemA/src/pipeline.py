"""Inference pipeline orchestration (Section 14)."""
import sys
import time
from pathlib import Path

from src.blocking import generate_candidates
from src.decide import apply_decisions, load_threshold_config
from src.features import compute_features
from src.io_utils import load_register, write_matches
from src.normalize import load_token_maps, normalize_dataframe
from src.stage1 import load_stage1, predict_stage1
from src.stage2 import load_stage2, predict_stage2


def run_pipeline(a_path: str | Path, b_path: str | Path, out_path: str | Path) -> None:
    t_start = time.perf_counter()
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

    # 2. Blocking
    cands = generate_candidates(na, nb)
    t2 = time.perf_counter()

    # 3. Features
    X, _ = compute_features(na, nb, cands)
    t3 = time.perf_counter()

    # 4. Stage 1 & Stage 2
    p1 = predict_stage1(s1_art, X)
    p2 = predict_stage2(s2_art, cands["a_idx"], cands["b_idx"], p1)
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

    print(f"Stage timings (single-threaded):")
    print(f"  Load + Normalize : {t1 - t0:6.2f}s ({na['n']:,} A, {nb['n']:,} B)")
    print(f"  Blocking         : {t2 - t1:6.2f}s ({len(cands['a_idx']):,} candidates)")
    print(f"  Features         : {t3 - t2:6.2f}s ({X.shape[1]} features)")
    print(f"  Stage 1 + 2      : {t4 - t3:6.2f}s")
    print(f"  Decide + Write   : {t5 - t4:6.2f}s ({n_written:,} matches written)")
    print(f"  Total            : {t5 - t_start:6.2f}s")


def main():
    if len(sys.argv) != 4:
        print("Usage: python -m src.pipeline <register_a.csv> <register_b.csv> <matches.csv>")
        sys.exit(2)
    run_pipeline(sys.argv[1], sys.argv[2], sys.argv[3])


if __name__ == "__main__":
    main()
