"""Prosecutor agent: identifies supporting primary evidence for a claim.

Operates strictly on claim text, cutoff date, source metadata, and parsed
primary documents (plus optional Gemini API), with zero claim_id branching.
"""

from __future__ import annotations

import re
from typing import Any, Dict, Optional

from src.evidence_extractor import (
    WORD_NUMBERS,
    _clean_participant_name,
    count_withdrawal_events,
    extract_claimed_calendar_date,
    extract_claimed_count,
    extract_claimed_days,
    extract_claimed_ordinal,
    extract_nato_member_years,
    extract_untc_header_counts,
    extract_years,
    find_matching_line,
    find_matching_nato_members,
    find_matching_participant,
    find_participant_snippet,
    is_date_after_cutoff,
)
from src.guardrails import verify_quote_substring
from src.llm_client import GeminiClient, LLMResponseError, LLMUnavailableError
from src.source_router import ClaimRoute

PROSECUTOR_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "required": [
        "prosecutor_verdict",
        "supporting_quote",
        "evidence_location",
        "reasoning",
        "confidence",
        "limitations",
    ],
    "properties": {
        "prosecutor_verdict": {
            "type": "string",
            "enum": ["supported", "insufficient"],
        },
        "supporting_quote": {"type": "string"},
        "evidence_location": {"type": "string"},
        "reasoning": {"type": "string"},
        "confidence": {"type": "number", "minimum": 0.0, "maximum": 1.0},
        "limitations": {"type": "string"},
    },
}


def _build_prosecutor_result(
    claim_id: str,
    route: ClaimRoute,
    verdict: str,
    quote: str,
    reasoning: str,
    confidence: float,
    limitations: str,
    execution_mode: str = "deterministic_offline",
    model: str = "deterministic-offline-v2",
) -> Dict[str, Any]:
    return {
        "claim_id": claim_id,
        "prosecutor_verdict": verdict,
        "supporting_quote": quote,
        "source_id": route.source_id,
        "source_url": route.canonical_url,
        "evidence_location": route.document_or_table,
        "reasoning": reasoning,
        "confidence": round(confidence, 4),
        "limitations": limitations,
        "execution_mode": execution_mode,
        "model": model,
    }


def _run_prosecutor_llm(
    claim_obj: Dict[str, Any],
    route: ClaimRoute,
    clean_doc: Dict[str, Any],
    llm_client: GeminiClient,
) -> Optional[Dict[str, Any]]:
    """Run Prosecutor via Gemini API and enforce verbatim-quote guardrail."""
    raw_text = clean_doc.get("raw_text", "")
    bounded_text = raw_text[:18000]
    system_prompt = (
        "You are the Prosecutor agent in an adversarial fact-checking pipeline. "
        "Your job is to determine whether the provided primary source text "
        "establishes the claim as of the cutoff date. "
        "You MUST quote an exact verbatim substring from the source text in "
        "supporting_quote (or empty string if insufficient). Never invent quotes."
    )
    user_prompt = (
        f"Claim: {claim_obj['claim']}\n"
        f"As of cutoff: {claim_obj['as_of']}\n"
        f"Stated source: {claim_obj.get('stated_source', '')}\n"
        f"Canonical source document: {route.document_or_table}\n\n"
        f"PRIMARY SOURCE TEXT:\n{bounded_text}"
    )
    parsed = llm_client.generate_json(system_prompt, user_prompt, PROSECUTOR_SCHEMA)
    quote = parsed.get("supporting_quote", "")
    if quote:
        ok, _ = verify_quote_substring(quote, raw_text)
        if not ok:
            raise LLMResponseError(
                "Prosecutor LLM returned a supporting_quote not found verbatim in source."
            )
    return _build_prosecutor_result(
        claim_id=claim_obj["claim_id"],
        route=route,
        verdict=parsed["prosecutor_verdict"],
        quote=quote,
        reasoning=parsed["reasoning"],
        confidence=float(parsed["confidence"]),
        limitations=parsed["limitations"],
        execution_mode="gemini_api",
        model=llm_client.model,
    )


