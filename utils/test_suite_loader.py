"""
Loads an existing test suite into a common shape:
  {"test_id", "title", "steps": [..], "expected", "module", "priority"}

Supported: .json, .xlsx/.xls, .csv, .txt/.md (QI-Copilot generated_test_cases.txt format).
"""
import io
import json
import os
import re
from typing import List, Dict, Union

_ALIASES = {
    "test_id": ["test_id", "id", "test case id", "testcaseid", "tc_id", "tc id", "test id"],
    "title": ["title", "scenario", "test case", "test scenario", "summary", "name", "description"],
    "steps": ["steps", "test steps", "test_steps", "procedure"],
    "expected": ["expected", "expected result", "expected_result", "expected output"],
    "module": ["module", "feature", "component", "area", "tags"],
    "priority": ["priority", "severity"],
}


def _norm_key(k: str) -> str:
    return re.sub(r"[\s_\-]+", " ", str(k).strip().lower())


def _pick(row: dict, field: str):
    normalized = {_norm_key(k): v for k, v in row.items()}
    for alias in _ALIASES[field]:
        v = normalized.get(_norm_key(alias))
        if v is not None and str(v).strip() and str(v).lower() != "nan":
            return v
    return ""


def _to_steps(v) -> List[str]:
    if isinstance(v, list):
        return [str(s).strip() for s in v if str(s).strip()]
    parts = re.split(r"\n|(?<=\.)\s+(?=\d+[.)])|;", str(v or ""))
    steps = [re.sub(r"^\s*(\d+[.)]|-|\*)\s*", "", p).strip(" *") for p in parts]
    return [s for s in steps if re.search(r"\w", s)]


def _normalize_rows(rows: List[dict]) -> List[Dict]:
    tests = []
    for i, row in enumerate(rows, start=1):
        tid = str(_pick(row, "test_id") or f"TC-{i:03d}").strip()
        tests.append({
            "test_id": tid,
            "title": str(_pick(row, "title")).strip(),
            "steps": _to_steps(_pick(row, "steps")),
            "expected": str(_pick(row, "expected")).strip(),
            "module": str(_pick(row, "module")).strip(),
            "priority": str(_pick(row, "priority")).strip(),
        })
    return tests


def parse_text_suite(text: str) -> List[Dict]:
    """Parses LLM-style test case text (TC-001 ... Title ... Test Steps ... Expected Result)."""
    text = text.replace("\r", "")
    blocks = re.split(r"(?=(?:\*\*)?\bTC[-_]?\d+\b)", text)
    tests = []
    for block in blocks:
        m = re.match(r"(?:\*\*)?(TC[-_]?\d+)", block.strip())
        if not m:
            continue
        tid = m.group(1).replace("_", "-")
        title = re.search(r"Title\**\s*[:\-]\s*\**\s*(.+)", block, re.I)
        steps = re.search(r"(?:Test\s+)?Steps\**\s*[:\-]?\s*\**([\s\S]*?)(?=Expected|$)", block, re.I)
        expected = re.search(r"Expected\s+Result\**\s*[:\-]?\s*\**([\s\S]*?)(?=\n\s*\n|\bTC[-_]?\d+|$)", block, re.I)
        tests.append({
            "test_id": tid,
            "title": title.group(1).strip(" *") if title else "",
            "steps": [s for s in _to_steps(steps.group(1)) if s] if steps else [],
            "expected": re.sub(r"\s+", " ", expected.group(1)).strip(" -*") if expected else "",
            "module": "",
            "priority": "",
        })
    # de-duplicate (first occurrence wins)
    seen, unique = set(), []
    for t in tests:
        if t["test_id"] not in seen:
            seen.add(t["test_id"])
            unique.append(t)
    return unique


def load_test_suite(source: Union[str, bytes], filename: str = "") -> List[Dict]:
    """source: a file path, or raw content (str/bytes) together with its filename."""
    if isinstance(source, str) and not filename and os.path.exists(source):
        filename = source
        with open(source, "rb") as f:
            source = f.read()

    ext = os.path.splitext(filename.lower())[1]
    raw = source if isinstance(source, bytes) else source.encode("utf-8")

    if ext in (".xlsx", ".xls", ".csv"):
        import pandas as pd
        df = pd.read_csv(io.BytesIO(raw)) if ext == ".csv" else pd.read_excel(io.BytesIO(raw))
        return _normalize_rows(df.fillna("").to_dict(orient="records"))

    text = raw.decode("utf-8", errors="ignore")
    if ext == ".json" or text.lstrip().startswith(("[", "{")):
        data = json.loads(text)
        if isinstance(data, dict):
            data = data.get("test_cases") or data.get("tests") or []
        return _normalize_rows(data)

    return parse_text_suite(text)


def test_to_text(t: Dict) -> str:
    return " ".join([t.get("title", ""), " ".join(t.get("steps", [])), t.get("expected", ""), t.get("module", "")])
