"""Phase 0: Exploratory Data Analysis (Section 5)."""
import csv
import re
from collections import Counter, defaultdict
from pathlib import Path
import random

import numpy as np
import pandas as pd


DATA_DIR = Path(__file__).resolve().parents[2] / "solvendo-problem-a"
OUT_REPORT = Path(__file__).resolve().parents[1] / "eda_report.md"


def load_csv(path: Path) -> pd.DataFrame:
    return pd.read_csv(path, dtype=str, keep_default_na=False)


def classify_date(val: str) -> str:
    val = val.strip()
    if not val:
        return "empty"
    if re.fullmatch(r"\d{4}", val):
        return "YYYY"
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", val):
        return "YYYY-MM-DD"
    if re.fullmatch(r"\d{1,2}/\d{1,2}/\d{4}", val):
        p1, p2, _ = val.split("/")
        a, b = int(p1), int(p2)
        if a > 12 and b <= 12:
            return "DD/MM/YYYY (unambiguous)"
        if b > 12 and a <= 12:
            return "MM/DD/YYYY (unambiguous)"
        if a <= 12 and b <= 12:
            return "DD/MM or MM/DD (ambiguous)"
        return "invalid_slash_date"
    if re.fullmatch(r"\d{1,2}\s+[A-Za-z]{3,9}\s+\d{4}", val):
        return "D Mon YYYY"
    if re.fullmatch(r"[A-Za-z]{3,9}\s+\d{1,2},?\s+\d{4}", val):
        return "Mon D, YYYY"
    if re.fullmatch(r"\d{4}/\d{2}/\d{2}", val):
        return "YYYY/MM/DD"
    return f"other ({val[:20]})"


