"""Normalization functions and batch dataframe normalizer (Section 6)."""
import json
import re
import unicodedata
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

import numpy as np
import pandas as pd


STOPWORDS = {"the"}

# Ordered longest-first so multi-word suffixes match before single-word ones.
LEGAL_SUFFIX_RULES: List[Tuple[re.Pattern, str]] = [
    (re.compile(r"(?:^|\s)(private\s+limited|pvt\s+ltd|pvt\s+limited|private\s+ltd)$"), "pvt_ltd"),
    (re.compile(r"(?:^|\s)(pte\s+ltd|pte\s+limited)$"), "pte_ltd"),
    (re.compile(r"(?:^|\s)(co\s+ltd|co\s+limited|company\s+limited|company\s+ltd)$"), "co_ltd"),
    (re.compile(r"(?:^|\s)(kabushiki\s+kaisha|k\s+k|kk)$"), "kk"),
    (re.compile(r"(?:^|\s)(n\s+v|nv)$"), "nv"),
    (re.compile(r"(?:^|\s)(b\s+v|bv)$"), "bv"),
    (re.compile(r"(?:^|\s)(s\s+a\s+r\s+l|sarl)$"), "sarl"),
    (re.compile(r"(?:^|\s)(s\s+r\s+l|srl)$"), "srl"),
    (re.compile(r"(?:^|\s)(s\s+a|sa)$"), "sa"),
    (re.compile(r"(?:^|\s)(aktiengesellschaft|a\s+g|ag)$"), "ag"),
    (re.compile(r"(?:^|\s)(g\s+m\s+b\s+h|gmbh)$"), "gmbh"),
    (re.compile(r"(?:^|\s)(f\s+z\s+e|fze)$"), "fze"),
    (re.compile(r"(?:^|\s)(l\s+l\s+c|llc)$"), "llc"),
    (re.compile(r"(?:^|\s)(l\s+l\s+p|llp)$"), "llp"),
    (re.compile(r"(?:^|\s)(ltda)$"), "ltda"),
    (re.compile(r"(?:^|\s)(plc)$"), "plc"),
    (re.compile(r"(?:^|\s)(limited|ltd|lmt)$"), "ltd"),
    (re.compile(r"(?:^|\s)(incorporated|inc)$"), "inc"),
    (re.compile(r"(?:^|\s)(corporation|corp)$"), "corp"),
    (re.compile(r"(?:^|\s)(company|co)$"), "co"),
    (re.compile(r"(?:^|\s)(private|pvt)$"), "pvt"),
    (re.compile(r"(?:^|\s)(pte)$"), "pte"),
]

ADDR_ABBREV_MAP = {
    "st": "street",
    "str": "street",
    "rd": "road",
    "ave": "avenue",
    "av": "avenue",
    "blvd": "boulevard",
    "ln": "lane",
    "dr": "drive",
    "nr": "near",
    "pt": "point",
    "chmbrs": "chambers",
    "bldg": "building",
    "fl": "floor",
    "ste": "suite",
    "ind": "industrial",
    "est": "estate",
    "ctr": "centre",
    "hse": "house",
}

MONTH_MAP = {
    "jan": 1, "january": 1,
    "feb": 2, "february": 2,
    "mar": 3, "march": 3,
    "apr": 4, "april": 4,
    "may": 5,
    "jun": 6, "june": 6,
    "jul": 7, "july": 7,
    "aug": 8, "august": 8,
    "sep": 9, "sept": 9, "september": 9,
    "oct": 10, "october": 10,
    "nov": 11, "november": 11,
    "dec": 12, "december": 12,
}

PUNCT_RE = re.compile(r"[.,;:'\"()/\-]+")
SPACE_RE = re.compile(r"\s+")
NON_ALNUM_RE = re.compile(r"[^A-Z0-9]+")

DATE_YYYY_RE = re.compile(r"^(\d{4})$")
DATE_ISO_RE = re.compile(r"^(\d{4})-(\d{1,2})-(\d{1,2})$")
DATE_SLASH_RE = re.compile(r"^(\d{1,2})/(\d{1,2})/(\d{4})$")
DATE_DMY_TEXT_RE = re.compile(r"^(\d{1,2})\s+([a-z]{3,9})\s+(\d{4})$")
DATE_MDY_TEXT_RE = re.compile(r"^([a-z]{3,9})\s+(\d{1,2}),?\s+(\d{4})$")


def strip_accents_and_casefold(s: str) -> str:
    """Step 1: Unicode NFKD, strip combining marks, casefold."""
    if not s:
        return ""
    # Fast ASCII path
    if s.isascii():
        return s.casefold()
    nfkd = unicodedata.normalize("NFKD", s)
    stripped = "".join(ch for ch in nfkd if unicodedata.category(ch) != "Mn")
    return stripped.casefold()


