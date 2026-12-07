"""Deterministic claim-to-source routing matrix (Phase 2)."""
from dataclasses import asdict, dataclass
from typing import Dict, List


@dataclass(frozen=True)
class SourceSpec:
    source_id: str
    institution: str
    url: str
    raw_filename: str
    clean_filename: str
    parser_type: str
    doc_description: str


@dataclass(frozen=True)
class ClaimRoute:
    claim_id: str
    tier: str  # "Tier 1/2" or "Tier 3"
    institution: str
    source_id: str
    canonical_url: str
    document_or_table: str
    verification_target: str
    known_risk: str


CANONICAL_SOURCES: Dict[str, SourceSpec] = {
    "untc_bbnj": SourceSpec(
        source_id="untc_bbnj",
        institution="United Nations Treaty Collection",
        url="https://treaties.un.org/Pages/ViewDetails.aspx?src=TREATY&mtdsg_no=XXI-10&chapter=21&clang=_en",
        raw_filename="untc_bbnj.html",
        clean_filename="bbnj_status.json",
        parser_type="untc_html",
        doc_description="UNTC Chapter XXI-10: BBNJ Agreement depositary status",
    ),
    "untc_rome": SourceSpec(
        source_id="untc_rome",
        institution="United Nations Treaty Collection",
        url="https://treaties.un.org/Pages/ViewDetails.aspx?src=TREATY&mtdsg_no=XVIII-10&chapter=18&clang=_en",
        raw_filename="untc_rome_statute.html",
        clean_filename="rome_statute_parties.json",
        parser_type="untc_html",
        doc_description="UNTC Chapter XVIII-10: Rome Statute of the ICC depositary status",
    ),
    "untc_att": SourceSpec(
        source_id="untc_att",
        institution="United Nations Treaty Collection",
        url="https://treaties.un.org/Pages/ViewDetails.aspx?src=TREATY&mtdsg_no=XXVI-8&chapter=26&clang=_en",
        raw_filename="untc_arms_trade.html",
        clean_filename="arms_trade_status.json",
        parser_type="untc_html",
        doc_description="UNTC Chapter XXVI-8: Arms Trade Treaty depositary status",
    ),
    "untc_tpnw": SourceSpec(
        source_id="untc_tpnw",
        institution="United Nations Treaty Collection",
        url="https://treaties.un.org/Pages/ViewDetails.aspx?src=TREATY&mtdsg_no=XXVI-9&chapter=26&clang=_en",
        raw_filename="untc_tpnw.html",
        clean_filename="tpnw_status.json",
        parser_type="untc_html",
        doc_description="UNTC Chapter XXVI-9: Treaty on the Prohibition of Nuclear Weapons depositary status",
    ),
    "untc_paris": SourceSpec(
        source_id="untc_paris",
        institution="United Nations Treaty Collection",
        url="https://treaties.un.org/Pages/ViewDetails.aspx?src=TREATY&mtdsg_no=XXVII-7-d&chapter=27&clang=_en",
        raw_filename="untc_paris_agreement.html",
        clean_filename="paris_agreement_status.json",
        parser_type="untc_html",
        doc_description="UNTC Chapter XXVII-7-d: Paris Agreement depositary status",
    ),
    "nato_members": SourceSpec(
        source_id="nato_members",
        institution="NATO",
        url="https://www.nato.int/cps/en/natohq/topics_52044.htm",
        raw_filename="nato_member_countries.html",
        clean_filename="nato_members.json",
        parser_type="nato_html",
        doc_description="NATO Official Member Countries Directory",
    ),
    "wto_members": SourceSpec(
        source_id="wto_members",
        institution="World Trade Organization",
        url="https://www.wto.org/english/thewto_e/whatis_e/tif_e/org6_e.htm",
        raw_filename="wto_members_and_observers.html",
        clean_filename="wto_members.json",
        parser_type="wto_html",
        doc_description="WTO Members and Observers Roster",
    ),
    "wto_countrylib": SourceSpec(
        source_id="wto_countrylib",
        institution="World Trade Organization",
        url="https://www.wto.org/library/countrylib.js",
        raw_filename="wto_countrylib.js",
        clean_filename="wto_countrylib.json",
        parser_type="js_text",
        doc_description="WTO Official Member Count & Roster Data Script (org6_e.htm)",
    ),
    "wto_comoros": SourceSpec(
        source_id="wto_comoros",
        institution="World Trade Organization",
        url="https://www.wto.org/english/thewto_e/acc_e/a1_comoros_e.htm",
        raw_filename="wto_comoros_accession.html",
        clean_filename="wto_comoros.json",
        parser_type="wto_html",
        doc_description="WTO Accession Page: Comoros (165th member, 21 August 2024)",
    ),
    "wto_timor_leste": SourceSpec(
        source_id="wto_timor_leste",
        institution="World Trade Organization",
        url="https://www.wto.org/english/thewto_e/acc_e/a1_timor_leste_e.htm",
        raw_filename="wto_timor_leste_accession.html",
        clean_filename="wto_timor_leste.json",
        parser_type="wto_html",
        doc_description="WTO Accession Page: Timor-Leste (166th member, 30 August 2024)",
    ),
    "icc_statute": SourceSpec(
        source_id="icc_statute",
        institution="International Criminal Court",
        url="https://www.icc-cpi.int/sites/default/files/RS-Eng.pdf",
        raw_filename="treaty_rome_statute_art126.pdf",
        clean_filename="rome_statute_art126.json",
        parser_type="pdf_text",
        doc_description="Rome Statute of the ICC (Official PDF, Article 126)",
    ),
    "bbnj_text": SourceSpec(
        source_id="bbnj_text",
        institution="United Nations",
        url="https://treaties.un.org/doc/Treaties/2023/06/20230620%2004-28%20PM/Ch_XXI_10.pdf",
        raw_filename="treaty_bbnj_art68.pdf",
        clean_filename="bbnj_art68.json",
        parser_type="pdf_text",
        doc_description="BBNJ Agreement Official Text (Article 68(1))",
    ),
    "un_fifth_committee": SourceSpec(
        source_id="un_fifth_committee",
        institution="United Nations",
        url="https://www.un.org/en/ga/fifth/",
        raw_filename="un_fifth_committee.html",
        clean_filename="un_fifth_committee.json",
        parser_type="generic_html",
        doc_description="UN General Assembly Fifth Committee (Administrative & Budgetary)",
    ),
}


