import re
from typing import Dict, List, Set, Tuple

STOPWORDS = {
    "the", "a", "an", "to", "of", "and", "or", "is", "are", "be", "on", "in", "for", "with", "by", "at", "as",
    "this", "that", "it", "its", "your", "you", "my", "me", "we", "our", "from", "into", "not", "no", "yes",
    "btn", "button", "link", "input", "field", "form", "div", "span", "container", "wrapper", "label", "text",
    "item", "list", "section", "page", "click", "enter", "true", "false", "http", "https", "www", "com",
    "html", "php", "aspx", "index", "main", "col", "row", "id", "name", "type", "here", "please", "icon",
}

# attribute -> weight when used as matching evidence
PHRASE_WEIGHTS = {"text": 3.0, "label": 3.0, "aria-label": 3.0, "placeholder": 2.5, "title": 2.0, "alt": 2.0, "value": 1.5}
TOKEN_WEIGHTS = {"data-testid": 2.5, "id": 2.0, "name": 2.0, "href": 1.5, "type": 1.0}


def normalize(text: str) -> str:
    text = re.sub(r"([a-z])([A-Z])", r"\1 \2", text or "")
    text = re.sub(r"[^a-zA-Z0-9]+", " ", text).lower()
    return re.sub(r"\s+", " ", text).strip()


def _stem(tok: str) -> str:
    return tok[:-1] if len(tok) > 4 and tok.endswith("s") else tok


def tokens(text: str) -> Set[str]:
    return {_stem(t) for t in normalize(text).split() if len(t) > 2 and t not in STOPWORDS and not t.isdigit()}


def element_evidence(el: Dict) -> Tuple[List[Tuple[str, float]], List[Tuple[str, float]]]:
    """Returns (phrases, tokens) with weights describing how tests would refer to this element."""
    if not el:
        return [], []
    a = el.get("attrs", {})
    fields = {"text": el.get("text", ""), "label": el.get("label", ""), **a}

    phrases, toks = [], {}
    for key, w in PHRASE_WEIGHTS.items():
        p = normalize(fields.get(key, ""))
        if p and len(p) > 2 and len(p.split()) <= 8 and p not in STOPWORDS:
            phrases.append((p, w))
    for key, w in {**TOKEN_WEIGHTS, **{k: 1.0 for k in PHRASE_WEIGHTS}}.items():
        for t in tokens(fields.get(key, "")):
            toks[t] = max(toks.get(t, 0), w if key in TOKEN_WEIGHTS else 1.0)
    return phrases, sorted(toks.items())
