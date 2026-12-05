"""Learn token abbreviation and city alias maps from sample_key.csv (Section 6)."""
import json
import re
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

import pandas as pd

DATA_DIR = Path(__file__).resolve().parents[2] / "solvendo-problem-a"
ARTIFACTS_DIR = Path(__file__).resolve().parents[1] / "artifacts"

# Seed list of common business abbreviations
SEED_TOKEN_MAP = {
    "inds": "industries",
    "ind": "industries",
    "intl": "international",
    "mfg": "manufacturing",
    "svcs": "services",
    "svc": "services",
    "bros": "brothers",
    "engg": "engineering",
    "eng": "engineering",
    "infra": "infrastructure",
    "pharma": "pharmaceuticals",
    "tech": "technologies",
    "natl": "national",
    "assoc": "associates",
    "dept": "department",
    "dist": "distribution",
    "equip": "equipment",
    "fin": "financial",
    "grp": "group",
    "hldgs": "holdings",
    "inv": "investments",
    "mgmt": "management",
    "mktg": "marketing",
    "prod": "products",
    "sys": "systems",
    "trans": "transport",
}

SEED_CITY_MAP = {
    "bombay": "mumbai",
    "munchen": "munich",
    "koln": "cologne",
    "bengaluru": "bangalore",
    "calcutta": "kolkata",
    "madras": "chennai",
}

LEGAL_SUFFIX_PATTERNS = [
    (r"\bprivate\s+limited\b", "pvt_ltd"),
    (r"\bpvt\s+ltd\b", "pvt_ltd"),
    (r"\bpvt\s+limited\b", "pvt_ltd"),
    (r"\bprivate\s+ltd\b", "pvt_ltd"),
    (r"\bpte\s+ltd\b", "pte_ltd"),
    (r"\bpte\s+limited\b", "pte_ltd"),
    (r"\bco\s+ltd\b", "co_ltd"),
    (r"\bco\s+limited\b", "co_ltd"),
    (r"\bcompany\s+limited\b", "co_ltd"),
    (r"\bkabushiki\s+kaisha\b", "kk"),
    (r"\bk\s+k\b", "kk"),
    (r"\bkk\b", "kk"),
    (r"\bn\s+v\b", "nv"),
    (r"\bnv\b", "nv"),
    (r"\bb\s+v\b", "bv"),
    (r"\bbv\b", "bv"),
    (r"\bs\s+a\s+r\s+l\b", "sarl"),
    (r"\bsarl\b", "sarl"),
    (r"\bs\s+r\s+l\b", "srl"),
    (r"\bsrl\b", "srl"),
    (r"\bs\s+a\b", "sa"),
    (r"\bsa\b", "sa"),
    (r"\baktiengesellschaft\b", "ag"),
    (r"\ba\s+g\b", "ag"),
    (r"\bag\b", "ag"),
    (r"\bg\s+m\s+b\s+h\b", "gmbh"),
    (r"\bgmbh\b", "gmbh"),
    (r"\bf\s+z\s+e\b", "fze"),
    (r"\bfze\b", "fze"),
    (r"\bl\s+l\s+c\b", "llc"),
    (r"\bllc\b", "llc"),
    (r"\bl\s+l\s+p\b", "llp"),
    (r"\bllp\b", "llp"),
    (r"\bltda\b", "ltda"),
    (r"\bplc\b", "plc"),
    (r"\blimited\b", "ltd"),
    (r"\bltd\b", "ltd"),
    (r"\blmt\b", "ltd"),
    (r"\bincorporated\b", "inc"),
    (r"\binc\b", "inc"),
    (r"\bcorporation\b", "corp"),
    (r"\bcorp\b", "corp"),
    (r"\bcompany\b", "co"),
    (r"\bco\b", "co"),
    (r"\bpvt\b", "pvt"),
    (r"\bpte\b", "pte"),
]


