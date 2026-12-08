"""
Captures README media from the running stack (used by the e2e GitHub workflow):
  docs/canvas-*.png      n8n editor canvas of each workflow
  docs/execution-*.png   a successful execution of each workflow (green nodes)
  docs/portal-*.png      the demo portal
  docs/demo.webm         walkthrough video of the portal

    pip install playwright && playwright install chromium
    python scripts/capture.py
"""
import json
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
N8N = "http://localhost:5678"
PORTAL = "http://localhost:8080"
OWNER = {"email": "demo@example.com", "firstName": "Demo", "lastName": "Owner", "password": "DemoPassw0rd!"}
WORKFLOWS = [("hiring", "HiringScreener01"), ("claims", "ClaimAnalyzer001"), ("chatbot", "WebsiteChatbot01")]


def dismiss(page):
    for _ in range(3):
        page.keyboard.press("Escape")
        page.wait_for_timeout(200)
    for text in ("Skip", "Get started", "Close", "Dismiss", "Got it"):
        loc = page.get_by_role("button", name=text)
        if loc.count():
            try:
                loc.first.click(timeout=1000)
            except Exception:
                pass


def fit(page):
    canvas = page.locator(".vue-flow__pane, [data-test-id='canvas']").first
    canvas.click(position={"x": 30, "y": 30})
    page.keyboard.press("1")  # n8n shortcut: zoom to fit
    page.wait_for_timeout(1200)


def canvases(browser):
    ctx = browser.new_context(viewport={"width": 1600, "height": 900}, device_scale_factor=1)
    r = ctx.request.post(N8N + "/rest/owner/setup", data=OWNER)
    if not r.ok:  # owner may already exist: log in instead
        ctx.request.post(N8N + "/rest/login", data={"emailOrLdapLoginId": OWNER["email"], "password": OWNER["password"]})
    page = ctx.new_page()
    for short, wid in WORKFLOWS:
        page.goto(f"{N8N}/workflow/{wid}")
        page.wait_for_selector(".vue-flow__node", timeout=60000)
        page.wait_for_timeout(1500)
        dismiss(page)
        fit(page)
        page.screenshot(path=str(DOCS / f"canvas-{short}.png"))
        # latest successful execution
        page.goto(f"{N8N}/workflow/{wid}/executions")
        page.wait_for_timeout(4000)
        dismiss(page)
        page.screenshot(path=str(DOCS / f"execution-{short}.png"))
    ctx.close()


def portal_video(browser):
    ctx = browser.new_context(viewport={"width": 1360, "height": 860}, record_video_dir=str(DOCS / "_video"),
                              record_video_size={"width": 1360, "height": 860})
    page = ctx.new_page()
    page.goto(PORTAL)
    page.wait_for_timeout(1500)
    for i in range(3):
        page.click(f"#candSamples .chip >> nth={i}")
        page.wait_for_timeout(700)
        page.click("#screenBtn")
        page.wait_for_selector("#hiringResult .verdict", timeout=120000)
        page.wait_for_timeout(2200)
        if i == 0:
            page.screenshot(path=str(DOCS / "portal-hiring.png"))
    page.click(".tab[data-tab=claims]")
    for i in range(4):
        page.click(f"#claimSamples .chip >> nth={i}")
        page.wait_for_timeout(700)
        page.click("#claimBtn")
        page.wait_for_function("!document.querySelector('#claimBtn').disabled", timeout=120000)
        page.wait_for_timeout(2200)
        if i == 2:
            page.screenshot(path=str(DOCS / "portal-claims.png"))
    page.click(".tab[data-tab=chat]")
    page.wait_for_timeout(800)
    for i, text in enumerate(["Hi", "Does my home insurance cover a burst pipe?", "What's the status of my claim?",
                              "It's CLM-100231", "Do you insure boats?", "Yes please, I'd like to talk to a person"]):
        page.fill("#chatText", "")
        page.type("#chatText", text, delay=35)
        page.keyboard.press("Enter")
        page.wait_for_function(f"document.querySelectorAll('.msg.bot:not(.typing)').length >= {i + 2}", timeout=120000)
        page.wait_for_timeout(1500)
    page.screenshot(path=str(DOCS / "portal-chatbot.png"))
    page.wait_for_timeout(1000)
    ctx.close()
    vid = next((DOCS / "_video").glob("*.webm"))
    vid.rename(DOCS / "demo.webm")
    (DOCS / "_video").rmdir()


if __name__ == "__main__":
    DOCS.mkdir(exist_ok=True)
    with sync_playwright() as p:
        b = p.chromium.launch()
        canvases(b)
        portal_video(b)
        b.close()
    print("captured:", sorted(x.name for x in DOCS.iterdir()))
