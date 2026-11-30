"""
Deterministic OLD vs NEW DOM comparison.

Detects per element:
  ADDED, REMOVED, ATTRIBUTE_CHANGED, TEXT_CHANGED, SECTION_CHANGED (moved to another
  container/form), REORDERED (relative position changed within its section),
  POSITION_SHIFTED (only its absolute xpath changed - reported in stats, low risk).
"""
from dataclasses import dataclass, field, asdict
from difflib import SequenceMatcher
from typing import Dict, List, Optional, Tuple

from core.dom_parser import parse_dom, INTERACTIVE_TAGS
from core.keywords import element_evidence

LOCATOR_ATTRS = {"id", "name", "data-testid", "data-qa", "data-cy", "aria-label", "placeholder"}
BEHAVIOR_ATTRS = {"type", "disabled", "required", "readonly", "hidden", "checked", "selected", "maxlength",
                  "minlength", "pattern", "min", "max", "action", "method", "onclick", "href", "for", "value",
                  "target", "aria-hidden", "aria-disabled", "tabindex", "role", "src"}
STYLE_ATTRS = {"class", "style"}
SEVERITY_RANK = {"High": 3, "Medium": 2, "Low": 1}


@dataclass
class DomChange:
    change_id: str
    element: str
    tag: str
    change_types: List[str]
    severity: str
    categories: List[str]
    container: str = ""
    form: Optional[str] = None
    details: List[Dict] = field(default_factory=list)
    details_text: List[str] = field(default_factory=list)
    old: Optional[Dict] = None
    new: Optional[Dict] = None
    form_peers: List[Dict] = field(default_factory=list)   # submit controls of the same form (indirect impact)

    def to_dict(self) -> dict:
        return asdict(self)

    def summary(self) -> str:
        return (f"{self.change_id} | {','.join(self.change_types)} | {self.tag} '{self.element}' | "
                f"section: {self.container} | {self.severity} | {'; '.join(self.details_text)[:300]}")


