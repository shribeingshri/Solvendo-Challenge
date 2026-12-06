"""Regression tests for leakage isolation, determinism, city prefix bug, and time guard."""
import csv
from pathlib import Path

import numpy as np
import pandas as pd

from src.blocking import generate_candidates
from src.decide import apply_decisions
from src.features import FEATURE_NAMES, compute_features
from src.normalize import load_token_maps, normalize_dataframe
from src.pipeline import run_pipeline
from train.nested_eval import (
    build_connected_components,
    cross_fit_stage1_inner,
    learn_maps_from_pos_df,
)

BASE_DIR = Path(__file__).resolve().parents[1]
F_IDX = {name: i for i, name in enumerate(FEATURE_NAMES)}


def test_cross_stage_leakage_guard():
    """No Stage 2 training row's Stage 1 score may come from a model that saw its label.

    Each group has a unique one-hot group column in X. If a Stage 1 model trained on row i,
    it could use that column; an honest out-of-fold model never saw group i and cannot
    separate swapped-label groups better than chance.
    """
    rng = np.random.default_rng(7)
    n_groups = 20
    rows_per_group = 6
    n = n_groups * rows_per_group
    X = np.zeros((n, n_groups + 2), dtype=np.float32)
    y = np.zeros(n, dtype=np.int8)
    groups = np.repeat(np.arange(n_groups, dtype=np.int32), rows_per_group)

    for g in range(n_groups):
        s, e = g * rows_per_group, (g + 1) * rows_per_group
        X[s:e, g] = 1.0  # group identity only (zero signal out-of-fold)
        X[s:e, -2:] = rng.normal(0, 1, size=(rows_per_group, 2)).astype(np.float32)
        y[s:e] = 1 if g % 2 == 0 else 0

    oof_p1, fold_id, models = cross_fit_stage1_inner(X, y, groups, n_splits=5, seed=42)
    assert len(models) == 5
    # Out-of-fold predictions cannot exploit group-identity leakage
    acc_oof = float(((oof_p1 >= 0.5).astype(int) == y).mean())
    assert acc_oof < 0.70, f"Unexpectedly high OOF accuracy {acc_oof}; cross-stage leakage suspected"


def test_outer_fold_map_isolation():
    df_a = pd.DataFrame(
        [
            {"record_id": "A1", "name": "Alpha Inds", "city": "Ham"},
            {"record_id": "A2", "name": "Beta Inds", "city": "Ham"},
            {"record_id": "A3", "name": "Gamma Inds", "city": "Ham"},
            {"record_id": "A4", "name": "Delta Zzzx", "city": "Xyz"},
        ]
    ).set_index("record_id")
    df_b = pd.DataFrame(
        [
            {"record_id": "B1", "name": "Alpha Industries", "city": "Hamburg"},
            {"record_id": "B2", "name": "Beta Industries", "city": "Hamburg"},
            {"record_id": "B3", "name": "Gamma Industries", "city": "Hamburg"},
            {"record_id": "B4", "name": "Delta Zzzxlong", "city": "Xyzlong"},
        ]
    ).set_index("record_id")

    train_pos = pd.DataFrame(
        [
            {"a_record_id": "A1", "b_record_id": "B1"},
            {"a_record_id": "A2", "b_record_id": "B2"},
            {"a_record_id": "A3", "b_record_id": "B3"},
        ]
    )
    tm, cm = learn_maps_from_pos_df(df_a, df_b, train_pos)
    assert cm.get("ham") == "hamburg"
    assert "zzzx" not in tm
    assert "xyz" not in cm


def test_connected_components_group_shared_b():
    df_k = pd.DataFrame(
        [
            {"a_record_id": "A1", "b_record_id": "B1"},
            {"a_record_id": "A2", "b_record_id": "B1"},
            {"a_record_id": "A3", "b_record_id": ""},
        ]
    )
    comps = build_connected_components(df_k)
    assert ["A1", "A2"] in comps
    assert ["A3"] in comps


def test_deterministic_blocking_ties():
    cols = ["record_id", "name", "jurisdiction", "city", "address_line", "incorporated", "registry_ref"]
    df_a = pd.DataFrame(
        [{"record_id": f"A{i:06d}", "name": "Alpha Beta Corp", "jurisdiction": "US", "city": "", "address_line": "", "incorporated": "", "registry_ref": ""} for i in range(4)]
    )[cols]
    df_b = pd.DataFrame(
        [{"record_id": f"B{j:06d}", "name": "Alpha Beta Corp", "jurisdiction": "US", "city": "", "address_line": "", "incorporated": "", "registry_ref": ""} for j in range(12)]
    )[cols]
    tm, cm = load_token_maps(BASE_DIR / "artifacts" / "token_maps.json")
    na = normalize_dataframe(df_a, tm, cm)
    nb = normalize_dataframe(df_b, tm, cm)

    c1 = generate_candidates(na, nb, c3_topk=4, cap_per_a=5)
    c2 = generate_candidates(na, nb, c3_topk=4, cap_per_a=5)
    assert np.array_equal(c1["a_idx"], c2["a_idx"])
    assert np.array_equal(c1["b_idx"], c2["b_idx"])


