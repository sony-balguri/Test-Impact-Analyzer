"""
Pipeline orchestrator (mirrors QI-Copilot's locator_service pattern):

  old DOM + new DOM -> DomDiffEngine -> TestCaseMapper (rules) -> ImpactAnalyzer (AI)
  -> merge -> ConfidenceEvaluator -> (optional) evaluation -> save outputs
"""
import time
from typing import Dict, List, Optional

from core.dom_diff_engine import DomDiffEngine, SEVERITY_RANK
from core.test_case_mapper import TestCaseMapper
from core.confidence_evaluator import ConfidenceEvaluator
from services.evaluation_service import evaluate_selection
from utils.file_writer import FileWriter

CATEGORY_TO_QA_AREA = {
    "functional": "Functional", "locator": "Locator/Automation", "content": "Content",
    "layout": "UI/Layout", "style": "UI/Layout", "new-feature": "Functional",
}


def analyze_impact(
    old_html: str,
    new_html: str,
    tests: List[Dict],
    use_ai: bool = True,
    threshold: float = 40.0,
    selection_mode: str = "union",          # union | ai | rule
    expected: Optional[Dict] = None,        # {"expected_impacted_tests": [...], "expected_changed_elements": [...]}
    save: bool = True,
) -> Dict:
    t0 = time.time()

    # 1. Deterministic DOM diff
    diff = DomDiffEngine().compare(old_html, new_html)
    changes = diff["changes"]

    # 2. Rule-based mapping
    rule_results = TestCaseMapper(threshold=threshold).map(changes, tests, diff.get("page_phrases")) if changes else []
    rule_by_id = {r["test_id"]: r for r in rule_results}

    # 3. AI analysis (graceful fallback to rules)
    ai, ai_used, ai_error = None, False, None
    if use_ai and changes and tests:
        try:
            from core.impact_analyzer import ImpactAnalyzer
            ai = ImpactAnalyzer().analyze(diff, tests, rule_results)
            ai_used = True
        except Exception as e:
            ai_error = str(e)
            print(f"AI analysis unavailable, using rule-based results only: {e}")

    # 4. Merge
    recommended = _merge(tests, rule_by_id, ai, selection_mode if ai_used else "rule", threshold)
    selected_ids = {r["test_id"] for r in recommended}
    skipped = [{"test_id": t["test_id"], "title": t.get("title", ""),
                "rule_score": rule_by_id.get(t["test_id"], {}).get("rule_score", 0)}
               for t in tests if t["test_id"] not in selected_ids]

    components = _rule_components(changes)
    if ai_used and ai["impacted_components"]:
        ai_covered = {cid for comp in ai["impacted_components"] for cid in comp["change_ids"]}
        leftover = [c for c in changes if c["change_id"] not in ai_covered]
        components = ai["impacted_components"] + _rule_components(leftover)
    new_tests = ai["new_tests_needed"] if ai_used else _rule_new_tests(changes, rule_results, threshold)
    summary = ai["summary"] if ai_used and ai.get("summary") else _rule_summary(diff, recommended, tests)

    # 5. Confidence
    confidence = ConfidenceEvaluator().evaluate(
        changes, recommended,
        rule_ids={r["test_id"] for r in rule_results if r["rule_selected"]},
        ai_ids={r["test_id"] for r in (ai or {}).get("recommended_tests", [])},
        new_tests=new_tests, ai_confidence=(ai or {}).get("confidence", 0), ai_used=ai_used,
    )

    total = len(tests)
    result = {
        "old_title": diff["old_title"],
        "new_title": diff["new_title"],
        "ai_used": ai_used,
        "ai_error": ai_error,
        "selection_mode": selection_mode if ai_used else "rule",
        "threshold": threshold,
        "summary": summary,
        "changes": changes,
        "impacted_components": components,
        "recommended_tests": recommended,
        "skipped_tests": skipped,
        "new_tests_needed": new_tests,
        "rule_results": rule_results,
        "confidence": confidence,
        "stats": {
            **diff["stats"],
            "total_tests": total,
            "selected_tests": len(recommended),
            "skipped_tests": len(skipped),
            "reduction_pct": round((1 - len(recommended) / total) * 100, 1) if total else 0.0,
            "duration_sec": round(time.time() - t0, 2),
        },
    }

    if expected:
        result["evaluation"] = evaluate_selection(result, expected)

    if save:
        result["output_files"] = FileWriter.save_impact_outputs(result)
    return result


