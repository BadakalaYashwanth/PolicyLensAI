"""Step 11 §11: drive the official MCP Inspector UI against the live
PolicyLens MCP server (Streamable HTTP + Bearer JWT) and screenshot
a real tool call. Inspector URL with proxy token is passed via argv.
"""
import json
import sys

from playwright.sync_api import sync_playwright

INSPECTOR_URL = sys.argv[1]
setup = json.load(open("/tmp/step11_inspector_setup.json"))
OUT = "/home/user/screenshots"

with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page(viewport={"width": 1400, "height": 950})
    page.set_default_timeout(120000)
    page.goto(INSPECTOR_URL, wait_until="commit", timeout=120000)
    page.wait_for_selector("text=MCP Inspector", timeout=120000)
    page.wait_for_timeout(2500)
    page.screenshot(path=f"{OUT}/44-mcp-inspector-initial.png", timeout=90000, animations="disabled")

    # Transport: choose Streamable HTTP if a selector exists.
    # (Inspector 0.15 defaults to Streamable HTTP; select when present.)
    selects = page.locator("select")
    info = []
    for i in range(selects.count()):
        el = selects.nth(i)
        try:
            opts = el.locator("option").all_inner_texts()
            info.append((i, opts, el.input_value()))
        except Exception as e:
            info.append((i, f"ERR {e}", ""))
    print("SELECTS:", info)
    inputs = page.locator("input")
    labels = []
    for i in range(min(inputs.count(), 20)):
        el = inputs.nth(i)
        labels.append((i, el.get_attribute("placeholder"), el.get_attribute("type")))
    print("INPUTS:", labels)
    buttons = page.locator("button").all_inner_texts()
    print("BUTTONS:", [b for b in buttons if b.strip()][:25])
    browser.close()
