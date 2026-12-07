"""Shared claim-text parsing and primary-source evidence matching utilities.

All functions operate strictly on claim text, cutoff date, source metadata,
and parsed document content — never on claim_id values.
"""

from __future__ import annotations

import re
from datetime import date
from typing import Any, Dict, List, Optional, Tuple

MONTH_MAP = {
    "jan": 1,
    "january": 1,
    "feb": 2,
    "february": 2,
    "mar": 3,
    "march": 3,
    "apr": 4,
    "april": 4,
    "may": 5,
    "jun": 6,
    "june": 6,
    "jul": 7,
    "july": 7,
    "aug": 8,
    "august": 8,
    "sep": 9,
    "sept": 9,
    "september": 9,
    "oct": 10,
    "october": 10,
    "nov": 11,
    "november": 11,
    "dec": 12,
    "december": 12,
}

WORD_NUMBERS: Dict[str, int] = {
    "twelve": 12,
    "ten": 10,
    "thirty": 30,
    "thirty-two": 32,
}

ENTITY_ALIASES: Dict[str, List[str]] = {
    "united states": ["united states of america", "united states", "u.s.", "us"],
    "united states of america": ["united states of america", "united states"],
    "czechia": ["czechia", "czech republic"],
    "türkiye": ["türkiye", "turkiye", "turkey"],
    "turkey": ["türkiye", "turkiye", "turkey"],
    "north macedonia": ["north macedonia", "republic of north macedonia"],
    "palestine": ["state of palestine", "palestine"],
    "timor-leste": ["timor-leste", "timor leste"],
}


def parse_date_str(text: str) -> Optional[date]:
    """Parse DD Mon YYYY or YYYY-MM-DD into a date object."""
    s = text.strip().strip("[]")
    m_iso = re.match(r"^(\d{4})-(\d{2})-(\d{2})$", s)
    if m_iso:
        return date(int(m_iso.group(1)), int(m_iso.group(2)), int(m_iso.group(3)))

    m_dmy = re.match(r"^(\d{1,2})\s+([A-Za-z]+)\s+(\d{4})$", s)
    if m_dmy:
        month = MONTH_MAP.get(m_dmy.group(2).lower())
        if month:
            return date(int(m_dmy.group(3)), month, int(m_dmy.group(1)))
    return None


def extract_years(text: str) -> List[int]:
    """Return 4-digit years (1900-2099) mentioned in text."""
    return [int(y) for y in re.findall(r"\b(19\d{2}|20\d{2})\b", text)]


def extract_untc_header_counts(raw_text: str) -> Optional[Tuple[int, int, str]]:
    """Extract (signatories, parties, exact_quote) from UNTC header text."""
    m = re.search(
        r"(Signatories\s*:\s*\|\s*(\d+)\.\s*Parties\s*:\s*\|\s*(\d+))",
        raw_text,
    )
    if m:
        return int(m.group(2)), int(m.group(3)), m.group(1)

    m2 = re.search(
        r"(Signatories\s*:\s*(\d+)\D+Parties\s*:\s*(\d+))",
        raw_text,
    )
    if m2:
        return int(m2.group(2)), int(m2.group(3)), m2.group(1)
    return None


def extract_claimed_count(claim_text: str) -> Optional[Tuple[int, str]]:
    """Extract (number, role_kind) from count-based claims.

    role_kind is one of: 'parties', 'signatories', 'members'.
    """
    patterns = [
        (r"\b(\d+)\s+(?:states\s+)?parties\b", "parties"),
        (r"\b(\d+)\s+countries\s+are\s+(?:now\s+)?part(?:y|ies)\b", "parties"),
        (r"\breached\s+(\d+)\s+(?:parties|ratifications)\b", "parties"),
        (r"\b(\d+)(?:st|nd|rd|th)\s+(?:state\s+)?party\b", "parties"),
        (r"\b(\d+)\s+signatories\b", "signatories"),
        (r"\b(\d+)\s+states\s+had\s+signed\b", "signatories"),
        (r"\b(\d+)\s+(?:states|countries)\s+signed\b", "signatories"),
        (r"\b(\d+)\s+(?:member\s+states|member\s+countries|members)\b", "members"),
    ]
    lower = claim_text.lower()
    for pat, kind in patterns:
        m = re.search(pat, lower)
        if m:
            return int(m.group(1)), kind
    return None


def extract_claimed_ordinal(claim_text: str) -> Optional[int]:
    """Extract an ordinal rank such as '165th' or '166th' from claim text."""
    m = re.search(r"\b(\d+)(?:st|nd|rd|th)\s+(?:wto\s+)?member\b", claim_text.lower())
    return int(m.group(1)) if m else None


def extract_claimed_days(claim_text: str) -> Optional[int]:
    """Extract a day-count requirement such as '60 days' or '120 days'."""
    m = re.search(r"\b(\d+)\s+days\b", claim_text.lower())
    return int(m.group(1)) if m else None


