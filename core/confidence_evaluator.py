"""
Hybrid confidence score (same idea as QI-Copilot: rule-based + LLM score):
  - Coverage (40): share of High/Medium changes that are covered by a selected test or a new-test suggestion
  - Agreement (30): overlap between rule-based and AI test selection
  - AI self-assessment (30): LLM confidence (rule-only mode redistributes this weight)
"""
from typing import Dict, List


class ConfidenceEvaluator:

    def evaluate(self, changes: List[Dict], recommended: List[Dict], rule_ids: set, ai_ids: set,
                 new_tests: List[Dict], ai_confidence: int, ai_used: bool) -> Dict:
        important = {c["change_id"] for c in changes if c["severity"] in ("High", "Medium")}
        covered = set()
        for r in recommended:
            covered.update(r.get("change_ids", []))
        for n in new_tests:
            covered.update(n.get("change_ids", []))
        coverage = (len(important & covered) / len(important)) if important else 1.0

        if ai_used:
            union = rule_ids | ai_ids
            agreement = (len(rule_ids & ai_ids) / len(union)) if union else 1.0
            score = coverage * 40 + agreement * 30 + (ai_confidence / 100) * 30
        else:
            agreement = None
            score = coverage * 70 + (20 if recommended or not important else 0)

        uncovered = sorted(important - covered, key=lambda x: int(x[1:]))
        return {
            "score": round(min(score, 95), 1),
            "coverage_pct": round(coverage * 100, 1),
            "agreement_pct": round(agreement * 100, 1) if agreement is not None else None,
            "ai_confidence": ai_confidence if ai_used else None,
            "uncovered_changes": uncovered,
        }