def _run_prosecutor_deterministic(
    claim_obj: Dict[str, Any],
    route: ClaimRoute,
    clean_doc: Optional[Dict[str, Any]],
) -> Dict[str, Any]:
    """Deterministic offline Prosecutor based purely on claim text and clean_doc."""
    cid = claim_obj["claim_id"]
    claim_text = claim_obj["claim"]
    lower = claim_text.lower()
    as_of = claim_obj.get("as_of", "2026-12-04")

    if route.tier == 3 or clean_doc is None:
        return _build_prosecutor_result(
            cid,
            route,
            "insufficient",
            "",
            "No public primary source document is available to substantiate this claim.",
            0.35,
            "Tier 3 or unretrieved primary record.",
        )

    raw_text = clean_doc.get("raw_text", "")

    # 1. Count-based claims (UNTC Parties/Signatories, WTO numMembers, NATO members)
    count_info = extract_claimed_count(claim_text)
    if count_info is not None:
        claimed_num, role_kind = count_info
        untc_counts = extract_untc_header_counts(raw_text)
        if untc_counts is not None:
            sig_count, party_count, header_quote = untc_counts
            cutoff_counts = clean_doc.get("counts_as_of_cutoff") or {}
            if cutoff_counts.get("excluded_after_cutoff", 0) > 0:
                party_count = int(cutoff_counts.get("parties_actions", party_count))
            target = party_count if role_kind == "parties" else sig_count
            if claimed_num == target:
                return _build_prosecutor_result(
                    cid,
                    route,
                    "supported",
                    header_quote,
                    f"Primary UNTC registry confirms {target} {role_kind} as of {as_of}.",
                    0.95,
                    "",
                )
            return _build_prosecutor_result(
                cid,
                route,
                "insufficient",
                header_quote,
                f"Primary UNTC registry shows {sig_count} Signatories and {party_count} Parties, not {claimed_num} {role_kind}.",
                0.35,
                f"Claimed {claimed_num} {role_kind} does not match UNTC {role_kind} count ({target}).",
            )

        wto_m = re.search(r"var numMembers\s*=\s*(\d+);", raw_text)
        if wto_m and role_kind == "members":
            actual_num = int(wto_m.group(1))
            quote = wto_m.group(0)
            if claimed_num == actual_num:
                return _build_prosecutor_result(
                    cid,
                    route,
                    "supported",
                    quote,
                    f"WTO member roster confirms {actual_num} members.",
                    0.95,
                    "",
                )
            return _build_prosecutor_result(
                cid,
                route,
                "insufficient",
                quote,
                f"WTO member roster records {actual_num} members rather than {claimed_num}.",
                0.35,
                "Claimed WTO member count differs from primary source.",
            )

    # 2. NATO founding or member-count sentence (e.g. "signed on 4 April 1949 by twelve countries")
    nato_years = extract_nato_member_years(raw_text)
    if nato_years:
        if "1949" in lower and ("twelve" in lower or "12" in lower):
            line = find_matching_line(clean_doc, [r"created by 12 countries.*4 April 1949"])
            if line:
                return _build_prosecutor_result(
                    cid,
                    route,
                    "supported",
                    line,
                    "Official NATO 'Member countries' page confirms creation by 12 countries on 4 April 1949.",
                    0.95,
                    "",
                )
        matched_nato = find_matching_nato_members(claim_text, nato_years)
        if matched_nato:
            claim_years = extract_years(claim_text)
            mismatches = [
                (c, yr)
                for c, yr in matched_nato
                if claim_years and int(yr) not in claim_years
            ]
            if mismatches:
                c0, yr0 = mismatches[0]
                quote = f"{c0}\n{yr0}" if f"{c0}\n{yr0}" in raw_text else c0
                return _build_prosecutor_result(
                    cid,
                    route,
                    "insufficient",
                    quote,
                    f"NATO member list records {c0} accession year {yr0}, differing from claimed year(s) {claim_years}.",
                    0.35,
                    "Accession year mismatch.",
                )
            c0, yr0 = matched_nato[0]
            quote = f"{c0}\n{yr0}" if f"{c0}\n{yr0}" in raw_text else c0
            return _build_prosecutor_result(
                cid,
                route,
                "supported",
                quote,
                f"Official NATO member list confirms {', '.join(f'{c} ({y})' for c, y in matched_nato)}.",
                0.95,
                "",
            )

    # 3. Ordinal WTO accession rank
    claimed_ord = extract_claimed_ordinal(claim_text)
    if claimed_ord is not None:
        line = find_matching_line(clean_doc, [r"\d+(?:st|nd|rd|th)\s+WTO\s+member"])
        if line:
            m_ord = re.search(r"\b(\d+)(?:st|nd|rd|th)\s+WTO\s+member\b", line, re.I)
            if m_ord and int(m_ord.group(1)) == claimed_ord:
                return _build_prosecutor_result(
                    cid,
                    route,
                    "supported",
                    line,
                    f"WTO accession notice confirms the {claimed_ord}th WTO member rank.",
                    0.95,
                    "",
                )
            return _build_prosecutor_result(
                cid,
                route,
                "insufficient",
                line,
                f"WTO accession notice states a different ordinal rank than {claimed_ord}th.",
                0.35,
                "Ordinal accession rank mismatch.",
            )

    # 4. UNTC Entry-into-force date claims (e.g. "entered into force on 17 January 2026")
    if "entered into force on" in lower and "article " not in lower:
        cal_date = extract_claimed_calendar_date(claim_text)
        eif_line = find_matching_line(
            clean_doc,
            [r"in accordance with article", r"\bNo\.\s+\d+"],
        )
        if cal_date and eif_line:
            if cal_date.lower() in eif_line.lower():
                return _build_prosecutor_result(
                    cid,
                    route,
                    "supported",
                    eif_line,
                    f"UNTC depositary header confirms entry into force on {cal_date}.",
                    0.96,
                    "",
                )
            return _build_prosecutor_result(
                cid,
                route,
                "insufficient",
                eif_line,
                f"UNTC depositary header records a different entry-into-force date than {cal_date}.",
                0.35,
                "Entry-into-force date mismatch.",
            )

    # 5. Operative clause / day-count / calendar date claims
    if "article " in lower or "enters into force" in lower or "enter into force" in lower or "entry into force" in lower:
        line = find_matching_line(
            clean_doc,
            [
                r"sixtieth instrument",
                r"\b\d+\s+days\s+after\s+the\s+date\s+of\s+deposit\b",
                r"first day of the month",
                r"enter into force",
            ],
        )
        if line:
            claimed_days = extract_claimed_days(claim_text)
            m_days = re.search(r"\b(\d+)\s+days\b", line.lower())
            claimed_cal = extract_claimed_calendar_date(claim_text)
            if claimed_cal and claimed_cal.lower() not in line.lower():
                return _build_prosecutor_result(
                    cid,
                    route,
                    "insufficient",
                    line,
                    f"Treaty operative text specifies a formula rather than calendar date {claimed_cal}.",
                    0.35,
                    "Operative clause does not contain claimed calendar date.",
                )
            if claimed_days is not None and m_days and int(m_days.group(1)) != claimed_days:
                return _build_prosecutor_result(
                    cid,
                    route,
                    "insufficient",
                    line,
                    f"Treaty text specifies {m_days.group(1)} days rather than {claimed_days} days.",
                    0.35,
                    "Day-count mismatch against treaty text.",
                )
            return _build_prosecutor_result(
                cid,
                route,
                "supported",
                line,
                "Treaty operative clause matches the stated rule.",
                0.95,
                "",
            )

    # 6. UNTC participant-level claims (including withdrawal & non-party statements)
    row = find_matching_participant(claim_text, clean_doc)
    if row is not None:
        raw_name = row.get("participant", "")
        name = _clean_participant_name(raw_name)
        sig_date = row.get("signature_raw", "")
        act_date = row.get("action_raw", "")
        act_iso = row.get("action_iso") or ""
        is_accession = bool(re.search(r"\ba\b", act_date))
        snippet = find_participant_snippet(raw_name, raw_text, row)

        if "withdraw" in lower:
            events = count_withdrawal_events(raw_text, name, as_of)
            if ("on one occasion" in lower or "only once" in lower) and len(events) >= 2:
                return _build_prosecutor_result(
                    cid,
                    route,
                    "insufficient",
                    events[-1],
                    f"UNTC endnotes record {len(events)} withdrawal-related notifications/actions for {name}, not one.",
                    0.35,
                    "Multiple withdrawal events found in primary endnotes.",
                )
            if events:
                return _build_prosecutor_result(
                    cid,
                    route,
                    "supported",
                    events[0],
                    f"UNTC endnotes document withdrawal action for {name}.",
                    0.92,
                    "",
                )

        if "does not intend to become a party" in lower or "no legal obligations" in lower:
            note_line = find_matching_line(
                clean_doc,
                [r"does not intend to become a party", r"no legal obligations"],
            )
            if note_line:
                return _build_prosecutor_result(
                    cid,
                    route,
                    "supported",
                    note_line,
                    f"UNTC endnote explicitly records {name}'s notification that it does not intend to become a party.",
                    0.95,
                    "",
                )

        if act_iso and is_date_after_cutoff(act_iso, as_of):
            return _build_prosecutor_result(
                cid,
                route,
                "insufficient",
                snippet,
                f"Primary record for {name} lists action date {act_date}, which falls after cutoff {as_of}.",
                0.35,
                "Action date is post-cutoff.",
            )

        if "not ratified" in lower or "never ratified" in lower or "not a party" in lower:
            if "signed" in lower and sig_date and not act_date:
                return _build_prosecutor_result(
                    cid,
                    route,
                    "supported",
                    snippet,
                    f"UNTC table shows {name} signed on {sig_date} with no ratification/accession.",
                    0.95,
                    "",
                )
            if not act_date and ("not a party" in lower or "never ratified" in lower):
                return _build_prosecutor_result(
                    cid,
                    route,
                    "supported",
                    snippet,
                    f"UNTC table shows no ratification/accession for {name}.",
                    0.93,
                    "",
                )
            return _build_prosecutor_result(
                cid,
                route,
                "insufficient",
                snippet,
                f"UNTC table shows {name} has treaty action {act_date}.",
                0.35,
                "Participant has recorded ratification/accession.",
            )

        if "signed" in lower and "ratified" in lower and is_accession and not sig_date:
            return _build_prosecutor_result(
                cid,
                route,
                "insufficient",
                snippet,
                f"UNTC table records accession ('a') on {act_date} for {name} without a signature.",
                0.35,
                "Claim asserts signature+ratification, but record shows accession only.",
            )

        claim_years = extract_years(claim_text)
        if claim_years:
            target_date_str = sig_date if ("signed" in lower and "ratified" not in lower) else act_date
            if target_date_str and not any(str(y) in target_date_str for y in claim_years):
                return _build_prosecutor_result(
                    cid,
                    route,
                    "insufficient",
                    snippet,
                    f"UNTC record for {name} shows date {target_date_str}, differing from claimed year(s) {claim_years}.",
                    0.35,
                    "Year mismatch between claim and primary record.",
                )

        if act_date or (sig_date and "signed" in lower):
            return _build_prosecutor_result(
                cid,
                route,
                "supported",
                snippet,
                f"UNTC participant table directly records {name} (signature: {sig_date or 'none'}, action: {act_date or 'none'}).",
                0.95,
                "",
            )

    # 7. General entity + date match in text_lines (e.g. WTO accession announcements)
    cal_date = extract_claimed_calendar_date(claim_text)
    if cal_date:
        date_line = find_matching_line(clean_doc, [re.escape(cal_date)])
        if date_line:
            return _build_prosecutor_result(
                cid,
                route,
                "supported",
                date_line,
                f"Primary source text directly confirms event date {cal_date}.",
                0.95,
                "",
            )

    # 8. Generic HTML / public page lacking section-level granularity
    return _build_prosecutor_result(
        cid,
        route,
        "insufficient",
        "",
        f"Public page ({route.document_or_table}) does not contain primary evidence establishing this claim.",
        0.35,
        "No matching primary evidence found in retrieved public document.",
    )


def run_prosecutor(
    claim_obj: Dict[str, Any],
    route: ClaimRoute,
    clean_doc: Optional[Dict[str, Any]],
    llm_client: Optional[GeminiClient] = None,
) -> Dict[str, Any]:
    """Run Prosecutor analysis, using Gemini API if available, else deterministic offline."""
    if llm_client is not None and llm_client.is_available() and clean_doc is not None and route.tier != 3:
        try:
            res = _run_prosecutor_llm(claim_obj, route, clean_doc, llm_client)
            if res is not None:
                return res
        except (LLMUnavailableError, LLMResponseError) as exc:
            fallback = _run_prosecutor_deterministic(claim_obj, route, clean_doc)
            fallback["execution_mode"] = "deterministic_offline_fallback"
            fallback["limitations"] = f"LLM fallback ({exc}). {fallback['limitations']}".strip()
            return fallback

    return _run_prosecutor_deterministic(claim_obj, route, clean_doc)
