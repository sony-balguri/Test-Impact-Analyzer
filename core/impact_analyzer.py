"""
AI layer: interprets the deterministic DOM diff from a QA perspective,
identifies impacted components/functionalities and selects relevant tests.
"""
from typing import Dict, List

from utils.grok_client import GrokClient
from utils.json_utils import extract_json

SYSTEM_PROMPT = "You are a senior QA lead specialised in regression test impact analysis. You answer only with valid JSON."

PROMPT_TEMPLATE = """
Perform Test Impact Analysis for a web UI change.

PAGE (old -> new title): {old_title} -> {new_title}

DOM CHANGES (from a deterministic diff of OLD vs NEW DOM):
{changes}

TEST SUITE (id | title | key steps | expected):
{catalog}

RULE-BASED CANDIDATES (keyword match score 0-100, hints only - they can be wrong):
{candidates}

TASKS:
1. Group the changes into impacted UI components and the user-facing functionalities they affect.
2. For each functionality list the QA areas affected, from: Functional, Validation, Navigation,
   UI/Layout, Accessibility, Locator/Automation, Content.
3. Select ONLY tests whose steps, locators, data or expected results are affected directly
   (they use the changed element) or indirectly (e.g. a new required field or a changed submit
   button affects every test that submits that form). Do NOT select tests for untouched areas.
4. Suggest new test cases for new or uncovered functionality.

Return ONLY JSON in exactly this shape:
{{
  "impacted_components": [
    {{"component": "", "change_ids": ["C1"], "functionality": "", "qa_areas": [""], "risk": "High|Medium|Low", "reason": ""}}
  ],
  "recommended_tests": [
    {{"test_id": "", "priority": "High|Medium|Low", "impact_type": "Direct|Indirect", "change_ids": ["C1"], "reason": ""}}
  ],
  "new_tests_needed": [
    {{"title": "", "change_ids": ["C1"], "reason": ""}}
  ],
  "summary": "",
  "confidence": 0
}}
Use only change_ids and test_ids listed above. confidence is 0-100.
"""


class ImpactAnalyzer:

    def __init__(self, max_tests_in_prompt: int = 80):
        self.grok = GrokClient()
        self.max_tests = max_tests_in_prompt

    def analyze(self, diff: Dict, tests: List[Dict], rule_results: List[Dict]) -> Dict:
        changes_txt = "\n".join(self._fmt_change(c) for c in diff["changes"]) or "(none)"
        catalog = "\n".join(self._fmt_test(t) for t in tests[: self.max_tests])
        candidates = "\n".join(
            f"{r['test_id']}: {r['rule_score']} via {','.join(m['change_id'] for m in r['matches'][:3])}"
            for r in sorted(rule_results, key=lambda r: r["rule_score"], reverse=True) if r["rule_score"] > 0
        ) or "(none)"

        prompt = PROMPT_TEMPLATE.format(
            old_title=diff.get("old_title") or "-", new_title=diff.get("new_title") or "-",
            changes=changes_txt, catalog=catalog, candidates=candidates,
        )
        raw = self.grok.generate_response(prompt, system=SYSTEM_PROMPT, json_mode=True)
        data = extract_json(raw)
        if not isinstance(data, dict):
            raise ValueError(f"LLM returned non-JSON output: {raw[:300]}")
        return self._sanitize(data, diff, tests)

    # ── formatting ─────────────────────────────────────────────────────────
    @staticmethod
    def _fmt_change(c: Dict) -> str:
        el = c.get("new") or c.get("old") or {}
        visible = el.get("text") or el.get("label") or el.get("attrs", {}).get("placeholder", "")
        return (f"{c['change_id']} | {','.join(c['change_types'])} | <{c['tag']}> {c['element']} "
                f"'{visible[:60]}' | section: {c.get('container')} | form: {c.get('form') or '-'} | "
                f"{c['severity']} | {'; '.join(c.get('details_text', []))[:250]}")

    @staticmethod
    def _fmt_test(t: Dict) -> str:
        steps = "; ".join(t.get("steps", [])[:5])
        return f"{t['test_id']} | {t.get('title', '')[:90]} | {steps[:220]} | {t.get('expected', '')[:100]}"

    # ── validation of LLM output ───────────────────────────────────────────
    @staticmethod
    def _sanitize(data: Dict, diff: Dict, tests: List[Dict]) -> Dict:
        valid_changes = {c["change_id"] for c in diff["changes"]}
        valid_tests = {t["test_id"].upper(): t["test_id"] for t in tests}

        def ids(lst):
            return [i for i in (lst or []) if i in valid_changes]

        rec, seen = [], set()
        for r in data.get("recommended_tests", []) or []:
            tid = valid_tests.get(str(r.get("test_id", "")).strip().upper())
            if not tid or tid in seen:
                continue
            seen.add(tid)
            rec.append({
                "test_id": tid,
                "priority": r.get("priority") if r.get("priority") in ("High", "Medium", "Low") else "Medium",
                "impact_type": r.get("impact_type") if r.get("impact_type") in ("Direct", "Indirect") else "Direct",
                "change_ids": ids(r.get("change_ids")),
                "reason": str(r.get("reason", ""))[:400],
            })

        comps = []
        for c in data.get("impacted_components", []) or []:
            comps.append({
                "component": c.get("component", ""),
                "change_ids": ids(c.get("change_ids")),
                "functionality": c.get("functionality", ""),
                "qa_areas": c.get("qa_areas", []) or [],
                "risk": c.get("risk") if c.get("risk") in ("High", "Medium", "Low") else "Medium",
                "reason": c.get("reason", ""),
            })

        try:
            conf = max(0, min(100, int(float(data.get("confidence", 0)))))
        except (TypeError, ValueError):
            conf = 0

        return {
            "impacted_components": comps,
            "recommended_tests": rec,
            "new_tests_needed": [
                {"title": n.get("title", ""), "change_ids": ids(n.get("change_ids")), "reason": n.get("reason", "")}
                for n in (data.get("new_tests_needed") or []) if n.get("title")
            ],
            "summary": data.get("summary", ""),
            "confidence": conf,
        }
