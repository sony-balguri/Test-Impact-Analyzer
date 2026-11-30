# AI Test Impact Analyzer

Standalone project (separate from QI-Copilot) that compares an **old DOM** with a **new DOM**, identifies the impacted UI components and functionalities, and recommends **only the relevant test cases** from an existing suite.

```
Developer changes UI → Old DOM vs New DOM diff → impacted functionality (AI) → relevant tests → selected_tests.txt → automation runs only those
```

## Architecture (reuses QI-Copilot layering)

| Layer | QI-Copilot | Test Impact Analyzer |
|---|---|---|
| `utils/` | grok_client, file_writer, dom_fetcher | grok_client (+JSON mode), file_writer, dom_fetcher (capture baseline), test_suite_loader, json_utils |
| `core/` | generators, locator engine, confidence evaluator | dom_parser, dom_diff_engine, test_case_mapper, impact_analyzer, confidence_evaluator, keywords |
| `services/` | locator_service, confidence_service, batch_service | impact_service (pipeline), evaluation_service |
| `src/` | main.py (CLI), api.py (FastAPI :8000) | main.py (CLI), api.py (FastAPI :8001) |
| `frontend/` | React + Vite + Tailwind (:3000) | React + Vite + Tailwind (:3001) |

### Pipeline (`services/impact_service.py`)
1. **DomDiffEngine** – parses both DOMs, matches elements (data-testid → id → name → aria-label → label → text → href → fuzzy) and detects `ADDED`, `REMOVED`, `ATTRIBUTE_CHANGED`, `TEXT_CHANGED`, `SECTION_CHANGED`, `REORDERED` with severity and category (functional / locator / content / layout / style).
2. **TestCaseMapper** (rules, offline) – scores every test 0–100 against each change; includes indirect impact (e.g. new field in a form → tests that submit the form).
3. **ImpactAnalyzer** (Groq LLM) – groups changes into impacted functionalities + QA areas, selects tests, suggests new tests.
4. **Merge** – `union` (default, safest), `ai`, or `rule`. Falls back to rules automatically if AI is unavailable.
5. **ConfidenceEvaluator** – change coverage + AI/rule agreement + AI self-score.
6. **Outputs** – `output/impact_report_*.json`, `impact_summary_*.md`, `selected_tests.txt`.

## Setup (Windows)
```
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env      # add GROK_API_KEY
```

## Run
CLI (press Enter to use the sample files):
```
python src/main.py
```
API + UI:
```
python src/api.py
cd frontend && npm install && npm run dev      # http://localhost:3001
```

## Evaluating the model
1. Capture the baseline DOM (menu option 4, or save page source) → `test_input/old_dom.html`.
2. Copy it to `new_dom.html` and modify it (reshuffle buttons, rename ids/text, add/remove fields or links).
3. Write the ground truth in `test_input/expected_impact.json`:
   ```json
   {"expected_changed_elements": ["login-btn", "remember-me"],
    "expected_impacted_tests": ["TC-001", "TC-004"]}
   ```
4. Run menu option 2 (or fill "Expected impacted tests" in the UI) → precision, recall, F1, accuracy, change-detection recall.

Test suite formats: `.json`, `.xlsx`/`.csv` (columns: Test Case ID, Title, Test Steps, Expected Result), or QI-Copilot's `generated_test_cases.txt`.

## Future enhancement
Git-based input (pull changed UI files / PR diff instead of DOM snapshots) plugs in before step 1 without changing the rest of the pipeline.
