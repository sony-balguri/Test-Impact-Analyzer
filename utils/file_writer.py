import os
import json
from datetime import datetime

OUTPUT_DIR = os.getenv("OUTPUT_DIR", "output")


class FileWriter:

    @staticmethod
    def _path(name: str) -> str:
        os.makedirs(OUTPUT_DIR, exist_ok=True)
        return os.path.join(OUTPUT_DIR, name)

    @staticmethod
    def read_text(path: str) -> str:
        with open(path, "r", encoding="utf-8", errors="ignore") as f:
            return f.read()

    @staticmethod
    def read_json(path: str):
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except FileNotFoundError:
            return None

    @staticmethod
    def save_json(data, name: str) -> str:
        path = FileWriter._path(name)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=4, ensure_ascii=False)
        print(f"Saved {path}")
        return path

    @staticmethod
    def save_text(content: str, name: str) -> str:
        path = FileWriter._path(name)
        with open(path, "w", encoding="utf-8") as f:
            f.write(content)
        print(f"Saved {path}")
        return path

    @staticmethod
    def save_impact_outputs(result: dict) -> dict:
        """Writes the full report, a readable summary and the execution list for automation."""
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        selected = [t["test_id"] for t in result.get("recommended_tests", [])]
        return {
            "report": FileWriter.save_json(result, f"impact_report_{stamp}.json"),
            "latest": FileWriter.save_json(result, "impact_report_latest.json"),
            "summary": FileWriter.save_text(build_markdown_report(result), f"impact_summary_{stamp}.md"),
            "selected_tests": FileWriter.save_text("\n".join(selected), "selected_tests.txt"),
        }


def build_markdown_report(r: dict) -> str:
    s = r.get("stats", {})
    lines = [
        "# Test Impact Analysis Report",
        "",
        f"- Old page: {r.get('old_title') or '-'} | New page: {r.get('new_title') or '-'}",
        f"- DOM changes detected: {s.get('total_changes', 0)}",
        f"- Tests recommended: {s.get('selected_tests', 0)} / {s.get('total_tests', 0)} "
        f"(execution reduced by {s.get('reduction_pct', 0)}%)",
        f"- Confidence: {r.get('confidence', {}).get('score', '-')}% | AI used: {r.get('ai_used')}",
        "",
        "## Summary",
        r.get("summary", ""),
        "",
        "## Detected Changes",
        "| ID | Type | Element | Section | Severity | Details |",
        "|---|---|---|---|---|---|",
    ]
    for c in r.get("changes", []):
        lines.append(f"| {c['change_id']} | {', '.join(c['change_types'])} | {c['element']} | "
                     f"{c.get('container', '')} | {c['severity']} | {'; '.join(c.get('details_text', []))} |")

    lines += ["", "## Impacted Functionalities"]
    for comp in r.get("impacted_components", []):
        lines.append(f"- **{comp.get('functionality')}** ({comp.get('component')}) - risk {comp.get('risk')} - "
                     f"{', '.join(comp.get('qa_areas', []))}: {comp.get('reason', '')}")

    lines += ["", "## Recommended Tests", "| Test ID | Title | Priority | Score | Source | Reason |", "|---|---|---|---|---|---|"]
    for t in r.get("recommended_tests", []):
        lines.append(f"| {t['test_id']} | {t.get('title', '')} | {t['priority']} | {t['rule_score']} | "
                     f"{t['source']} | {t.get('reason', '')} |")

    if r.get("new_tests_needed"):
        lines += ["", "## New Tests Needed"]
        for n in r["new_tests_needed"]:
            lines.append(f"- {n.get('title')}: {n.get('reason', '')}")

    lines += ["", "## Skipped Tests", ", ".join(t["test_id"] for t in r.get("skipped_tests", [])) or "-"]

    ev = r.get("evaluation")
    if ev:
        lines += ["", "## Evaluation",
                  f"- Precision: {ev['precision']}% | Recall: {ev['recall']}% | F1: {ev['f1']}%",
                  f"- Missed: {', '.join(ev['false_negatives']) or '-'}",
                  f"- Extra: {', '.join(ev['false_positives']) or '-'}"]
    return "\n".join(lines) + "\n"
