"""Structured primary-source parsers with <= 2026-12-04 cutoff enforcement (Phase 3)."""
import io
import re
from datetime import datetime
from typing import Any, Dict, List, Optional

from bs4 import BeautifulSoup
from pypdf import PdfReader

from src.config import CUTOFF_DATE

MONTHS = {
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

DATE_TOKEN_RE = re.compile(r"\b(\d{1,2})\s+([A-Za-z]{3,9})\s+(\d{4})\b")
ISO_DATE_RE = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")


def parse_action_date_iso(text: str) -> Optional[str]:
    """Extract first DD Mon YYYY or YYYY-MM-DD date as ISO YYYY-MM-DD."""
    if not text:
        return None
    m = ISO_DATE_RE.search(text)
    if m:
        return f"{m.group(1)}-{m.group(2)}-{m.group(3)}"
    m = DATE_TOKEN_RE.search(text)
    if m:
        d, mon_s, y = int(m.group(1)), m.group(2).lower(), int(m.group(3))
        mo = MONTHS.get(mon_s)
        if mo:
            try:
                return datetime(y, mo, d).strftime("%Y-%m-%d")
            except ValueError:
                return None
    return None


def is_on_or_before_cutoff(iso_date: Optional[str], cutoff: str = CUTOFF_DATE) -> bool:
    if not iso_date:
        return True
    return iso_date <= cutoff


def _clean_ws(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


def parse_untc_html(content: bytes, source_id: str, url: str, cutoff: str = CUTOFF_DATE) -> Dict[str, Any]:
    """Parse UNTC depositary HTML page into header, participants, endnotes, and full text."""
    html = content.decode("utf-8", errors="replace")
    soup = BeautifulSoup(html, "lxml")
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()

    full_text = "\n".join(
        _clean_ws(line) for line in soup.get_text("\n").splitlines() if _clean_ws(line)
    )

    # Extract participants table: pick innermost table whose header starts with Participant
    participants: List[Dict[str, Any]] = []
    excluded_after_cutoff: List[Dict[str, Any]] = []
    for tbl in soup.find_all("table"):
        # Skip outer layout/wrapper tables that contain nested tables
        if tbl.find("table") is not None:
            continue
        rows = tbl.find_all("tr")
        if len(rows) < 5:
            continue
        header_txt = _clean_ws(rows[0].get_text(" ")).lower()
        if not header_txt.startswith("participant"):
            continue
        for r_idx, tr in enumerate(rows[1:], start=1):
            cells = [_clean_ws(td.get_text(" ")) for td in tr.find_all(["td", "th"])]
            if not cells or not cells[0] or len(cells[0]) > 120:
                continue
            part = cells[0]
            sig_raw = cells[1] if len(cells) > 1 else ""
            act_raw = cells[2] if len(cells) > 2 else ""
            sig_iso = parse_action_date_iso(sig_raw)
            act_iso = parse_action_date_iso(act_raw)

            sig_ok = is_on_or_before_cutoff(sig_iso, cutoff)
            act_ok = is_on_or_before_cutoff(act_iso, cutoff)
            row_obj = {
                "row_index": r_idx,
                "participant": part,
                "signature_raw": sig_raw,
                "signature_iso": sig_iso if sig_ok else None,
                "action_raw": act_raw,
                "action_iso": act_iso if act_ok else None,
                "raw_row": " | ".join(cells),
            }
            if not sig_ok or not act_ok:
                row_obj["excluded_after_cutoff"] = True
                excluded_after_cutoff.append(row_obj)
            else:
                participants.append(row_obj)
        if participants:
            break

    if not participants and len(full_text) < 1000:
        raise ValueError(f"UNTC DOM check failed for {source_id}: no participants table found")

    sig_count_le_cutoff = sum(1 for p in participants if p["signature_iso"])
    party_count_le_cutoff = sum(1 for p in participants if p["action_iso"])

    return {
        "source_id": source_id,
        "url": url,
        "cutoff": cutoff,
        "parser": "untc_html",
        "counts_as_of_cutoff": {
            "signatories": sig_count_le_cutoff,
            "parties_actions": party_count_le_cutoff,
            "excluded_after_cutoff": len(excluded_after_cutoff),
        },
        "participants": participants,
        "excluded_after_cutoff": excluded_after_cutoff,
        "text_lines": full_text.splitlines(),
        "raw_text": full_text,
    }


def parse_nato_html(content: bytes, source_id: str, url: str, cutoff: str = CUTOFF_DATE) -> Dict[str, Any]:
    """Parse NATO Member Countries HTML page."""
    html = content.decode("utf-8", errors="replace")
    soup = BeautifulSoup(html, "lxml")
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()

    full_text = "\n".join(
        _clean_ws(line) for line in soup.get_text("\n").splitlines() if _clean_ws(line)
    )
    lines = full_text.splitlines()
    if len(lines) < 15:
        raise ValueError(f"NATO DOM check failed for {source_id}: insufficient text")

    members: List[Dict[str, Any]] = []
    for tbl in soup.find_all("table"):
        for r_idx, tr in enumerate(tbl.find_all("tr")):
            cells = [_clean_ws(td.get_text(" ")) for td in tr.find_all(["td", "th"])]
            if len(cells) >= 2 and cells[0]:
                dt = parse_action_date_iso(" ".join(cells))
                if is_on_or_before_cutoff(dt, cutoff):
                    members.append(
                        {
                            "row_index": r_idx,
                            "cells": cells,
                            "date_iso": dt,
                            "raw_row": " | ".join(cells),
                        }
                    )

    return {
        "source_id": source_id,
        "url": url,
        "cutoff": cutoff,
        "parser": "nato_html",
        "table_rows": members,
        "text_lines": lines,
        "raw_text": full_text,
    }


def parse_wto_html(content: bytes, source_id: str, url: str, cutoff: str = CUTOFF_DATE) -> Dict[str, Any]:
    """Parse WTO Members and Observers HTML page."""
    html = content.decode("utf-8", errors="replace")
    soup = BeautifulSoup(html, "lxml")
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()

    full_text = "\n".join(
        _clean_ws(line) for line in soup.get_text("\n").splitlines() if _clean_ws(line)
    )
    lines = full_text.splitlines()
    if "world trade organization" not in full_text.lower() and "members" not in full_text.lower():
        raise ValueError(f"WTO DOM check failed for {source_id}")

    members: List[Dict[str, Any]] = []
    for tbl in soup.find_all("table"):
        for r_idx, tr in enumerate(tbl.find_all("tr")):
            cells = [_clean_ws(td.get_text(" ")) for td in tr.find_all(["td", "th"])]
            if cells and any(cells):
                dt = parse_action_date_iso(" ".join(cells))
                if is_on_or_before_cutoff(dt, cutoff):
                    members.append(
                        {
                            "row_index": r_idx,
                            "cells": cells,
                            "date_iso": dt,
                            "raw_row": " | ".join(cells),
                        }
                    )

    return {
        "source_id": source_id,
        "url": url,
        "cutoff": cutoff,
        "parser": "wto_html",
        "table_rows": members,
        "text_lines": lines,
        "raw_text": full_text,
    }


def parse_pdf_text(content: bytes, source_id: str, url: str, cutoff: str = CUTOFF_DATE) -> Dict[str, Any]:
    """Parse official treaty PDF into page-indexed clean text."""
    reader = PdfReader(io.BytesIO(content))
    pages = []
    all_lines = []
    for p_idx, page in enumerate(reader.pages, start=1):
        txt = page.extract_text() or ""
        norm_lines = [_clean_ws(l) for l in txt.splitlines() if _clean_ws(l)]
        page_text = "\n".join(norm_lines)
        pages.append({"page": p_idx, "text": page_text})
        all_lines.extend(norm_lines)

    if not all_lines:
        raise ValueError(f"PDF extraction yielded empty text for {source_id}")

    return {
        "source_id": source_id,
        "url": url,
        "cutoff": cutoff,
        "parser": "pdf_text",
        "num_pages": len(pages),
        "pages": pages,
        "text_lines": all_lines,
        "raw_text": "\n".join(all_lines),
    }


def parse_js_text(content: bytes, source_id: str, url: str, cutoff: str = CUTOFF_DATE) -> Dict[str, Any]:
    """Parse official WTO countrylib.js data script into clean text lines."""
    txt = content.decode("utf-8", errors="replace")
    lines = [_clean_ws(l) for l in txt.splitlines() if _clean_ws(l)]
    if not lines:
        raise ValueError(f"Empty JS data for {source_id}")
    return {
        "source_id": source_id,
        "url": url,
        "cutoff": cutoff,
        "parser": "js_text",
        "text_lines": lines,
        "raw_text": "\n".join(lines),
    }


def parse_source_content(
    content: bytes, parser_type: str, source_id: str, url: str, cutoff: str = CUTOFF_DATE
) -> Dict[str, Any]:
    if parser_type == "untc_html":
        return parse_untc_html(content, source_id, url, cutoff)
    if parser_type == "nato_html":
        return parse_nato_html(content, source_id, url, cutoff)
    if parser_type == "wto_html":
        return parse_wto_html(content, source_id, url, cutoff)
    if parser_type == "pdf_text":
        return parse_pdf_text(content, source_id, url, cutoff)
    if parser_type == "js_text":
        return parse_js_text(content, source_id, url, cutoff)
    if parser_type == "generic_html":
        return parse_nato_html(content, source_id, url, cutoff)
    raise ValueError(f"Unknown parser_type: {parser_type!r}")
