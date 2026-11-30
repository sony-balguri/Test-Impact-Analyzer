"""
Model evaluation against a ground-truth file you prepare when you modify the DOM:

{
  "expected_impacted_tests": ["TC-001", "TC-004"],
  "expected_changed_elements": ["login-btn", "remember-me", "Register"]   # optional
}
"""
from typing import Dict, List, Union

from core.keywords import normalize


def _norm_ids(ids: List[str]) -> set:
    return {str(i).strip().upper().replace("_", "-") for i in ids if str(i).strip()}


def evaluate_selection(result: Dict, expected: Union[Dict, List]) -> Dict:
    if isinstance(expected, list):
        expected = {"expected_impacted_tests": expected}

    exp = _norm_ids(expected.get("expected_impacted_tests", []))
    got = _norm_ids([t["test_id"] for t in result.get("recommended_tests", [])])
    total = result.get("stats", {}).get("total_tests", 0)

    tp, fp, fn = exp & got, got - exp, exp - got
    tn = total - len(tp | fp | fn) if total else 0
    precision = len(tp) / len(got) if got else (1.0 if not exp else 0.0)
    recall = len(tp) / len(exp) if exp else 1.0
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) else 0.0
    accuracy = (len(tp) + tn) / total if total else 0.0

    evaluation = {
        "precision": round(precision * 100, 1),
        "recall": round(recall * 100, 1),
        "f1": round(f1 * 100, 1),
        "accuracy": round(accuracy * 100, 1),
        "true_positives": sorted(tp),
        "false_positives": sorted(fp),
        "false_negatives": sorted(fn),
        "expected_count": len(exp),
        "selected_count": len(got),
        "ideal_reduction_pct": round((1 - len(exp) / total) * 100, 1) if total else 0.0,
        "actual_reduction_pct": result.get("stats", {}).get("reduction_pct", 0.0),
    }

    exp_elements = expected.get("expected_changed_elements") or []
    if exp_elements:
        haystack = " || ".join(
            normalize(" ".join([c["element"], " ".join(c.get("details_text", [])),
                                str((c.get("old") or {}).get("attrs", {})), str((c.get("new") or {}).get("attrs", {})),
                                (c.get("old") or {}).get("text", ""), (c.get("new") or {}).get("text", "")]))
            for c in result.get("changes", [])
        )
        found = [e for e in exp_elements if normalize(e) and normalize(e) in haystack]
        evaluation["change_detection"] = {
            "expected": exp_elements,
            "detected": found,
            "missed": [e for e in exp_elements if e not in found],
            "recall": round(len(found) / len(exp_elements) * 100, 1),
        }
    return evaluation