def clean_punctuation(s: str) -> str:
    """Step 2: Replace & with ' and ', punctuation with space, collapse whitespace."""
    if not s:
        return ""
    s = s.replace("&", " and ")
    s = PUNCT_RE.sub(" ", s)
    return SPACE_RE.sub(" ", s).strip()


def extract_legal_form(name_norm: str) -> Tuple[str, str]:
    """Step 4: Extract canonical legal suffix from normalized name string."""
    if not name_norm:
        return "", ""
    for pat, canon in LEGAL_SUFFIX_RULES:
        m = pat.search(name_norm)
        if m:
            core = (name_norm[: m.start()] + " " + name_norm[m.end() :]).strip()
            return core, canon
    return name_norm, ""


def normalize_name(
    name_raw: str, token_map: Dict[str, str]
) -> Dict[str, object]:
    """Normalize a single company name through steps 1-6."""
    raw = name_raw.strip()
    is_all_caps = bool(raw) and raw.upper() == raw and any(c.isalpha() for c in raw)

    s = strip_accents_and_casefold(raw)
    name_norm = clean_punctuation(s)
    core_str, legal_form = extract_legal_form(name_norm)

    raw_tokens = core_str.split() if core_str else []
    has_abbrev = False
    mapped_tokens: List[str] = []
    for tok in raw_tokens:
        if tok in STOPWORDS:
            continue
        if tok in token_map:
            has_abbrev = True
            mapped_tokens.append(token_map[tok])
        else:
            mapped_tokens.append(tok)

    name_core = " ".join(mapped_tokens)
    initials = "".join(t[0] for t in mapped_tokens if t)

    return {
        "name_raw": name_raw,
        "name_norm": name_norm,
        "name_core": name_core,
        "tokens_core": mapped_tokens,
        "legal_form": legal_form,
        "initials": initials,
        "is_all_caps": is_all_caps,
        "has_abbrev_token": has_abbrev,
        "n_core_tokens": len(mapped_tokens),
    }


def normalize_jurisdiction(jur: str) -> str:
    return jur.strip().upper()


def normalize_city(city: str, city_map: Dict[str, str]) -> Tuple[str, str]:
    s = clean_punctuation(strip_accents_and_casefold(city))
    if not s:
        return "", ""
    s = city_map.get(s, s)
    return s, s[:4]


def normalize_address(addr: str) -> Tuple[str, Set[str], Set[str]]:
    """Return (addr_norm, house_numbers, street_tokens)."""
    s = clean_punctuation(strip_accents_and_casefold(addr))
    if not s:
        return "", set(), set()
    tokens = []
    nums = set()
    street_toks = set()
    for tok in s.split():
        expanded = ADDR_ABBREV_MAP.get(tok, tok)
        tokens.append(expanded)
        if any(c.isdigit() for c in expanded):
            nums.add(expanded)
        else:
            street_toks.add(expanded)
    return " ".join(tokens), nums, street_toks


def parse_date(val: str) -> Tuple[int, int, int, int, int, str]:
    """Parse incorporated date.

    Returns (year, m1, d1, m2, d2, precision) where precision in {'none', 'year', 'full'}.
    m2, d2 are >0 only when DD/MM vs MM/DD is ambiguous.
    """
    s = val.strip()
    if not s or s in {"-", "N/A", "NA", "null", "None", "none"}:
        return (0, 0, 0, 0, 0, "none")

    m = DATE_YYYY_RE.match(s)
    if m:
        return (int(m.group(1)), 0, 0, 0, 0, "year")

    m = DATE_ISO_RE.match(s)
    if m:
        y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if 1 <= mo <= 12 and 1 <= d <= 31:
            return (y, mo, d, 0, 0, "full")
        return (y, 0, 0, 0, 0, "year")

    m = DATE_SLASH_RE.match(s)
    if m:
        a, b, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if a > 12 and 1 <= b <= 12:
            return (y, b, a, 0, 0, "full")
        if b > 12 and 1 <= a <= 12:
            return (y, a, b, 0, 0, "full")
        if 1 <= a <= 12 and 1 <= b <= 12:
            if a == b:
                return (y, a, b, 0, 0, "full")
            return (y, b, a, a, b, "full")
        return (y, 0, 0, 0, 0, "year")

    sl = s.lower()
    m = DATE_DMY_TEXT_RE.match(sl)
    if m:
        d, mon_s, y = int(m.group(1)), m.group(2), int(m.group(3))
        mo = MONTH_MAP.get(mon_s, 0)
        if mo:
            return (y, mo, d, 0, 0, "full")
        return (y, 0, 0, 0, 0, "year")

    m = DATE_MDY_TEXT_RE.match(sl)
    if m:
        mon_s, d, y = m.group(1), int(m.group(2)), int(m.group(3))
        mo = MONTH_MAP.get(mon_s, 0)
        if mo:
            return (y, mo, d, 0, 0, "full")
        return (y, 0, 0, 0, 0, "year")

    return (0, 0, 0, 0, 0, "none")


