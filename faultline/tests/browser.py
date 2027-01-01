"""Smoke-test the actual standalone HTML with networking disabled in Chromium."""

from __future__ import annotations

import os
import shutil
from pathlib import Path

from playwright.sync_api import Page, sync_playwright

ROOT = Path(__file__).resolve().parents[1]


def preview(page: Page, label: str) -> None:
    """Capture synthetic records only, for the repository's visual checks."""
    if folder := os.getenv("PREVIEW_DIR"):
        Path(folder).mkdir(parents=True, exist_ok=True)
        page.mouse.move(0, 0)
        page.screenshot(path=Path(folder) / f"{label}.png", full_page=True)


def verify(page: Page, width: int) -> None:
    """Cover input edits, ground truth, explanations, thresholds and drill-down."""
    name = "desktop" if width > 800 else "mobile"
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.set_default_timeout(5000)
    page.goto((ROOT / "FaultLine.html").as_uri())
    assert page.inner_text("#score") == "82.21", errors
    assert page.locator(".driver").count() == 6
    assert page.evaluate("document.documentElement.scrollWidth") == width
    preview(page, name)
    page.click("#explain")
    assert page.locator("#details").is_visible()
    page.click("#done")
    page.locator("#sensor4").press("Home")
    assert page.inner_text("#score") != "82.21"
    assert "No recorded label" in page.inner_text("#ground")
    page.click("#reset")
    assert page.inner_text("#score") == "82.21"
    page.select_option("#example", "8691")
    assert page.inner_text("#status") == "Below threshold"
    assert "Machine failure" in page.inner_text("#ground")
    page.click(".thresholdLink")
    assert page.evaluate("document.documentElement.scrollWidth") == width
    assert page.inner_text('[data-group="fn"] strong') == "9"
    assert page.inner_text('[data-group="fp"] strong') == "24"
    assert page.inner_text("#recall") == "76.9%"
    assert page.locator("#models tr:first-child td:nth-child(2)").inner_text() == "0.0195"
    if width < 500:
        assert page.locator(".tableWrap").evaluate("(e) => e.scrollWidth <= e.clientWidth")
    preview(page, name + "-evaluation")
    page.click("#half")
    assert page.inner_text('[data-group="fp"] strong') == "1"
    page.click('[data-group="fp"]')
    assert page.input_value("#example") == "9497"
    assert "No failure" in page.inner_text("#ground")
    page.click("#evalTab")
    page.locator("#cut").press("End")
    assert page.inner_text("#alerts") == "0 alerts"
    assert page.locator('[data-group="tp"]').is_disabled()
    page.click("#tuned")
    assert page.inner_text("#alerts") == "54 alerts"
    page.click('[data-group="fn"]')
    assert "Machine failure" in page.inner_text("#ground")
    assert not errors, errors
    print("UI_OK", name, "offline input edits, reset, explanation, evaluation and error review")


if __name__ == "__main__":
    with sync_playwright() as playwright:
        binary = os.environ.get("CHROME_BIN") or shutil.which("google-chrome")
        browser = playwright.chromium.launch(executable_path=binary)
        for w, h in ((1360, 960), (390, 844)):
            context = browser.new_context(viewport={"width": w, "height": h}, offline=True)
            verify(context.new_page(), w)
            context.close()
        browser.close()
