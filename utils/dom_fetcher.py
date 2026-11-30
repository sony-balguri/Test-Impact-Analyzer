"""Capture a rendered page DOM to a file (baseline for impact analysis). Playwright is optional."""
import os


def fetch_rendered_dom(url: str) -> str:
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()
        page.goto(url)
        page.wait_for_load_state("networkidle")
        html = page.content()
        browser.close()
    return html


def capture_dom_to_file(url: str, out_path: str) -> str:
    html = fetch_rendered_dom(url)
    os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(html)
    print(f"DOM captured to {out_path}")
    return out_path