def main():
    random.seed(42)
    df_a = load_csv(DATA_DIR / "register_a.csv")
    df_b = load_csv(DATA_DIR / "register_b.csv")
    df_k = load_csv(DATA_DIR / "sample_key.csv")

    lines = []
    def log(s=""):
        print(s)
        lines.append(s)

    log("# Phase 0: EDA Report\n")

    # 1. Row counts, columns, missing rate
    log("## 1. Row counts, columns, missing rates")
    log(f"- `register_a.csv`: {len(df_a):,} rows, columns: {list(df_a.columns)}")
    log(f"- `register_b.csv`: {len(df_b):,} rows, columns: {list(df_b.columns)}")
    log(f"- `sample_key.csv`: {len(df_k):,} rows, columns: {list(df_k.columns)}")
    log("\nMissing rates (empty string):")
    log("| Column | A missing % | B missing % |")
    log("|---|---:|---:|")
    for col in df_a.columns:
        ma = (df_a[col].str.strip() == "").mean() * 100
        mb = (df_b[col].str.strip() == "").mean() * 100 if col in df_b.columns else 0.0
        log(f"| `{col}` | {ma:.2f}% | {mb:.2f}% |")

    # Check duplicate record_ids or duplicate rows
    log(f"\n- Unique `record_id` in A: {df_a['record_id'].nunique():,} / {len(df_a):,}")
    log(f"- Unique `record_id` in B: {df_b['record_id'].nunique():,} / {len(df_b):,}")

    # 2. Date formats
    log("\n## 2. Distinct date formats in `incorporated`")
    for label, df in [("A", df_a), ("B", df_b)]:
        counts = Counter(classify_date(v) for v in df["incorporated"])
        log(f"\n### Register {label}")
        for k, v in counts.most_common(15):
            log(f"- `{k}`: {v:,} ({v/len(df)*100:.2f}%)")

    # 3. Jurisdiction values
    log("\n## 3. `jurisdiction` values")
    for label, df in [("A", df_a), ("B", df_b)]:
        vals = df["jurisdiction"].str.strip()
        non_empty = vals[vals != ""]
        upper_counts = Counter(non_empty.str.upper())
        case_diffs = [v for v in non_empty.unique() if v != v.upper()]
        invalid = [k for k in upper_counts if not re.fullmatch(r"[A-Z]{2}", k)]
        log(f"- Register {label}: {len(upper_counts)} unique upper codes, {len(case_diffs)} non-uppercase variants ({case_diffs[:10]}), invalid codes: {invalid}")
        log(f"  Top 15: {upper_counts.most_common(15)}")

    # 4. sample_key.csv distribution
    log("\n## 4. `sample_key.csv` match count distribution")
    a_to_bs = defaultdict(list)
    b_to_as = defaultdict(list)
    for _, row in df_k.iterrows():
        a_id = row["a_record_id"].strip()
        b_id = row["b_record_id"].strip()
        if b_id:
            a_to_bs[a_id].append(b_id)
            b_to_as[b_id].append(a_id)
        else:
            a_to_bs.setdefault(a_id, [])

    n_sampled_a = len(a_to_bs)
    match_counts = Counter(len(bs) for bs in a_to_bs.values())
    zero_frac = match_counts.get(0, 0) / n_sampled_a if n_sampled_a else 0
    log(f"- Unique sampled A rows: {n_sampled_a:,}")
    log(f"- Total positive pairs in key: {sum(len(bs) for bs in a_to_bs.values()):,}")
    log(f"- Fraction of sampled A rows with 0 matches: {zero_frac:.4f} ({match_counts.get(0, 0)}/{n_sampled_a})")
    for k in sorted(match_counts):
        log(f"  - {k} matches: {match_counts[k]:,} ({match_counts[k]/n_sampled_a*100:.2f}%)")

    # 5. B row appearing under more than one A row
    log("\n## 5. B-to-A multiplicity in `sample_key.csv`")
    multi_b = {b: as_list for b, as_list in b_to_as.items() if len(set(as_list)) > 1}
    log(f"- Unique B rows in key: {len(b_to_as):,}")
    log(f"- B rows appearing under >1 A row: {len(multi_b)}")
    if multi_b:
        for b, as_list in list(multi_b.items())[:10]:
            log(f"  - `{b}` -> {as_list}")

    # Build lookup dicts
    a_idx = df_a.set_index("record_id")
    b_idx = df_b.set_index("record_id")

    # 6. 30 random matched pairs
    log("\n## 6. 30 random matched pairs (`name_a | name_b`)")
    pos_pairs = [(a, b) for a, bs in a_to_bs.items() for b in bs]
    sample_30 = random.sample(pos_pairs, min(30, len(pos_pairs)))
    for a_id, b_id in sample_30:
        ra = a_idx.loc[a_id]
        rb = b_idx.loc[b_id]
        log(f"- `{a_id}` ({ra['jurisdiction']}, {ra['incorporated']}) `{ra['name']}`  |  `{b_id}` ({rb['jurisdiction']}, {rb['incorporated']}) `{rb['name']}`")

    # 7. 30 pairs sharing a name (case-insensitive) NOT in the key
    log("\n## 7. 30 pairs sharing exact lowercased name NOT in key (sampled A rows)")
    b_by_lower_name = defaultdict(list)
    for b_id, name in zip(df_b["record_id"], df_b["name"]):
        b_by_lower_name[name.strip().casefold()].append(b_id)

    decoy_pairs = []
    pos_set = set(pos_pairs)
    for a_id in a_to_bs:
        ra = a_idx.loc[a_id]
        nm = ra["name"].strip().casefold()
        for b_id in b_by_lower_name.get(nm, []):
            if (a_id, b_id) not in pos_set:
                decoy_pairs.append((a_id, b_id))
    log(f"- Found {len(decoy_pairs)} exact-lowercased-name non-matching pairs for sampled A rows.")
    for a_id, b_id in decoy_pairs[:30]:
        ra = a_idx.loc[a_id]
        rb = b_idx.loc[b_id]
        log(f"- `{a_id}` ({ra['jurisdiction']}, {ra['city']}, {ra['incorporated']}) `{ra['name']}` | `{b_id}` ({rb['jurisdiction']}, {rb['city']}, {rb['incorporated']}) `{rb['name']}`")

    # 8. Is sample_key.csv random across A?
    log("\n## 8. Sample representativeness vs all of A")
    sampled_a_df = df_a[df_a["record_id"].isin(a_to_bs.keys())]
    log("| Metric | All A | Sampled A |")
    log("|---|---:|---:|")
    for col in ["jurisdiction", "city", "address_line", "incorporated", "registry_ref"]:
        ma_all = (df_a[col].str.strip() == "").mean() * 100
        ma_smp = (sampled_a_df[col].str.strip() == "").mean() * 100
        log(f"| Missing `{col}` % | {ma_all:.2f}% | {ma_smp:.2f}% |")
    len_all = df_a["name"].str.len().mean()
    len_smp = sampled_a_df["name"].str.len().mean()
    log(f"| Mean name length | {len_all:.2f} | {len_smp:.2f} |")

    jur_all = df_a["jurisdiction"].str.strip().str.upper().value_counts(normalize=True).head(8)
    jur_smp = sampled_a_df["jurisdiction"].str.strip().str.upper().value_counts(normalize=True)
    log("\nTop jurisdiction shares (All A vs Sampled A):")
    for j, p in jur_all.items():
        log(f"- `{j or '<empty>'}`: All={p*100:.2f}%, Sample={jur_smp.get(j, 0)*100:.2f}%")

    # 9. registry_ref agreement
    log("\n## 9. `registry_ref` analysis on known matches")
    both_present = 0
    exact_eq = 0
    prefix_eq = 0
    suffix_eq = 0
    examples = []
    for a_id, b_id in pos_pairs:
        ra = a_idx.loc[a_id]["registry_ref"].strip().upper()
        rb = b_idx.loc[b_id]["registry_ref"].strip().upper()
        if ra and rb:
            both_present += 1
            if ra == rb:
                exact_eq += 1
            if ra[1:] == rb[1:] and len(ra) > 2:
                suffix_eq += 1
            if ra[:4] == rb[:4]:
                prefix_eq += 1
            if len(examples) < 10:
                examples.append((ra, rb))
    log(f"- Known positive pairs with both `registry_ref` present: {both_present}/{len(pos_pairs)}")
    log(f"- Exact equal: {exact_eq}, same after 1st char: {suffix_eq}, same first 4 chars: {prefix_eq}")
    log(f"- Examples: {examples}")

    OUT_REPORT.write_text("\n".join(lines), encoding="utf-8")
    print(f"\nSaved EDA report to {OUT_REPORT}")


if __name__ == "__main__":
    main()