def normalize_registry_ref(ref: str) -> Tuple[str, str]:
    """Return (cleaned_ref, suffix_after_alpha_prefix)."""
    s = NON_ALNUM_RE.sub("", ref.strip().upper())
    if not s:
        return "", ""
    # Strip leading letter(s) to expose numeric body if present
    suffix = s.lstrip("ABCDEFGHIJKLMNOPQRSTUVWXYZ")
    return s, suffix


def load_token_maps(path: str | Path) -> Tuple[Dict[str, str], Dict[str, str]]:
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    return data.get("token_map", {}), data.get("city_map", {})


def normalize_dataframe(
    df: pd.DataFrame, token_map: Dict[str, str], city_map: Dict[str, str]
) -> Dict[str, object]:
    """Normalize all rows of a register DataFrame into column arrays/lists."""
    n = len(df)
    record_ids = df["record_id"].tolist()
    names_raw = df["name"].tolist()
    jurs_raw = df["jurisdiction"].tolist()
    cities_raw = df["city"].tolist()
    addrs_raw = df["address_line"].tolist()
    dates_raw = df["incorporated"].tolist()
    refs_raw = df["registry_ref"].tolist()

    name_norm = [None] * n
    name_core = [None] * n
    tokens_core = [None] * n
    legal_form = [None] * n
    initials = [None] * n
    is_all_caps = np.zeros(n, dtype=np.int8)
    has_abbrev = np.zeros(n, dtype=np.int8)
    n_core_tokens = np.zeros(n, dtype=np.int16)

    for i, nm in enumerate(names_raw):
        res = normalize_name(nm, token_map)
        name_norm[i] = res["name_norm"]
        name_core[i] = res["name_core"]
        tokens_core[i] = res["tokens_core"]
        legal_form[i] = res["legal_form"]
        initials[i] = res["initials"]
        is_all_caps[i] = 1 if res["is_all_caps"] else 0
        has_abbrev[i] = 1 if res["has_abbrev_token"] else 0
        n_core_tokens[i] = res["n_core_tokens"]

    jur = [normalize_jurisdiction(j) for j in jurs_raw]
    missing_jur = np.array([1 if not j else 0 for j in jur], dtype=np.int8)

    city_norm = [None] * n
    city_prefix4 = [None] * n
    missing_city = np.zeros(n, dtype=np.int8)
    for i, c in enumerate(cities_raw):
        cn, cp = normalize_city(c, city_map)
        city_norm[i] = cn
        city_prefix4[i] = cp
        if not cn:
            missing_city[i] = 1

    addr_norm = [None] * n
    addr_nums = [None] * n
    addr_streets = [None] * n
    missing_addr = np.zeros(n, dtype=np.int8)
    for i, a in enumerate(addrs_raw):
        an, nums, st = normalize_address(a)
        addr_norm[i] = an
        addr_nums[i] = nums
        addr_streets[i] = st
        if not an:
            missing_addr[i] = 1

    date_parsed = [None] * n
    missing_date = np.zeros(n, dtype=np.int8)
    for i, d in enumerate(dates_raw):
        dp = parse_date(d)
        date_parsed[i] = dp
        if dp[5] == "none":
            missing_date[i] = 1

    ref_clean = [None] * n
    ref_body = [None] * n
    missing_ref = np.zeros(n, dtype=np.int8)
    for i, r in enumerate(refs_raw):
        rc, rb = normalize_registry_ref(r)
        ref_clean[i] = rc
        ref_body[i] = rb
        if not rc:
            missing_ref[i] = 1

    return {
        "n": n,
        "record_id": record_ids,
        "name_raw": names_raw,
        "name_norm": name_norm,
        "name_core": name_core,
        "tokens_core": tokens_core,
        "legal_form": legal_form,
        "initials": initials,
        "is_all_caps": is_all_caps,
        "has_abbrev_token": has_abbrev,
        "n_core_tokens": n_core_tokens,
        "jurisdiction": jur,
        "missing_jur": missing_jur,
        "city_norm": city_norm,
        "city_prefix4": city_prefix4,
        "missing_city": missing_city,
        "addr_norm": addr_norm,
        "addr_nums": addr_nums,
        "addr_streets": addr_streets,
        "missing_addr": missing_addr,
        "date_parsed": date_parsed,
        "missing_date": missing_date,
        "ref_clean": ref_clean,
        "ref_body": ref_body,
        "missing_ref": missing_ref,
    }