def extract_claimed_calendar_date(claim_text: str) -> Optional[str]:
    """Extract a 'DD Month YYYY' calendar date string if present in claim text."""
    m = re.search(r"\b(\d{1,2}\s+[A-Za-z]+\s+(?:19|20)\d{2})\b", claim_text)
    return m.group(1) if m else None


def find_matching_line(
    clean_doc: Dict[str, Any],
    patterns: List[str],
) -> Optional[str]:
    """Return the first line in clean_doc['text_lines'] matching any regex."""
    lines = clean_doc.get("text_lines") or []
    for line in lines:
        for pat in patterns:
            if re.search(pat, line, flags=re.IGNORECASE):
                return line
    return None


def _clean_participant_name(raw_name: str) -> str:
    """Strip UNTC trailing footnote numbers like 'United States of America 7'."""
    return re.sub(r"\s+\d+(?:,\s*\d+)*$", "", raw_name).strip()


def find_matching_participant(
    claim_text: str,
    clean_doc: Dict[str, Any],
) -> Optional[Dict[str, Any]]:
    """Find the participant record in clean_doc best matching claim_text."""
    participants = clean_doc.get("participants") or []
    if not participants:
        return None

    lower_claim = claim_text.lower()
    best: Optional[Tuple[int, Dict[str, Any]]] = None
    for row in participants:
        raw_name = str(row.get("participant", "")).strip()
        name = _clean_participant_name(raw_name)
        if not name:
            continue
        candidates = [name.lower()]
        for key, aliases in ENTITY_ALIASES.items():
            if name.lower() == key or name.lower() in aliases:
                candidates.extend(aliases)
        for cand in candidates:
            if re.search(rf"\b{re.escape(cand)}\b", lower_claim):
                score = len(cand)
                if best is None or score > best[0]:
                    best = (score, row)
    return best[1] if best else None


def extract_nato_member_years(raw_text: str) -> Dict[str, str]:
    """Extract {country_name: accession_year} pairs from NATO member list text."""
    pairs: Dict[str, str] = {}
    for m in re.finditer(r"^([A-Za-z][A-Za-z .'-]{1,40})\n((?:19|20)\d{2})$", raw_text, re.M):
        pairs[m.group(1).strip()] = m.group(2).strip()
    return pairs


def find_matching_nato_members(
    claim_text: str,
    nato_years: Dict[str, str],
) -> List[Tuple[str, str]]:
    """Return all (country, accession_year) pairs from nato_years mentioned in claim_text."""
    lower = claim_text.lower()
    matched: List[Tuple[str, str]] = []
    for country, yr in nato_years.items():
        if re.search(rf"\b{re.escape(country.lower())}\b", lower):
            matched.append((country, yr))
    return matched


def find_participant_snippet(
    participant_name: str,
    raw_text: str,
    participant_row: Optional[Dict[str, Any]] = None,
) -> str:
    """Return a verbatim substring from raw_text for a participant."""
    if participant_row:
        cand = str(participant_row.get("raw_row") or participant_row.get("raw_line") or "")
        if cand and cand in raw_text:
            return cand

    clean_name = _clean_participant_name(participant_name)
    for line in raw_text.splitlines():
        if clean_name.lower() in line.lower():
            return line.strip()
    return clean_name if clean_name in raw_text else ""


def count_withdrawal_events(raw_text: str, entity_name: str, as_of: str) -> List[str]:
    """Return distinct withdrawal-related snippets/dates for an entity <= as_of."""
    cutoff = parse_date_str(as_of) or date(2026, 12, 4)
    clean_name = _clean_participant_name(entity_name)
    aliases = ENTITY_ALIASES.get(clean_name.lower(), [clean_name.lower()])
    hits: List[str] = []
    # Check sentence-by-sentence as well as line-by-line since UNTC endnotes wrap across lines
    normalized = re.sub(r"\s+", " ", raw_text)
    for sent in re.split(r"(?<=[.)])\s+", normalized):
        low = sent.lower()
        if "withdraw" not in low:
            continue
        if not any(a in low for a in aliases):
            continue
        dates_found = re.findall(r"\b(\d{1,2}\s+[A-Za-z]+\s+\d{4})\b", sent)
        valid_dates = [d for d in dates_found if (parse_date_str(d) or cutoff) <= cutoff]
        if valid_dates or not dates_found:
            # Find a verbatim substring from raw_text for the quote
            for m in re.finditer(r"[^\n]*withdraw[^\n]*", raw_text, re.I):
                line = m.group(0).strip()
                if any(a in line.lower() for a in aliases) or any(d in line for d in valid_dates):
                    if line not in hits:
                        hits.append(line)
    return hits


def is_date_after_cutoff(date_str: str, as_of: str) -> bool:
    """Return True if date_str parses strictly after as_of."""
    d = parse_date_str(date_str)
    c = parse_date_str(as_of)
    if d is None or c is None:
        return False
    return d > c
