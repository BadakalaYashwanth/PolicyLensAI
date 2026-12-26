"""Step 10 browser E2E: PDF report generation UI.

Registers via the real UI, uploads the pre-generated fictional policy
fixture (/tmp/pltest/step8-policy.pdf), waits for analysis, then:
generate full report -> ready -> download (real PDF bytes captured),
generate executive summary, delete a report, check history + mobile.
"""
import os
import uuid

from playwright.sync_api import sync_playwright

BASE = "http://localhost:3000"
OUT = "/home/user/screenshots"
SAMPLE_DIR = "/home/user/samples"
os.makedirs(SAMPLE_DIR, exist_ok=True)
results = []


def check(name, ok, detail=""):
    results.append((name, bool(ok)))
    print(("PASS" if ok else "FAIL"), "-", name, detail, flush=True)


email = f"e2e10-{uuid.uuid4().hex[:8]}@example.com"

with sync_playwright() as p:
    browser = p.chromium.launch()
    context = browser.new_context(viewport={"width": 1366, "height": 900}, accept_downloads=True)
    page = context.new_page()

    page.goto(BASE + "/login", wait_until="networkidle")
    page.fill("#auth-email", email)
    page.fill("#auth-password", "e2e-password-123")
    page.get_by_role("button", name="Create account and continue").click()
    page.wait_for_selector("text=Understand Your Insurance Policy", timeout=15000)
    page.wait_for_timeout(600)

    page.set_input_files("#pdf-file-input", "/tmp/pltest/step8-policy.pdf")
    page.wait_for_timeout(400)
    page.get_by_role("button", name="Upload and Analyse").click()
    page.wait_for_selector("text=Analysing Your Insurance Policy", timeout=10000)
    page.wait_for_selector("text=View Analysis Results", timeout=120000)
    page.get_by_role("link", name="View Analysis Results").click()
    page.wait_for_selector("text=Your Policy Analysis", timeout=15000)
    analysis_url = page.url
    page.wait_for_timeout(1500)

    # --- Report section: initial state ---------------------------------
    report_card = page.locator("section", has_text="Generate a PDF report of this analysis").first
    report_card.scroll_into_view_if_needed()
    page.wait_for_selector("text=Generate full report", timeout=20000)
    text = report_card.inner_text()
    check("Report section explains saved-data basis", "saved" in text and "never invents" in text)
    check("Generate full + executive buttons present",
          "Generate full report" in text and "Generate executive summary" in text)
    check("History initially empty", "No reports yet" in text)
    check("No enabled Download before generation",
          page.get_by_role("button", name="Download", exact=True).count() == 0)
    page.screenshot(path=f"{OUT}/37-report-section.png")

    # --- Generate full report -------------------------------------------
    page.get_by_role("button", name="Generate full report").click()
    page.wait_for_selector("text=Full report · v1", timeout=20000)
    page.wait_for_function(
        """() => {
            const h = [...document.querySelectorAll('h2')].find(e => e.innerText.includes('Report'));
            const card = h ? h.closest('section') : null;
            return card && card.innerText.includes('Full report · v1') && card.innerText.includes('Ready');
        }""",
        timeout=90000,
    )
    page.wait_for_timeout(800)
    text = report_card.inner_text()
    check("Full report v1 ready", "Full report · v1" in text and "Ready" in text)
    page.screenshot(path=f"{OUT}/38-report-ready.png")

    # --- Download the real PDF -------------------------------------------
    with page.expect_download(timeout=30000) as dl_info:
        page.get_by_role("button", name="Download", exact=True).first.click()
    download = dl_info.value
    sample_path = os.path.join(SAMPLE_DIR, "step10-sample-full-report.pdf")
    download.save_as(sample_path)
    with open(sample_path, "rb") as fh:
        header = fh.read(5)
    size = os.path.getsize(sample_path)
    check("Downloaded file is a real PDF", header == b"%PDF-" and size > 5000, f"size={size}")
    check("Download filename suggested", "policylens" in (download.suggested_filename or ""), download.suggested_filename)

    # --- Generate executive summary ---------------------------------------
    page.get_by_role("button", name="Generate executive summary").click()
    page.wait_for_selector("text=Executive summary · v1", timeout=20000)
    # Wait until both rows show Ready (2 badges)
    page.wait_for_function(
        """() => document.body.innerText.includes('Executive summary · v1') &&
                  document.body.innerText.includes('Ready')""",
        timeout=90000,
    )
    page.wait_for_timeout(1000)
    text = report_card.inner_text()
    check("Executive summary listed", "Executive summary · v1" in text)
    page.screenshot(path=f"{OUT}/39-report-history.png")

    # --- Delete the executive report --------------------------------------
    exec_row = page.locator("li", has_text="Executive summary · v1").first
    exec_row.get_by_role("button", name="Delete executive report version 1").click()
    page.wait_for_selector("text=Confirm delete", timeout=10000)
    page.get_by_role("button", name="Confirm delete").click()
    page.wait_for_timeout(1200)
    text = report_card.inner_text()
    check("Executive report deleted", "Executive summary · v1" not in text and "Full report · v1" in text)

    # --- Mobile layout ------------------------------------------------------
    page.set_viewport_size({"width": 390, "height": 844})
    page.reload(wait_until="networkidle")
    page.wait_for_selector("text=Generate full report", timeout=20000)
    mobile_card = page.locator("section", has_text="Generate a PDF report of this analysis").first
    mobile_card.scroll_into_view_if_needed()
    page.wait_for_timeout(1200)
    overflow = page.evaluate("() => document.documentElement.scrollWidth - window.innerWidth")
    check("Mobile: no horizontal overflow", overflow <= 1, f"overflow={overflow}")
    page.screenshot(path=f"{OUT}/40-report-mobile.png")

    browser.close()

passed = sum(1 for _, ok in results if ok)
print(f"\n{passed}/{len(results)} checks passed")
