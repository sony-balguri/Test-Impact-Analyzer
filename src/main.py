import os
import sys

# Project root on path BEFORE project imports
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from services.impact_service import analyze_impact
from services.evaluation_service import evaluate_selection
from utils.file_writer import FileWriter
from utils.test_suite_loader import load_test_suite

DEFAULTS = {
    "old": "test_input/old_dom.html",
    "new": "test_input/new_dom.html",
    "suite": "test_input/test_suite.json",
    "expected": "test_input/expected_impact.json",
}


def ask(prompt: str, default: str) -> str:
    value = input(f"{prompt} [{default}]: ").strip().strip('"')
    return value or default


def print_result(r: dict):
    s = r["stats"]
    print("\n===== DOM CHANGES =====\n")
    for c in r["changes"]:
        print(f"{c['change_id']:>4} [{c['severity']:<6}] {','.join(c['change_types']):<40} {c['element']}")
        for d in c["details_text"]:
            print(f"        - {d}")

    print("\n===== IMPACTED FUNCTIONALITIES =====\n")
    for comp in r["impacted_components"]:
        print(f"- [{comp['risk']}] {comp['functionality']} ({comp['component']}) -> {', '.join(comp['qa_areas'])}")

    print("\n===== RECOMMENDED TESTS =====\n")
    for t in r["recommended_tests"]:
        print(f"{t['test_id']:<10} {t['priority']:<7} {t['source']:<10} score={t['rule_score']:<6} {t['title']}")
        print(f"           reason: {t['reason']}")

    if r["new_tests_needed"]:
        print("\n===== NEW TESTS NEEDED =====\n")
        for n in r["new_tests_needed"]:
            print(f"- {n['title']}  ({', '.join(n['change_ids'])})")

    print("\n===== SUMMARY =====\n")
    print(r["summary"])
    print(f"AI used: {r['ai_used']}" + (f" (fallback reason: {r['ai_error']})" if r["ai_error"] else ""))
    print(f"Tests to execute: {s['selected_tests']} / {s['total_tests']}  |  Execution reduced by {s['reduction_pct']}%")
    print(f"Confidence: {r['confidence']['score']}%")

    ev = r.get("evaluation")
    if ev:
        print("\n===== EVALUATION =====\n")
        print(f"Precision: {ev['precision']}%  Recall: {ev['recall']}%  F1: {ev['f1']}%  Accuracy: {ev['accuracy']}%")
        print(f"Missed (false negatives): {', '.join(ev['false_negatives']) or '-'}")
        print(f"Extra  (false positives): {', '.join(ev['false_positives']) or '-'}")
        if "change_detection" in ev:
            cd = ev["change_detection"]
            print(f"Change detection recall: {cd['recall']}%  missed: {', '.join(cd['missed']) or '-'}")


def impact_analysis_flow(with_evaluation: bool = False):
    old_path = ask("Old DOM file", DEFAULTS["old"])
    new_path = ask("New DOM file", DEFAULTS["new"])
    suite_path = ask("Test suite (.json/.xlsx/.csv/.txt)", DEFAULTS["suite"])
    use_ai = ask("Use AI (y/n)", "y").lower().startswith("y")
    threshold = float(ask("Rule relevance threshold (0-100)", "40"))

    expected = None
    if with_evaluation:
        expected = FileWriter.read_json(ask("Expected impact file", DEFAULTS["expected"]))
        if not expected:
            print("Expected impact file not found - continuing without evaluation.")

    tests = load_test_suite(suite_path)
    print(f"\nLoaded {len(tests)} test cases. Analyzing...\n")

    result = analyze_impact(
        old_html=FileWriter.read_text(old_path),
        new_html=FileWriter.read_text(new_path),
        tests=tests,
        use_ai=use_ai,
        threshold=threshold,
        expected=expected,
    )
    print_result(result)


def evaluate_last_report_flow():
    report = FileWriter.read_json("output/impact_report_latest.json")
    if not report:
        print("No report found. Run an impact analysis first.")
        return
    expected = FileWriter.read_json(ask("Expected impact file", DEFAULTS["expected"]))
    ev = evaluate_selection(report, expected or {})
    report["evaluation"] = ev
    FileWriter.save_json(report, "impact_report_latest.json")
    print(f"\nPrecision: {ev['precision']}%  Recall: {ev['recall']}%  F1: {ev['f1']}%")
    print(f"Missed: {', '.join(ev['false_negatives']) or '-'} | Extra: {', '.join(ev['false_positives']) or '-'}")


def capture_dom_flow():
    from utils.dom_fetcher import capture_dom_to_file
    url = input("Enter URL: ").strip()
    out = ask("Save as", DEFAULTS["old"])
    capture_dom_to_file(url, out)


def main():
    print("===== AI Test Impact Analyzer =====")
    print("1. Analyze Impact (Old DOM vs New DOM)")
    print("2. Analyze Impact + Evaluate against expected results")
    print("3. Evaluate last report")
    print("4. Capture DOM from URL (baseline)")

    choice = input("Select option: ").strip()
    if choice == "1":
        impact_analysis_flow()
    elif choice == "2":
        impact_analysis_flow(with_evaluation=True)
    elif choice == "3":
        evaluate_last_report_flow()
    elif choice == "4":
        capture_dom_flow()
    else:
        print("Invalid choice")


if __name__ == "__main__":
    main()