# ── helpers ────────────────────────────────────────────────────────────────
def _priority_from_score(score: float) -> str:
    return "High" if score >= 75 else "Medium" if score >= 50 else "Low"


def _merge(tests, rule_by_id, ai, mode, threshold) -> List[Dict]:
    ai_by_id = {r["test_id"]: r for r in (ai or {}).get("recommended_tests", [])}
    out = []
    for t in tests:
        tid = t["test_id"]
        rule = rule_by_id.get(tid, {"rule_score": 0, "rule_selected": False, "matches": []})
        a = ai_by_id.get(tid)
        pick = {"union": bool(a) or rule["rule_selected"], "ai": bool(a), "rule": rule["rule_selected"]}[mode]
        if not pick:
            continue
        rule_changes = [m["change_id"] for m in rule["matches"] if m["score"] >= threshold * 0.5]
        if a and rule["rule_selected"]:
            source = "AI + Rule"
        elif a:
            source = "AI"
        else:
            source = "Rule"
        rule_reason = "; ".join(f"{m['change_id']} ({m['impact_type'].lower()}: {', '.join(m['matched'][:3])})"
                                for m in rule["matches"][:3])
        out.append({
            "test_id": tid,
            "title": t.get("title", ""),
            "priority": a["priority"] if a else _priority_from_score(rule["rule_score"]),
            "impact_type": a["impact_type"] if a else (rule["matches"][0]["impact_type"] if rule["matches"] else "Direct"),
            "change_ids": sorted(set((a or {}).get("change_ids", []) + rule_changes), key=lambda x: int(x[1:])),
            "rule_score": rule["rule_score"],
            "source": source,
            "reason": (a or {}).get("reason") or f"Keyword match on {rule_reason}",
        })
    out.sort(key=lambda r: (-SEVERITY_RANK[r["priority"]], -r["rule_score"]))
    return out


def _rule_components(changes: List[Dict]) -> List[Dict]:
    groups: Dict[str, List[Dict]] = {}
    for c in changes:
        groups.setdefault(c.get("container") or "page", []).append(c)
    comps = []
    for section, items in groups.items():
        areas = sorted({CATEGORY_TO_QA_AREA.get(cat, "Functional") for c in items for cat in c["categories"]})
        risk = max((c["severity"] for c in items), key=lambda s: SEVERITY_RANK[s])
        comps.append({
            "component": section,
            "change_ids": [c["change_id"] for c in items],
            "functionality": ", ".join(sorted({c["element"] for c in items}))[:200],
            "qa_areas": areas,
            "risk": risk,
            "reason": "; ".join(t for c in items for t in c["details_text"])[:300],
        })
    return sorted(comps, key=lambda c: -SEVERITY_RANK[c["risk"]])


def _rule_new_tests(changes, rule_results, threshold) -> List[Dict]:
    covered = {m["change_id"] for r in rule_results for m in r["matches"] if m["score"] >= threshold}
    out = []
    for c in changes:
        if "ADDED" in c["change_types"] and c["tag"] in ("input", "button", "a", "select", "textarea", "form") \
                and c["change_id"] not in covered:
            el = c["new"]
            label = el.get("text") or el.get("label") or el["attrs"].get("placeholder") or c["element"]
            out.append({"title": f"Verify new {c['tag']} '{label}' behaviour and validation",
                        "change_ids": [c["change_id"]], "reason": "New UI element with no covering test"})
    return out


def _rule_summary(diff, recommended, tests) -> str:
    s = diff["stats"]
    if not s["total_changes"]:
        return "No functional DOM changes detected; no tests need to be executed."
    return (f"{s['total_changes']} DOM change(s) detected ({s['by_severity']['High']} high risk). "
            f"{len(recommended)} of {len(tests)} tests recommended.")
