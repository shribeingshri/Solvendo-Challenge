"""Submission builder and HITL workbench HTML renderer (Phase 6 & 10)."""
import json
from pathlib import Path
from typing import Any, Dict, List

from src.adjudicator import merge_with_hitl
from src.calibration import compute_calibration_diagnostics
from src.claim_loader import load_and_validate_claims
from src.config import (
    ANSWERS_PATH,
    BASE_DIR,
    CLAIMS_CHECK_PATH,
    CLAIMS_PATH,
    DUAL_PASS_PATH,
    HITL_REVIEW_PATH,
    HITL_WORKBENCH_PATH,
    MANIFEST_PATH,
    TRACE_PATH,
)
from src.evidence_store import append_trace_event
from src.guardrails import validate_final_answers, validate_manifest_guardrail


def render_hitl_workbench(
    claims: List[Dict[str, Any]],
    manifest: Dict[str, Any],
    dual_pass: List[Dict[str, Any]],
    hitl_reviews: Dict[str, Dict[str, Any]],
    trace_events: List[Dict[str, Any]],
    diagnostics: Dict[str, Any],
    out_path: Path = HITL_WORKBENCH_PATH,
) -> None:
    """Compile standalone zero-backend hitl_workbench.html with embedded audit data."""
    payload = {
        "claims": claims,
        "manifest": manifest,
        "dual_pass": dual_pass,
        "hitl_reviews": hitl_reviews,
        "trace_events": trace_events,
        "diagnostics": diagnostics,
    }
    embedded_json = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<title>Problem B — HITL Verification &amp; Judge Workbench</title>