class DomDiffEngine:

    def __init__(self, fuzzy_threshold: float = 0.6, include_position_shifts: bool = False):
        self.fuzzy_threshold = fuzzy_threshold
        self.include_position_shifts = include_position_shifts

    # ── Public ──────────────────────────────────────────────────────────────
    def compare(self, old_html: str, new_html: str) -> Dict:
        old_dom, new_dom = parse_dom(old_html), parse_dom(new_html)
        old_els, new_els = old_dom["elements"], new_dom["elements"]

        pairs, removed, added = self._match(old_els, new_els)
        reordered = self._detect_reorder(pairs)

        changes: List[DomChange] = []
        position_shifts = 0
        for o, n in pairs:
            ch = self._compare_pair(o, n, reordered.get(id(o)))
            if ch is None:
                continue
            if ch.change_types == ["POSITION_SHIFTED"]:
                position_shifts += 1
                if not self.include_position_shifts:
                    continue
            changes.append(ch)

        for kind, els in (("REMOVED", removed), ("ADDED", added)):
            ids = {e["attrs"].get("id") for e in els if e["attrs"].get("id")}
            for e in els:
                if e["tag"] == "label" and e["attrs"].get("for") in ids:
                    continue   # label travels with its control
                changes.append(self._single(e, kind))

        changes.sort(key=lambda c: (c.new or c.old)["order"])
        for i, c in enumerate(changes, start=1):
            c.change_id = f"C{i}"
            c.form_peers = self._form_peers(c, old_els + new_els)

        counts: Dict[str, int] = {}
        for c in changes:
            for t in c.change_types:
                counts[t] = counts.get(t, 0) + 1

        return {
            "old_title": old_dom["title"],
            "new_title": new_dom["title"],
            "changes": [c.to_dict() for c in changes],
            "page_phrases": sorted({p for e in old_els + new_els for p, _ in element_evidence(e)[0]}),
            "stats": {
                "old_elements": len(old_els),
                "new_elements": len(new_els),
                "matched_elements": len(pairs),
                "total_changes": len(changes),
                "position_shifts": position_shifts,
                "by_type": counts,
                "by_severity": {s: sum(1 for c in changes if c.severity == s) for s in ("High", "Medium", "Low")},
            },
        }

    # ── Matching ────────────────────────────────────────────────────────────
    @staticmethod
    def _keys(el: Dict) -> List[Tuple]:
        a, tag = el["attrs"], el["tag"]
        value_part = a.get("value", "") if a.get("type") in ("radio", "checkbox") else ""
        keys = []
        for k in ("data-testid", "data-qa", "data-cy"):
            if a.get(k):
                keys.append(("testid", a[k]))
        if a.get("id"):
            keys.append(("id", tag, a["id"]))
        if a.get("name"):
            keys.append(("name", tag, a["name"], value_part))
        if a.get("aria-label"):
            keys.append(("aria", tag, a["aria-label"].lower()))
        if el["text"]:
            keys.append(("text", tag, el["text"].lower()))
        if el["label"]:
            keys.append(("label", tag, el["label"].lower()))
        if a.get("href"):
            keys.append(("href", tag, a["href"]))
        if a.get("placeholder"):
            keys.append(("placeholder", tag, a["placeholder"].lower()))
        if a.get("alt") or a.get("src"):
            keys.append(("media", tag, a.get("alt", ""), a.get("src", "")))
        return keys

    def _match(self, old_els: List[Dict], new_els: List[Dict]):
        un_old = list(old_els)
        un_new = list(new_els)
        pairs: List[Tuple[Dict, Dict]] = []

        for key_kind in ("testid", "id", "name", "aria", "label", "text", "href", "placeholder", "media"):
            def index(els):
                idx: Dict[Tuple, List[Dict]] = {}
                for e in els:
                    for k in self._keys(e):
                        if k[0] == key_kind:
                            idx.setdefault(k, []).append(e)
                return idx
            oi, ni = index(un_old), index(un_new)
            for k, olist in oi.items():
                nlist = ni.get(k)
                if len(olist) == 1 and nlist and len(nlist) == 1:
                    o, n = olist[0], nlist[0]
                    if any(o is x for x in un_old) and any(n is x for x in un_new):
                        pairs.append((o, n))
                        un_old = [x for x in un_old if x is not o]
                        un_new = [x for x in un_new if x is not n]

        # fuzzy pass for remaining elements of the same tag
        candidates = []
        for o in un_old:
            for n in un_new:
                if o["tag"] == n["tag"]:
                    score = SequenceMatcher(None, self._signature(o), self._signature(n)).ratio()
                    if score >= self.fuzzy_threshold:
                        candidates.append((score, o, n))
        candidates.sort(key=lambda x: x[0], reverse=True)
        used_o, used_n = set(), set()
        for score, o, n in candidates:
            if id(o) in used_o or id(n) in used_n:
                continue
            used_o.add(id(o)); used_n.add(id(n))
            pairs.append((o, n))
        removed = [o for o in un_old if id(o) not in used_o]
        added = [n for n in un_new if id(n) not in used_n]
        return pairs, removed, added

    @staticmethod
    def _signature(el: Dict) -> str:
        a = el["attrs"]
        return " | ".join([el["tag"], a.get("type", ""), el["text"], el["label"], a.get("placeholder", ""),
                           a.get("class", ""), el["container"], a.get("href", "")]).lower()

    # ── Re-order detection (LIS within each section) ────────────────────────
    @staticmethod
    def _detect_reorder(pairs) -> Dict[int, Tuple[str, List[str]]]:
        groups: Dict[str, List[Tuple[Dict, Dict]]] = {}
        for o, n in pairs:
            if o["container"] == n["container"]:
                groups.setdefault(o["container"], []).append((o, n))

        moved: Dict[int, Tuple[str, List[str]]] = {}
        for items in groups.values():
            if len(items) < 2:
                continue
            items.sort(key=lambda p: p[0]["order"])
            seq = [p[1]["order"] for p in items]
            keep = _lis_indices(seq)
            for i, (o, n) in enumerate(items):
                if i in keep:
                    continue
                passed = [j for j, p in enumerate(items)
                          if j != i and ((j < i and p[1]["order"] > n["order"]) or (j > i and p[1]["order"] < n["order"]))]
                moved[id(o)] = ("Medium", [items[j][1]["name"] for j in passed])
                # elements that were jumped over also changed relative position (e.g. a swap)
                level = "Medium" if len(passed) <= 2 else "Low"
                for j in passed:
                    po = items[j][0]
                    if id(po) not in moved or moved[id(po)][0] == "Low":
                        prev = moved.get(id(po), (level, []))[1]
                        moved[id(po)] = (level, prev + [n["name"]])
        return moved

    # ── Pair comparison ─────────────────────────────────────────────────────
    def _compare_pair(self, o: Dict, n: Dict, reorder: Optional[Tuple[str, List[str]]]) -> Optional[DomChange]:
        types, cats, details, texts = [], set(), [], []
        severity = "Low"

        def bump(level):
            nonlocal severity
            if SEVERITY_RANK[level] > SEVERITY_RANK[severity]:
                severity = level

        oa, na = o["attrs"], n["attrs"]
        for attr in sorted(set(oa) | set(na)):
            ov, nv = oa.get(attr), na.get(attr)
            if ov == nv:
                continue
            if attr in LOCATOR_ATTRS:
                cat, lvl = "locator", "High"
            elif attr in BEHAVIOR_ATTRS:
                cat, lvl = "functional", "High"
            elif attr in STYLE_ATTRS:
                cat, lvl = "style", "Low"
            else:
                cat, lvl = "content", "Medium"
            cats.add(cat); bump(lvl)
            details.append({"kind": "attribute", "attribute": attr, "old": ov, "new": nv, "category": cat})
            texts.append(f"{attr}: {ov if ov is not None else '(none)'} -> {nv if nv is not None else '(none)'}")
        if details:
            types.append("ATTRIBUTE_CHANGED")

        if o["text"] != n["text"] or o["label"] != n["label"]:
            types.append("TEXT_CHANGED")
            cats.add("content")
            if o["tag"] in ("button", "a", "label", "option"):
                cats.add("locator")
            bump("Medium")
            if o["text"] != n["text"]:
                details.append({"kind": "text", "old": o["text"], "new": n["text"]})
                texts.append(f"text: '{o['text']}' -> '{n['text']}'")
            if o["label"] != n["label"]:
                details.append({"kind": "label", "old": o["label"], "new": n["label"]})
                texts.append(f"label: '{o['label']}' -> '{n['label']}'")

        if o["container"] != n["container"] or o["form"] != n["form"]:
            types.append("SECTION_CHANGED")
            cats.update({"layout", "functional"} if o["form"] != n["form"] else {"layout"})
            bump("High" if o["form"] != n["form"] else "Medium")
            details.append({"kind": "section", "old": o["container"], "new": n["container"],
                            "old_form": o["form"], "new_form": n["form"]})
            texts.append(f"moved section: {o['container']} -> {n['container']}")
        elif reorder is not None:
            level, moved_past = reorder
            types.append("REORDERED")
            cats.update({"layout", "locator"})
            bump(level)
            details.append({"kind": "order", "moved_past": moved_past, "old_xpath": o["xpath"], "new_xpath": n["xpath"]})
            texts.append(f"reordered (now relative to: {', '.join(moved_past[:4])})")

        if not types:
            if o["xpath"] != n["xpath"]:
                return DomChange("", n["name"], n["tag"], ["POSITION_SHIFTED"], "Low", ["locator"],
                                 n["container"], n["form"],
                                 [{"kind": "xpath", "old": o["xpath"], "new": n["xpath"]}],
                                 ["absolute xpath changed"], o, n)
            return None

        if o["xpath"] != n["xpath"]:
            details.append({"kind": "xpath", "old": o["xpath"], "new": n["xpath"]})

        name = n["name"] if n["name"] == o["name"] else f"{o['name']} -> {n['name']}"
        return DomChange("", name, n["tag"], types, severity, sorted(cats), n["container"], n["form"],
                         details, texts, o, n)

    @staticmethod
    def _single(el: Dict, kind: str) -> DomChange:
        interactive = el["tag"] in INTERACTIVE_TAGS
        if kind == "REMOVED":
            severity = "High" if interactive else "Medium"
            cats = ["functional", "locator"] if interactive else ["content"]
        else:
            severity = "Medium" if interactive else "Low"
            cats = ["functional", "new-feature"] if interactive else ["content"]
        a = el["attrs"]
        desc = ", ".join(f"{k}={v}" for k, v in a.items() if k in ("id", "name", "type", "placeholder", "href", "required"))
        text = f"{kind.lower()}: <{el['tag']}> '{el['text'] or el['label']}' {desc}".strip()
        return DomChange("", el["name"], el["tag"], [kind], severity, cats, el["container"], el["form"],
                         [{"kind": kind.lower()}], [text],
                         el if kind == "REMOVED" else None, el if kind == "ADDED" else None)

    @staticmethod
    def _form_peers(change: DomChange, elements: List[Dict]) -> List[Dict]:
        if not change.form:
            return []
        peers, seen = [], {(change.new or change.old)["name"]}
        for e in elements:
            if e["form"] != change.form:
                continue
            t = e["attrs"].get("type", "")
            is_submit = (e["tag"] == "button" and t in ("", "submit")) or (e["tag"] == "input" and t in ("submit", "image"))
            if is_submit and e["name"] not in seen:
                seen.add(e["name"])
                peers.append({"name": e["name"], "tag": e["tag"], "text": e["text"], "label": e["label"], "attrs": e["attrs"]})
        return peers[:4]


def _lis_indices(seq: List[int]) -> set:
    """Indices of one longest increasing subsequence."""
    import bisect
    tails, tails_idx, prev = [], [], [-1] * len(seq)
    for i, v in enumerate(seq):
        pos = bisect.bisect_left(tails, v)
        if pos == len(tails):
            tails.append(v); tails_idx.append(i)
        else:
            tails[pos] = v; tails_idx[pos] = i
        prev[i] = tails_idx[pos - 1] if pos > 0 else -1
    keep, k = set(), tails_idx[-1] if tails_idx else -1
    while k != -1:
        keep.add(k); k = prev[k]
    return keep