def test_city_prefix_no_false_match():
    tm, cm = load_token_maps(BASE_DIR / "artifacts" / "token_maps.json")
    cols = ["record_id", "name", "jurisdiction", "city", "address_line", "incorporated", "registry_ref"]
    df_a = pd.DataFrame(
        [
            {"record_id": "A1", "name": "Acme Corp", "jurisdiction": "US", "city": "San Francisco", "address_line": "", "incorporated": "", "registry_ref": ""},
            {"record_id": "A2", "name": "Beta GmbH", "jurisdiction": "DE", "city": "Ham", "address_line": "", "incorporated": "", "registry_ref": ""},
        ]
    )[cols]
    df_b = pd.DataFrame(
        [
            {"record_id": "B1", "name": "Acme Corp", "jurisdiction": "US", "city": "San Diego", "address_line": "", "incorporated": "", "registry_ref": ""},
            {"record_id": "B2", "name": "Beta GmbH", "jurisdiction": "DE", "city": "Hamburg", "address_line": "", "incorporated": "", "registry_ref": ""},
        ]
    )[cols]
    na = normalize_dataframe(df_a, tm, cm)
    nb = normalize_dataframe(df_b, tm, cm)
    cands = {
        "a_idx": np.array([0, 1], dtype=np.int32),
        "b_idx": np.array([0, 1], dtype=np.int32),
        "c1_hit": np.array([1, 1], dtype=np.int8),
        "c2_fwd_hit": np.array([0, 0], dtype=np.int8),
        "c2_rev_hit": np.array([0, 0], dtype=np.int8),
        "c3_fwd_hit": np.array([1, 1], dtype=np.int8),
        "c3_rev_hit": np.array([1, 1], dtype=np.int8),
        "c2_rank": np.array([999, 999], dtype=np.int16),
        "c3_rank": np.array([1, 1], dtype=np.int16),
        "best_rank": np.array([1, 1], dtype=np.int16),
        "char3_cos": np.array([1.0, 1.0], dtype=np.float32),
        "idf": {},
    }
    X, fnames = compute_features(na, nb, cands)
    assert X.shape[1] == len(fnames) == len(FEATURE_NAMES)
    assert X[0, F_IDX["city_conflict"]] == 1.0
    assert X[0, F_IDX["city_agree"]] == 0.0
    assert X[1, F_IDX["city_agree"]] == 1.0


def test_decisions_multi_match_zero_match_and_sorted():
    a_idx = np.array([0, 0, 0, 1], dtype=np.int32)
    b_idx = np.array([2, 0, 1, 0], dtype=np.int32)
    p2 = np.array([0.90, 0.90, 0.85, 0.10], dtype=np.float32)
    out = apply_decisions(
        a_idx,
        b_idx,
        p2,
        ["A000001", "A000002"],
        ["B000000", "B000001", "B000002"],
        threshold=0.55,
        enforce_b_ownership=False,
        cap_per_a=2,
    )
    assert out == [("A000001", "B000000"), ("A000001", "B000002")]


def test_time_guard_writes_valid_output(tmp_path: Path, monkeypatch):
    a_csv = tmp_path / "a.csv"
    b_csv = tmp_path / "b.csv"
    out_csv = tmp_path / "out.csv"
    with open(a_csv, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["record_id", "name", "jurisdiction", "city", "address_line", "incorporated", "registry_ref"])
        w.writerow(["A000001", "Alpha Logistics Ltd", "GB", "London", "10 High St", "2010-01-02", "A001"])
    with open(b_csv, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["record_id", "name", "jurisdiction", "city", "address_line", "incorporated", "registry_ref"])
        w.writerow(["B000001", "Alpha Logistics Limited", "GB", "London", "10 High Street", "2010-01-02", "B001"])

    monkeypatch.setenv("TIME_BUDGET_SEC", "0.001")
    monkeypatch.delenv("RUN_START_EPOCH", raising=False)
    run_pipeline(a_csv, b_csv, out_csv)
    lines = out_csv.read_text(encoding="utf-8").strip().splitlines()
    assert lines == ["A000001,B000001"]
