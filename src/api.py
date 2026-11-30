"""FastAPI wrapper for the Test Impact Analyzer (runs on port 8001 so it can sit next to QI-Copilot on 8000)."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from typing import List, Optional

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from core.dom_diff_engine import DomDiffEngine
from services.impact_service import analyze_impact
from utils.file_writer import FileWriter
from utils.test_suite_loader import load_test_suite

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

app = FastAPI(title="AI Test Impact Analyzer API")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=True,
                   allow_methods=["*"], allow_headers=["*"])


def _parse_expected(expected_tests: Optional[str]):
    if not expected_tests or not expected_tests.strip():
        return None
    text = expected_tests.strip()
    if text.startswith("{") or text.startswith("["):
        return json.loads(text)
    return {"expected_impacted_tests": [t.strip() for t in text.replace("\n", ",").split(",") if t.strip()]}


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.post("/api/analyze-impact")
async def analyze(
    old_dom: UploadFile = File(...),
    new_dom: UploadFile = File(...),
    test_suite: UploadFile = File(...),
    use_ai: bool = Form(True),
    threshold: float = Form(40.0),
    selection_mode: str = Form("union"),
    expected_tests: Optional[str] = Form(None),
):
    try:
        old_html = (await old_dom.read()).decode("utf-8", errors="ignore")
        new_html = (await new_dom.read()).decode("utf-8", errors="ignore")
        tests = load_test_suite(await test_suite.read(), filename=test_suite.filename or "suite.json")
        if not tests:
            raise HTTPException(status_code=400, detail="No test cases found in the uploaded test suite.")
        result = analyze_impact(old_html, new_html, tests, use_ai=use_ai, threshold=threshold,
                                selection_mode=selection_mode, expected=_parse_expected(expected_tests))
        result.pop("output_files", None)
        return result
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


class DiffRequest(BaseModel):
    old_dom: str
    new_dom: str


@app.post("/api/diff-dom")
def diff_dom(req: DiffRequest):
    """DOM comparison only (no tests, no AI)."""
    try:
        return DomDiffEngine().compare(req.old_dom, req.new_dom)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/report/latest")
def latest_report():
    report = FileWriter.read_json(os.path.join("output", "impact_report_latest.json"))
    if not report:
        raise HTTPException(status_code=404, detail="No report yet.")
    return report


@app.get("/api/sample")
def sample():
    """Sample inputs for a quick demo from the UI."""
    base = os.path.join(ROOT, "test_input")
    read = lambda f: FileWriter.read_text(os.path.join(base, f))
    expected = FileWriter.read_json(os.path.join(base, "expected_impact.json")) or {}
    return {
        "old_dom": read("old_dom.html"),
        "new_dom": read("new_dom.html"),
        "test_suite": read("test_suite.json"),
        "test_suite_name": "test_suite.json",
        "expected_tests": ", ".join(expected.get("expected_impacted_tests", [])),
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8001)
