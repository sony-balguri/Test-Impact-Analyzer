"""
Rule-based (explainable, offline) mapping of DOM changes -> test cases.

A test "references" a changed element when its title/steps/expected result contain the
element's visible text/label/placeholder (strong evidence) or its id/name tokens.
  score = reference_strength (0..1) x severity factor x 100
Extras:
  - Phrase disambiguation: 'password' inside 'Forgot password?' is not a reference to the password field.
  - Token damping: identifier tokens present in most tests (e.g. 'login' in 'open the login page') carry no signal.
  - Indirect impact: a high-risk change / new control inside a form impacts tests that submit that form.
"""
import re
from typing import Dict, List

from core.keywords import element_evidence, normalize, tokens
from utils.test_suite_loader import test_to_text

SEVERITY_FACTOR = {"High": 1.0, "Medium": 0.75, "Low": 0.4}
INDIRECT_FACTOR = 0.6
FULL_EVIDENCE = 4.0     # raw evidence weight treated as a certain reference


class TestCaseMapper:

    def __init__(self, threshold: float = 40.0):
        self.threshold = threshold

    def map(self, changes: List[Dict], tests: List[Dict], page_phrases: List[str] = None) -> List[Dict]:
        page_phrases = page_phrases or []
        texts = {t["test_id"]: normalize(test_to_text(t)) for t in tests}
        tok_sets = {tid: tokens(txt) for tid, txt in texts.items()}
        damping = self._token_damping(tok_sets)
        evidence = {c["change_id"]: self._change_evidence(c) for c in changes}

        results = []
        for t in tests:
            tid = t["test_id"]
            text, toks = texts[tid], tok_sets[tid]
            best, hits = 0.0, []
            for c in changes:
                ev = evidence[c["change_id"]]
                d_raw, d_terms = self._score(ev["direct"], text, toks, page_phrases, damping)
                i_raw, i_terms = self._score(ev["indirect"], text, toks, page_phrases, damping)
                i_raw *= INDIRECT_FACTOR
                raw = max(d_raw, i_raw)
                if raw <= 0:
                    continue
                strength = min(1.0, raw / FULL_EVIDENCE)
                score = round(strength * SEVERITY_FACTOR[c["severity"]] * 100, 1)
                kind = "Direct" if d_raw >= i_raw else "Indirect"
                hits.append({"change_id": c["change_id"], "score": score, "impact_type": kind,
                             "matched": (d_terms if kind == "Direct" else i_terms)[:6]})
                best = max(best, score)

            hits.sort(key=lambda h: h["score"], reverse=True)
            strong = len([h for h in hits if h["score"] >= self.threshold])
            final = round(min(100.0, best + (min(15.0, 5.0 * (strong - 1)) if strong > 1 else 0)), 1)
            results.append({
                "test_id": tid,
                "title": t.get("title", ""),
                "rule_score": final,
                "rule_selected": final >= self.threshold,
                "matches": hits[:5],
            })
        return results

    # ── helpers ────────────────────────────────────────────────────────────
    @staticmethod
    def _token_damping(tok_sets: Dict[str, set]) -> Dict[str, float]:
        n = len(tok_sets)
        if n < 5:
            return {}
        df: Dict[str, int] = {}
        for toks in tok_sets.values():
            for tk in toks:
                df[tk] = df.get(tk, 0) + 1
        return {tk: max(0.0, (1 - c / n) * 2) for tk, c in df.items() if c / n > 0.5}

    @staticmethod
    def _collect(elements: List[Dict]):
        phrases, toks = [], {}
        for el in elements:
            p, t = element_evidence(el)
            phrases += p
            for k, w in t:
                toks[k] = max(toks.get(k, 0), w)
        return list(dict.fromkeys(phrases)), toks

    def _change_evidence(self, c: Dict) -> Dict:
        direct = self._collect([e for e in (c.get("old"), c.get("new")) if e])
        indirect = ([], {})
        if c.get("form") and (c["severity"] == "High" or "ADDED" in c["change_types"] or "REMOVED" in c["change_types"]):
            indirect = self._collect(c.get("form_peers", []))
        return {"direct": direct, "indirect": indirect}

    @staticmethod
    def _score(evidence, text: str, toks: set, page_phrases: List[str], damping: Dict[str, float]):
        phrases, tok_weights = evidence
        if not phrases and not tok_weights:
            return 0.0, []
        own = {p for p, _ in phrases}
        words = set(tok_weights) | {w for p in own for w in p.split()}

        # blank out other elements' phrases that merely contain this element's words
        # (e.g. 'forgot password' is not a reference to the password field)
        scoped = f" {text} "
        for longer in sorted(page_phrases, key=len, reverse=True):
            if longer in own or len(longer.split()) < 2:
                continue
            if words & set(longer.split()) and f" {longer} " in scoped:
                scoped = scoped.replace(f" {longer} ", "  ")
        scoped_toks = tokens(scoped) if scoped.strip() != text else toks

        raw, matched, covered = 0.0, [], set()
        for phrase, w in phrases:
            if f" {phrase} " in scoped:
                raw += w * (1.5 if len(phrase.split()) > 1 else 1.0)
                matched.append(phrase)
                covered.update(tokens(phrase))
        for tok, w in tok_weights.items():
            if tok in scoped_toks and tok not in covered:
                w *= damping.get(tok, 1.0)
                if w > 0:
                    raw += w
                    matched.append(tok)
        return raw, matched