<style>
  body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; margin: 0; background: #0f172a; color: #e2e8f0; }}
  header {{ background: #1e293b; padding: 14px 20px; border-bottom: 1px solid #334155; display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 12px; }}
  h1 {{ margin: 0; font-size: 18px; color: #f8fafc; }}
  .stats {{ display: flex; gap: 14px; font-size: 13px; color: #94a3b8; }}
  .stats strong {{ color: #38bdf8; }}
  .toolbar {{ padding: 10px 20px; background: #1e293b; border-bottom: 1px solid #334155; display: flex; gap: 8px; flex-wrap: wrap; align-items: center; }}
  button {{ background: #334155; color: #e2e8f0; border: 1px solid #475569; padding: 6px 12px; border-radius: 6px; cursor: pointer; font-size: 12px; }}
  button.active {{ background: #0284c7; border-color: #38bdf8; color: #fff; }}
  button.primary {{ background: #059669; border-color: #10b981; color: #fff; font-weight: 600; }}
  .layout {{ display: grid; grid-template-columns: 320px 1fr; height: calc(100vh - 108px); }}
  .sidebar {{ border-right: 1px solid #334155; overflow-y: auto; background: #0f172a; }}
  .claim-item {{ padding: 10px 14px; border-bottom: 1px solid #1e293b; cursor: pointer; }}
  .claim-item:hover {{ background: #1e293b; }}
  .claim-item.selected {{ background: #1e293b; border-left: 3px solid #38bdf8; }}
  .badge {{ display: inline-block; padding: 2px 6px; border-radius: 4px; font-size: 11px; font-weight: 600; }}
  .b-supported {{ background: #064e3b; color: #6ee7b7; }}
  .b-contradicted {{ background: #7f1d1d; color: #fca5a5; }}
  .b-unverifiable {{ background: #78350f; color: #fcd34d; }}
  .b-human {{ background: #1e3a8a; color: #93c5fd; }}
  .b-unreviewed {{ background: #334155; color: #cbd5e1; }}
  .main {{ padding: 18px 24px; overflow-y: auto; }}
  .grid-2 {{ display: grid; grid-template-columns: 1fr 1fr; gap: 14px; margin-top: 12px; }}
  .card {{ background: #1e293b; border: 1px solid #334155; border-radius: 8px; padding: 14px; margin-bottom: 14px; }}
  .card h3 {{ margin: 0 0 8px 0; font-size: 14px; color: #93c5fd; }}
  pre {{ background: #0f172a; padding: 10px; border-radius: 6px; overflow-x: auto; font-size: 12px; white-space: pre-wrap; border: 1px solid #334155; }}
  label {{ display: block; font-size: 12px; color: #94a3b8; margin-top: 10px; }}
  select, textarea, input[type=number] {{ width: 100%; background: #0f172a; color: #f8fafc; border: 1px solid #475569; border-radius: 6px; padding: 8px; font-size: 13px; margin-top: 4px; box-sizing: border-box; }}
</style>
</head>
<body>
<header>
  <h1>Problem B — Adversarial &amp; HITL Verifier Workbench</h1>
  <div class="stats" id="summaryBar"></div>
  <div><button class="primary" onclick="exportReview()">Export hitl_review.json</button></div>
</header>
<div class="toolbar" id="filterBar">
  <button class="active" onclick="setFilter('all', this)">All (30)</button>
  <button onclick="setFilter('supported', this)">Supported</button>
  <button onclick="setFilter('contradicted', this)">Contradicted</button>
  <button onclick="setFilter('unverifiable', this)">Unverifiable</button>
  <button onclick="setFilter('disagreement', this)">Disagreements</button>
  <button onclick="setFilter('tier3', this)">Tier 3</button>
  <button onclick="setFilter('missing', this)">Missing Evidence</button>
  <button onclick="setFilter('guardfail', this)">Guardrail Failures</button>
</div>
<div class="layout">
  <div class="sidebar" id="claimList"></div>
  <div class="main" id="detailPane"></div>
</div>
<script>
const DATA = {embedded_json};
let currentFilter = 'all';
let selectedId = DATA.claims[0].claim_id;
let reviews = Object.assign({{}}, DATA.hitl_reviews || {{}});

function getEffective(cid) {{
  if (reviews[cid] && reviews[cid].review_status === 'human_locked') return reviews[cid];
  const dp = DATA.dual_pass.find(x => x.claim_id === cid);
  if (dp.prosecutor.prosecutor_verdict === 'supported' && dp.defense.defense_verdict === 'no_contradiction') {{
    return {{ verdict: 'supported', confidence: dp.prosecutor.confidence, primary_source: dp.canonical_url, reasoning: dp.prosecutor.reasoning, review_status: 'unreviewed_suggestion' }};
  }}
  if (dp.defense.defense_verdict === 'contradicted') {{
    return {{ verdict: 'contradicted', confidence: dp.defense.confidence, primary_source: dp.canonical_url, reasoning: dp.defense.reasoning, review_status: 'unreviewed_suggestion' }};
  }}
  return {{ verdict: 'unverifiable', confidence: dp.defense.confidence, primary_source: '', reasoning: dp.defense.reasoning, review_status: 'unreviewed_suggestion' }};
}}

function renderSummary() {{
  const locked = Object.values(reviews).filter(r => r.review_status === 'human_locked').length;
  const d = DATA.diagnostics;
  document.getElementById('summaryBar').innerHTML = `
    <span>Claims: <strong>30</strong></span>
    <span>Human Locked: <strong>${{locked}}/30</strong></span>
    <span>Est. Correct: <strong>${{d.expected_correct_estimate}}</strong></span>
    <span>Est. Brier: <strong>${{d.expected_brier_estimate}}</strong></span>
  `;
}}

function setFilter(f, btn) {{
  currentFilter = f;
  document.querySelectorAll('#filterBar button').forEach(b => b.classList.remove('active'));
  btn.classList.add('active');
  renderList();
}}

function matchesFilter(dp) {{
  const eff = getEffective(dp.claim_id);
  if (currentFilter === 'all') return true;
  if (currentFilter === 'supported') return eff.verdict === 'supported';
  if (currentFilter === 'contradicted') return eff.verdict === 'contradicted';
  if (currentFilter === 'unverifiable') return eff.verdict === 'unverifiable';
  if (currentFilter === 'disagreement') return dp.prosecutor.prosecutor_verdict !== dp.defense.defense_verdict && !(dp.prosecutor.prosecutor_verdict === 'supported' && dp.defense.defense_verdict === 'no_contradiction');
  if (currentFilter === 'tier3') return dp.tier === 'Tier 3';
  if (currentFilter === 'missing') return !dp.source_id || dp.source_id === 'none';
  if (currentFilter === 'guardfail') return !dp.guardrails.prosecutor_quote_match || !dp.guardrails.defense_quote_match;
  return true;
}}

function renderList() {{
  const list = document.getElementById('claimList');
  list.innerHTML = '';
  DATA.dual_pass.filter(matchesFilter).forEach(dp => {{
    const eff = getEffective(dp.claim_id);
    const isLocked = reviews[dp.claim_id] && reviews[dp.claim_id].review_status === 'human_locked';
    const div = document.createElement('div');
    div.className = 'claim-item' + (dp.claim_id === selectedId ? ' selected' : '');
    div.onclick = () => {{ selectedId = dp.claim_id; renderList(); renderDetail(); }};
    div.innerHTML = `
      <div style="display:flex;justify-content:space-between;align-items:center;">
        <strong>${{dp.claim_id}}</strong>
        <span>
          <span class="badge b-${{eff.verdict}}">${{eff.verdict}}</span>
          <span class="badge ${{isLocked ? 'b-human' : 'b-unreviewed'}}">${{isLocked ? 'human' : 'unreviewed'}}</span>
        </span>
      </div>
      <div style="font-size:12px;color:#cbd5e1;margin-top:4px;">${{dp.claim.slice(0, 88)}}...</div>
    `;
    list.appendChild(div);
  }});
}}

function renderDetail() {{
  const dp = DATA.dual_pass.find(x => x.claim_id === selectedId);
  const eff = getEffective(selectedId);
  const m = DATA.manifest[dp.source_id] || {{}};
  const traces = DATA.trace_events.filter(t => t.claim_id === selectedId);
  const urls = Object.values(DATA.manifest).map(x => x.url);

  document.getElementById('detailPane').innerHTML = `
    <div class="card">
      <h3>${{dp.claim_id}} (${{dp.tier}}) &mdash; as_of: ${{dp.as_of}}</h3>
      <p style="font-size:15px;color:#f8fafc;margin:6px 0;">${{dp.claim}}</p>
      <div style="font-size:12px;color:#94a3b8;">Stated source: ${{dp.stated_source}}</div>
      <div style="font-size:12px;color:#94a3b8;margin-top:4px;">Cached artifact: <code>${{m.local_path || 'None (Tier 3)'}}</code> | SHA-256: <code>${{(m.sha256 || 'N/A').slice(0,16)}}</code> | Status: ${{m.validation_status || 'N/A'}}</div>
    </div>
    <div class="grid-2">
      <div class="card">
        <h3>Pass A: Prosecutor (${{dp.prosecutor.prosecutor_verdict}})</h3>
        <p style="font-size:13px;">${{dp.prosecutor.reasoning}}</p>
        <pre>${{dp.prosecutor.supporting_quote || '(no supporting quote)'}}</pre>
        <div style="font-size:12px;color:#94a3b8;">Quote substring guardrail: <strong>${{dp.guardrails.prosecutor_quote_match}}</strong> (offset ${{dp.guardrails.prosecutor_char_offset}})</div>
      </div>
      <div class="card">
        <h3>Pass B: Defense (${{dp.defense.defense_verdict}} &mdash; ${{dp.defense.discrepancy_type}})</h3>
        <p style="font-size:13px;">${{dp.defense.reasoning}}</p>
        <pre>${{dp.defense.counter_quote || '(no counter quote)'}}</pre>
        <div style="font-size:12px;color:#94a3b8;">Quote substring guardrail: <strong>${{dp.guardrails.defense_quote_match}}</strong> (offset ${{dp.guardrails.defense_char_offset}})</div>
      </div>
    </div>
    <div class="card">
      <h3>Human Adjudication (${{eff.review_status}})</h3>
      <label>Verdict</label>
      <select id="adjVerdict">
        <option value="supported" ${{eff.verdict==='supported'?'selected':''}}>supported</option>
        <option value="contradicted" ${{eff.verdict==='contradicted'?'selected':''}}>contradicted</option>
        <option value="unverifiable" ${{eff.verdict==='unverifiable'?'selected':''}}>unverifiable</option>
      </select>
      <label>Primary Source URL (empty for unverifiable)</label>
      <select id="adjSource">
        <option value="" ${{!eff.primary_source?'selected':''}}>(empty)</option>
        ${{urls.map(u => `<option value="${{u}}" ${{eff.primary_source===u?'selected':''}}>${{u}}</option>`).join('')}}
      </select>
      <label>Confidence (0.34 - 1.00)</label>
      <input type="number" id="adjConf" min="0.34" max="1.0" step="0.01" value="${{eff.confidence}}">
      <label>Reasoning</label>
      <textarea id="adjReason" rows="2">${{eff.reasoning}}</textarea>
      <div style="margin-top:10px;"><button class="primary" onclick="saveLock()">Lock Human Review</button></div>
    </div>
    <div class="card">
      <h3>Per-Claim Audit Trace (${{traces.length}} events)</h3>
      <pre>${{JSON.stringify(traces, null, 2)}}</pre>
    </div>
  `;
}}

function saveLock() {{
  const v = document.getElementById('adjVerdict').value;
  const s = v === 'unverifiable' ? '' : document.getElementById('adjSource').value;
  const c = parseFloat(document.getElementById('adjConf').value);
  const r = document.getElementById('adjReason').value.trim();
  reviews[selectedId] = {{ claim_id: selectedId, verdict: v, primary_source: s, confidence: c, reasoning: r, review_status: 'human_locked' }};
  renderSummary(); renderList(); renderDetail();
}}

function exportReview() {{
  const blob = new Blob([JSON.stringify(reviews, null, 2)], {{type: 'application/json'}});
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = 'hitl_review.json';
  a.click();
}}

renderSummary(); renderList(); renderDetail();
</script>
</body>
</html>
"""
    out_path.write_text(html, encoding="utf-8")


def build_submission(
    claims_path: Path = CLAIMS_PATH,
    manifest_path: Path = MANIFEST_PATH,
    dual_pass_path: Path = DUAL_PASS_PATH,
    hitl_review_path: Path = HITL_REVIEW_PATH,
    answers_path: Path = ANSWERS_PATH,
    claims_check_path: Path = CLAIMS_CHECK_PATH,
) -> Dict[str, Any]:
    """Build answers.json, claims_check.json, and hitl_workbench.html deterministically."""
    claims = load_and_validate_claims(claims_path)
    with open(manifest_path, encoding="utf-8") as f:
        manifest = json.load(f)

    manifest_errs = validate_manifest_guardrail(manifest, BASE_DIR)
    if manifest_errs:
        raise ValueError(f"Manifest guardrail failure: {manifest_errs}")

    with open(dual_pass_path, encoding="utf-8") as f:
        dual_pass = json.load(f)

    hitl_reviews: Dict[str, Dict[str, Any]] = {}
    if hitl_review_path.exists():
        with open(hitl_review_path, encoding="utf-8") as f:
            hitl_reviews = json.load(f)
    else:
        hitl_review_path.parent.mkdir(parents=True, exist_ok=True)
        with open(hitl_review_path, "w", encoding="utf-8") as f:
            json.dump({}, f, indent=2)

    adjudicated = merge_with_hitl(dual_pass, hitl_reviews)
    answers = [
        {
            "claim_id": item["claim_id"],
            "verdict": item["verdict"],
            "confidence": item["confidence"],
            "primary_source": item["primary_source"],
            "reasoning": item["reasoning"],
        }
        for item in adjudicated
    ]

    output_errs = validate_final_answers(answers, claims, manifest)
    if output_errs:
        raise ValueError(f"Output guardrail failure: {output_errs}")

    diagnostics = compute_calibration_diagnostics(answers)
    human_locked_count = sum(1 for item in adjudicated if item["review_status"] == "human_locked")
    claims_check = {
        "schema_valid": True,
        "n_claims": len(claims),
        "human_locked_count": human_locked_count,
        "unreviewed_suggested_count": len(adjudicated) - human_locked_count,
        "calibration_diagnostics": diagnostics,
    }

    with open(answers_path, "w", encoding="utf-8") as f:
        json.dump(answers, f, indent=2, ensure_ascii=False)
    with open(claims_check_path, "w", encoding="utf-8") as f:
        json.dump(claims_check, f, indent=2, ensure_ascii=False)

    trace_events = []
    if TRACE_PATH.exists():
        for line in TRACE_PATH.read_text(encoding="utf-8").splitlines():
            if line.strip():
                trace_events.append(json.loads(line))

    render_hitl_workbench(claims, manifest, dual_pass, hitl_reviews, trace_events, diagnostics)

    append_trace_event(
        stage="submission_build",
        guardrails={"output_valid": True, "contradictions": 0},
        extra={
            "n_answers": len(answers),
            "human_locked_count": human_locked_count,
            "expected_brier_estimate": diagnostics["expected_brier_estimate"],
        },
    )
    return claims_check
