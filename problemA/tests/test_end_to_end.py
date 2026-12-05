"""End-to-end and Section 15 trap tests."""
import csv
from pathlib import Path

from src.blocking import generate_candidates
from src.features import FEATURE_NAMES, compute_features
from src.io_utils import load_register
from src.normalize import load_token_maps, normalize_dataframe
from src.pipeline import run_pipeline

BASE_DIR = Path(__file__).resolve().parents[1]
F_IDX = {name: i for i, name in enumerate(FEATURE_NAMES)}


def _feat_for_pair(row_a: dict, row_b: dict):
    import pandas as pd

    tm, cm = load_token_maps(BASE_DIR / "artifacts" / "token_maps.json")
    cols = ["record_id", "name", "jurisdiction", "city", "address_line", "incorporated", "registry_ref"]
    df_a = pd.DataFrame([{c: row_a.get(c, "") for c in cols}])
    df_b = pd.DataFrame([{c: row_b.get(c, "") for c in cols}])
    na = normalize_dataframe(df_a, tm, cm)
    nb = normalize_dataframe(df_b, tm, cm)
    cands = generate_candidates(na, nb)
    if len(cands["a_idx"]) == 0:
        # Force pair for feature check
        import numpy as np
        cands = {
            "a_idx": np.array([0], dtype=np.int32),
            "b_idx": np.array([0], dtype=np.int32),
            "c1_hit": np.array([0], dtype=np.int8),
            "c2_fwd_hit": np.array([0], dtype=np.int8),
            "c2_rev_hit": np.array([0], dtype=np.int8),
            "c3_fwd_hit": np.array([0], dtype=np.int8),
            "c3_rev_hit": np.array([0], dtype=np.int8),
            "c2_rank": np.array([999], dtype=np.int16),
            "c3_rank": np.array([999], dtype=np.int16),
            "best_rank": np.array([999], dtype=np.int16),
            "char3_cos": np.array([0.0], dtype=np.float32),
            "idf": cands["idf"],
        }
    X, _ = compute_features(na, nb, cands)
    return X[0]


def test_trap1_prefix_names_extra_rare_tokens():
    x = _feat_for_pair(
        {"record_id": "A000001", "name": "Tata Steel Ltd"},
        {"record_id": "B000001", "name": "Tata Steel Long Products Ltd"},
    )
    assert x[F_IDX["prefix_relation"]] == 1.0
    assert x[F_IDX["extra_tokens_b"]] == 2.0
    assert x[F_IDX["extra_idf_b"]] > 0.0


def test_trap2_jurisdiction_conflict_vs_missing():
    x_conf = _feat_for_pair(
        {"record_id": "A1", "name": "Acme Ltd", "jurisdiction": "FR"},
        {"record_id": "B1", "name": "Acme Ltd", "jurisdiction": "AE"},
    )
    assert x_conf[F_IDX["jur_conflict"]] == 1.0
    assert x_conf[F_IDX["jur_agree"]] == 0.0

    x_miss = _feat_for_pair(
        {"record_id": "A1", "name": "Acme Ltd", "jurisdiction": ""},
        {"record_id": "B1", "name": "Acme Ltd", "jurisdiction": "AE"},
    )
    assert x_miss[F_IDX["jur_missing"]] == 1.0
    assert x_miss[F_IDX["jur_conflict"]] == 0.0


def test_trap3_legal_form_conflict():
    x = _feat_for_pair(
        {"record_id": "A1", "name": "Acme Ltd"},
        {"record_id": "B1", "name": "Acme Inc"},
    )
    assert x[F_IDX["legal_conflict"]] == 1.0
    assert x[F_IDX["legal_agree"]] == 0.0


def test_trap4_and_5_dates():
    x_yr = _feat_for_pair(
        {"record_id": "A1", "name": "Acme", "incorporated": "1992"},
        {"record_id": "B1", "name": "Acme", "incorporated": "1992-06-02"},
    )
    assert x_yr[F_IDX["date_year_agree"]] == 1.0
    assert x_yr[F_IDX["date_full_conflict"]] == 0.0

    x_amb = _feat_for_pair(
        {"record_id": "A1", "name": "Acme", "incorporated": "04/12/2004"},
        {"record_id": "B1", "name": "Acme", "incorporated": "2004-04-12"},
    )
    assert x_amb[F_IDX["date_full_agree"]] == 1.0
    assert x_amb[F_IDX["date_full_conflict"]] == 0.0


def test_trap6_reordered_words():
    x = _feat_for_pair(
        {"record_id": "A1", "name": "Reliance Industries Ltd"},
        {"record_id": "B1", "name": "Industries Reliance Ltd"},
    )
    assert x[F_IDX["token_sort_ratio"]] == 100.0


def test_trap8_9_10_end_to_end_csv_quirks_and_ids(tmp_path: Path):
    a_csv = tmp_path / "a.csv"
    b_csv = tmp_path / "b.csv"
    out_csv = tmp_path / "matches.csv"

    # Write with UTF-8 BOM, quoted commas, leading zeros, and duplicate row
    with open(a_csv, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["record_id", "name", "jurisdiction", "city", "address_line", "incorporated", "registry_ref"])
        w.writerow(["A000001", "Zeta, Alpha & Sons Pvt Ltd", "IN", "Mumbai", "12, Main Rd", "1995-05-01", "A0012345"])
        w.writerow(["A000001", "Zeta, Alpha & Sons Pvt Ltd", "IN", "Mumbai", "12, Main Rd", "1995-05-01", "A0012345"])
        w.writerow(["A000002", "Unmatched Corp", "US", "Chicago", "", "2001", ""])

    with open(b_csv, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["record_id", "name", "jurisdiction", "city", "address_line", "incorporated", "registry_ref"])
        w.writerow(["B000099", "ZETA ALPHA AND SONS PRIVATE LIMITED", "IN", "Bombay", "12 Main Road", "01/05/1995", "B0012345"])
        w.writerow(["B000100", "Completely Different Co", "DE", "Berlin", "", "1980", ""])

    df_a = load_register(a_csv)
    assert df_a.loc[0, "registry_ref"] == "A0012345"

    run_pipeline(a_csv, b_csv, out_csv)
    lines = out_csv.read_text(encoding="utf-8").strip().splitlines()
    assert lines == ["A000001,B000099"]