def basic_clean(s: str) -> str:
    s = unicodedata.normalize("NFKD", s)
    s = "".join(ch for ch in s if unicodedata.category(ch) != "Mn")
    s = s.casefold()
    s = s.replace("&", " and ")
    s = re.sub(r"[.,;:'\"()/\-]", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def strip_legal(s: str) -> str:
    for pat, _ in LEGAL_SUFFIX_PATTERNS:
        s = re.sub(pat, " ", s)
    return re.sub(r"\s+", " ", s).strip()


def is_subsequence(short: str, long: str) -> bool:
    if len(short) < 2 or len(short) >= len(long):
        return False
    if short[0] != long[0]:
        return False
    it = iter(long)
    return all(ch in it for ch in short)


def main():
    df_a = pd.read_csv(DATA_DIR / "register_a.csv", dtype=str, keep_default_na=False).set_index("record_id")
    df_b = pd.read_csv(DATA_DIR / "register_b.csv", dtype=str, keep_default_na=False).set_index("record_id")
    df_k = pd.read_csv(DATA_DIR / "sample_key.csv", dtype=str, keep_default_na=False)
    pos = df_k[df_k["b_record_id"].str.strip() != ""]

    pair_counts = Counter()
    for _, row in pos.iterrows():
        na = strip_legal(basic_clean(df_a.loc[row["a_record_id"], "name"]))
        nb = strip_legal(basic_clean(df_b.loc[row["b_record_id"], "name"]))
        ta = set(na.split()) - {"the", "and", "of"}
        tb = set(nb.split()) - {"the", "and", "of"}
        only_a = ta - tb
        only_b = tb - ta
        for wa in only_a:
            for wb in only_b:
                if is_subsequence(wa, wb):
                    pair_counts[(wa, wb)] += 1
                elif is_subsequence(wb, wa):
                    pair_counts[(wb, wa)] += 1

    # Keep maps seen >= 3 times with consistent direction (one abbr -> unique expansion)
    by_abbr = defaultdict(Counter)
    for (abbr, exp), cnt in pair_counts.items():
        if cnt >= 3:
            by_abbr[abbr][exp] = cnt

    learned_tokens = dict(SEED_TOKEN_MAP)
    for abbr, exps in by_abbr.items():
        best_exp, best_cnt = exps.most_common(1)[0]
        total = sum(exps.values())
        if best_cnt / total >= 0.8 and abbr not in learned_tokens:
            learned_tokens[abbr] = best_exp

    # Learn city aliases
    city_pairs = Counter()
    for _, row in pos.iterrows():
        ca = basic_clean(df_a.loc[row["a_record_id"], "city"])
        cb = basic_clean(df_b.loc[row["b_record_id"], "city"])
        if ca and cb and ca != cb:
            if len(ca) < len(cb) and (cb.startswith(ca) or is_subsequence(ca, cb)):
                city_pairs[(ca, cb)] += 1
            elif len(cb) < len(ca) and (ca.startswith(cb) or is_subsequence(cb, ca)):
                city_pairs[(cb, ca)] += 1

    learned_cities = dict(SEED_CITY_MAP)
    by_short_city = defaultdict(Counter)
    for (short_c, long_c), cnt in city_pairs.items():
        if cnt >= 3:
            by_short_city[short_c][long_c] = cnt
    for short_c, longs in by_short_city.items():
        best_long, best_cnt = longs.most_common(1)[0]
        if best_cnt / sum(longs.values()) >= 0.8 and short_c not in learned_cities:
            learned_cities[short_c] = best_long

    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
    out_path = ARTIFACTS_DIR / "token_maps.json"
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(
            {"token_map": learned_tokens, "city_map": learned_cities},
            f,
            indent=2,
            sort_keys=True,
        )
    print(f"Learned {len(learned_tokens)} token maps ({len(learned_tokens)-len(SEED_TOKEN_MAP)} from data) and {len(learned_cities)} city maps ({len(learned_cities)-len(SEED_CITY_MAP)} from data).")
    print("Data-learned token pairs:", {k: v for k, v in learned_tokens.items() if k not in SEED_TOKEN_MAP})
    print("Data-learned city pairs:", {k: v for k, v in learned_cities.items() if k not in SEED_CITY_MAP})


if __name__ == "__main__":
    main()