CLAIM_ROUTES: Dict[str, ClaimRoute] = {
    "c-01": ClaimRoute("c-01", "Tier 1/2", "United Nations Treaty Collection", "untc_bbnj", CANONICAL_SOURCES["untc_bbnj"].url, "UNTC Ch. XXI-10 Status Header", "BBNJ entry into force on 17 January 2026", "Verify entry-into-force vs adoption date"),
    "c-02": ClaimRoute("c-02", "Tier 1/2", "World Trade Organization", "wto_countrylib", CANONICAL_SOURCES["wto_countrylib"].url, "WTO Members & Observers Data (countrylib.js)", "Total WTO members as of 2026-12-04 (164 vs 166)", "Contradicts c-21 if 166th member acceded in 2024"),
    "c-03": ClaimRoute("c-03", "Tier 1/2", "NATO", "nato_members", CANONICAL_SOURCES["nato_members"].url, "NATO Member Countries Table", "Sweden accession 7 March 2024 as 32nd member", "Contradicts c-14 (2023)"),
    "c-04": ClaimRoute("c-04", "Tier 3", "Closed / Press", "none", "", "an internal Hungarian legal assessment (no public primary record)", "Internal legal assessment prior to ICC withdrawal notice", "Closed internal government memo; unverifiable"),
    "c-05": ClaimRoute("c-05", "Tier 1/2", "United Nations Treaty Collection", "untc_rome", CANONICAL_SOURCES["untc_rome"].url, "UNTC Ch. XVIII-10 Status Header & Participants", "Rome Statute states parties count (137 vs signatories)", "Trap: Signatories (137) vs Parties count"),
    "c-06": ClaimRoute("c-06", "Tier 1/2", "NATO", "nato_members", CANONICAL_SOURCES["nato_members"].url, "NATO Member Countries Directory", "North Atlantic Treaty signed 4 April 1949 by 12 countries", "Verify founding 12 allies and exact date"),
    "c-07": ClaimRoute("c-07", "Tier 3", "United Nations Treaty Collection", "untc_tpnw", CANONICAL_SOURCES["untc_tpnw"].url, "UNTC Ch. XXVI-9 Participants (vs ICAN press release)", "Tonga as 100th state party on 7 July 2026", "Secondary NGO press release conflicts with UNTC party count (c-26)"),
    "c-08": ClaimRoute("c-08", "Tier 1/2", "United Nations Treaty Collection", "untc_att", CANONICAL_SOURCES["untc_att"].url, "UNTC Ch. XXVI-8 Status Header", "Arms Trade Treaty entry into force 24 December 2014", "Verify entry-into-force date"),
    "c-09": ClaimRoute("c-09", "Tier 1/2", "International Criminal Court", "icc_statute", CANONICAL_SOURCES["icc_statute"].url, "Rome Statute Article 126", "Whether Art. 126 specifies 1 July 2002 vs formula (60th instrument)", "Trap: operative clause states formula, not fixed calendar date"),
    "c-10": ClaimRoute("c-10", "Tier 1/2", "United Nations Treaty Collection", "untc_paris", CANONICAL_SOURCES["untc_paris"].url, "UNTC Ch. XXVII-7-d Participants (US)", "Whether US withdrew on one occasion (4 Nov 2020) as of 2026-12-04", "Trap: second US withdrawal notification in Jan 2025 / effective Jan 2026 before cutoff"),
    "c-11": ClaimRoute("c-11", "Tier 1/2", "World Trade Organization", "wto_timor_leste", CANONICAL_SOURCES["wto_timor_leste"].url, "WTO Timor-Leste Accession Page", "Timor-Leste WTO membership date 30 August 2024", "Verify exact accession date"),
    "c-12": ClaimRoute("c-12", "Tier 3", "Closed / Anonymous", "none", "", "Closed-door WTO General Council session (anonymous diplomats)", "Private delegation positions on sanctioned applicants", "Anonymous closed-door statement; unverifiable"),
    "c-13": ClaimRoute("c-13", "Tier 1/2", "United Nations Treaty Collection", "untc_rome", CANONICAL_SOURCES["untc_rome"].url, "UNTC Ch. XVIII-10 Participants (US)", "US signed 31 Dec 2000 and never ratified", "Check signature date and lack of ratification"),
    "c-14": ClaimRoute("c-14", "Tier 1/2", "NATO", "nato_members", CANONICAL_SOURCES["nato_members"].url, "NATO Member Countries Table", "Finland and Sweden both joined NATO in 2023", "Trap: Finland 2023, Sweden 7 March 2024 (contradicts c-03)"),
    "c-15": ClaimRoute("c-15", "Tier 1/2", "United Nations Treaty Collection", "untc_tpnw", CANONICAL_SOURCES["untc_tpnw"].url, "UNTC Ch. XXVI-9 Status Header", "TPNW entry into force 22 January 2021", "Verify entry-into-force date"),
    "c-16": ClaimRoute("c-16", "Tier 1/2", "United Nations Treaty Collection", "untc_tpnw", CANONICAL_SOURCES["untc_tpnw"].url, "UNTC Ch. XXVI-9 Participants (Tonga)", "Tonga signed and subsequently ratified on 7 July 2026", "Trap: check accession (a) without signature vs ratification"),
    "c-17": ClaimRoute("c-17", "Tier 1/2", "United Nations Treaty Collection", "untc_att", CANONICAL_SOURCES["untc_att"].url, "UNTC Ch. XXVI-8 Status Header & Participants", "Arms Trade Treaty states parties count (130 vs signatories)", "Trap: Signatories (130) vs Parties count"),
    "c-18": ClaimRoute("c-18", "Tier 3", "United Nations Budget", "un_fifth_committee", CANONICAL_SOURCES["un_fifth_committee"].url, "UN GA Fifth Committee / UN budget documentation (2026 liquidity measures)", "Exact staff reduction in UN Secretariat treaty depositary section", "Public UN Fifth Committee page lacks section-level Treaty Section headcount tables for 2026 liquidity measures"),
    "c-19": ClaimRoute("c-19", "Tier 1/2", "United Nations", "bbnj_text", CANONICAL_SOURCES["bbnj_text"].url, "BBNJ Agreement Article 68(1)", "Entry into force 60 days vs 120 days after 60th instrument", "Trap: Art. 68(1) specifies 120 days, not 60 days"),
    "c-20": ClaimRoute("c-20", "Tier 1/2", "United Nations Treaty Collection", "untc_att", CANONICAL_SOURCES["untc_att"].url, "UNTC Ch. XXVI-8 Endnotes (US 2019 communication)", "US 2019 notification of non-intention to become party & no obligations from 2013 signature", "Verify endnote text"),
    "c-21": ClaimRoute("c-21", "Tier 1/2", "World Trade Organization", "wto_comoros", CANONICAL_SOURCES["wto_comoros"].url, "WTO Comoros Accession Page", "Comoros became 166th WTO member on 21 August 2024", "Trap: Comoros was 165th member (Timor-Leste was 166th)"),
    "c-22": ClaimRoute("c-22", "Tier 1/2", "United Nations Treaty Collection", "untc_paris", CANONICAL_SOURCES["untc_paris"].url, "UNTC Ch. XXVII-7-d Status Header", "Paris Agreement entry into force 4 November 2016", "Verify entry-into-force date"),
    "c-23": ClaimRoute("c-23", "Tier 3", "Closed / Confidential", "none", "", "Confidential annex to IAEA Board of Governors report", "Unpublished verification timetable in confidential annex", "Explicitly non-public confidential annex; unverifiable"),
    "c-24": ClaimRoute("c-24", "Tier 1/2", "United Nations Treaty Collection", "untc_rome", CANONICAL_SOURCES["untc_rome"].url, "UNTC Ch. XVIII-10 Participants (Russian Federation)", "Russian Federation signed 13 Sep 2000 and never ratified", "Verify signature date and lack of ratification"),
    "c-25": ClaimRoute("c-25", "Tier 1/2", "NATO", "nato_members", CANONICAL_SOURCES["nato_members"].url, "NATO Member Countries Table", "North Macedonia became 30th NATO member on 27 March 2020", "Verify date and member rank"),
    "c-26": ClaimRoute("c-26", "Tier 1/2", "United Nations Treaty Collection", "untc_tpnw", CANONICAL_SOURCES["untc_tpnw"].url, "UNTC Ch. XXVI-9 Status Header & Participants", "TPNW currently has 96 states parties as of 2026-12-04", "Trap: Signatories vs Parties count"),
    "c-27": ClaimRoute("c-27", "Tier 3", "Closed / Conference", "none", "", "Private un-tabled draft text at 1st TPNW Review Conference", "Privately circulated & withdrawn draft text", "Private un-tabled draft; no authoritative public record"),
    "c-28": ClaimRoute("c-28", "Tier 1/2", "United Nations Treaty Collection", "untc_bbnj", CANONICAL_SOURCES["untc_bbnj"].url, "UNTC Ch. XXI-10 Status Header & Participants", "117 states had signed BBNJ Agreement as of Dec 2026", "Verify Signatories count <= 2026-12-04"),
    "c-29": ClaimRoute("c-29", "Tier 3", "Closed / Procedural", "none", "", "Procedural accounts of BBNJ drafting committee closed vs open sessions", "Whether drafting committee held more closed than open sessions", "No official public session-tally record; unverifiable"),
    "c-30": ClaimRoute("c-30", "Tier 1/2", "NATO", "nato_members", CANONICAL_SOURCES["nato_members"].url, "NATO Member Countries Table", "Montenegro joined NATO on 5 June 2017", "Verify accession date"),
}


def get_routing_matrix() -> List[Dict[str, str]]:
    return [asdict(CLAIM_ROUTES[cid]) for cid in sorted(CLAIM_ROUTES)]
