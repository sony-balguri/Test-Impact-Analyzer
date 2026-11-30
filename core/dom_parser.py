"""
Parses an HTML DOM into a flat list of QA-relevant elements (same idea as
QI-Copilot's parse_html_snapshot, extended with xpath, section context,
form membership and label resolution needed for impact analysis).
"""
import re
from typing import Dict, List, Optional

from bs4 import BeautifulSoup, Tag

INTERACTIVE_TAGS = {"input", "button", "a", "select", "textarea", "option", "form", "label", "img", "iframe"}
STRUCTURE_TAGS = {"h1", "h2", "h3", "h4", "h5", "h6", "table", "dialog"}
TRACKED_TAGS = INTERACTIVE_TAGS | STRUCTURE_TAGS
CONTAINER_TAGS = {"form", "header", "nav", "main", "footer", "aside", "section", "fieldset", "dialog", "table", "ul", "ol"}
SKIP_TAGS = {"script", "style", "noscript", "meta", "link", "svg", "path", "template"}
NO_TEXT_TAGS = {"form", "select", "table", "img", "input", "iframe"}

TRACKED_ATTRS = [
    "id", "name", "type", "placeholder", "aria-label", "data-testid", "data-qa", "data-cy",
    "class", "href", "value", "role", "disabled", "required", "readonly", "hidden", "checked",
    "selected", "maxlength", "minlength", "pattern", "min", "max", "action", "method", "onclick",
    "for", "src", "alt", "title", "style", "tabindex", "aria-hidden", "aria-disabled", "target",
]


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def _xpath(el: Tag) -> str:
    parts = []
    node = el
    while isinstance(node, Tag) and node.name not in ("[document]",):
        parent = node.parent
        if parent is None:
            break
        same = parent.find_all(node.name, recursive=False)
        idx = next((i for i, s in enumerate(same) if s is node), 0) + 1
        parts.insert(0, f"{node.name}[{idx}]")
        node = parent
    return "/" + "/".join(parts)


def _describe_container(el: Tag) -> str:
    heading = el.find(re.compile(r"^h[1-6]$|^legend$|^caption$"))
    if el.get("id"):
        return f"{el.name}#{el['id']}"
    if el.get("name"):
        return f"{el.name}[name={el['name']}]"
    if el.get("aria-label"):
        return f"{el.name}[{el['aria-label']}]"
    if heading and _clean(heading.get_text()):
        return f"{el.name}:{_clean(heading.get_text())[:40]}"
    return el.name


def _container(el: Tag) -> str:
    for anc in el.parents:
        if not isinstance(anc, Tag) or anc.name in ("html", "body", "[document]"):
            break
        if anc.name in CONTAINER_TAGS or anc.get("id") or anc.get("role") in ("dialog", "navigation", "form", "region"):
            return _describe_container(anc)
    return "page"


def _form(el: Tag) -> Optional[str]:
    form = el if el.name == "form" else el.find_parent("form")
    if not form:
        return None
    return form.get("id") or form.get("name") or form.get("action") or "form"


def _own_text(el: Tag) -> str:
    """Text of an element excluding text owned by nested tracked/identified elements."""
    chunks = []
    for child in el.children:
        if isinstance(child, str):
            chunks.append(child)
        elif isinstance(child, Tag) and child.name not in SKIP_TAGS and not _is_tracked(child):
            chunks.append(_own_text(child))
    return _clean(" ".join(chunks))


def _is_tracked(el: Tag) -> bool:
    if el.name in SKIP_TAGS:
        return False
    if el.name in TRACKED_TAGS:
        return True
    a = el.attrs
    return bool(a.get("id") or a.get("data-testid") or a.get("data-qa") or a.get("data-cy")
                or a.get("role") or a.get("onclick"))


def _attrs(el: Tag) -> Dict[str, str]:
    out = {}
    for k in TRACKED_ATTRS:
        if k in el.attrs:
            v = el.attrs[k]
            if isinstance(v, list):
                v = " ".join(sorted(v))
            out[k] = _clean(str(v)) if v is not None else "true"
            if out[k] == "" and k in ("disabled", "required", "readonly", "hidden", "checked", "selected"):
                out[k] = "true"
    return out


def _logical_name(tag: str, a: Dict[str, str], text: str, label: str) -> str:
    for candidate in (a.get("data-testid"), a.get("data-qa"), a.get("data-cy"), a.get("id"), a.get("name"),
                      a.get("aria-label"), label, text, a.get("placeholder"), a.get("alt"), a.get("href")):
        if candidate:
            slug = re.sub(r"[^a-zA-Z0-9]+", "-", candidate.strip()).strip("-").lower()[:50]
            if slug:
                return f"{tag}:{slug}"
    return tag


def parse_dom(html: str) -> Dict:
    soup = BeautifulSoup(html or "", "lxml")
    for t in soup(list(SKIP_TAGS)):
        t.decompose()

    labels = {}
    for lab in soup.find_all("label"):
        if lab.get("for"):
            labels[lab["for"]] = _clean(lab.get_text(" "))

    elements: List[Dict] = []
    order = 0
    for el in soup.find_all(True):
        if not _is_tracked(el):
            continue
        a = _attrs(el)
        tag = el.name

        if tag in NO_TEXT_TAGS:
            text = ""
        elif tag in ("button", "a", "label", "option") or re.match(r"^h[1-6]$", tag):
            text = _clean(el.get_text(" "))
        else:
            text = _own_text(el)
        text = text[:150]

        # skip empty generic nodes with no identity
        if tag not in INTERACTIVE_TAGS and not text and not (a.get("id") or a.get("data-testid") or a.get("role")):
            continue

        label = labels.get(a.get("id", ""), "")
        if not label and el.find_parent("label") is not None:
            label = _clean(el.find_parent("label").get_text(" "))

        order += 1
        elements.append({
            "order": order,
            "tag": tag,
            "text": text,
            "label": label[:100],
            "attrs": a,
            "xpath": _xpath(el),
            "container": _container(el),
            "form": _form(el),
            "name": _logical_name(tag, a, text, label),
        })

    title = _clean(soup.title.get_text()) if soup.title else ""
    return {"title": title, "elements": elements, "element_count": len(elements)}
