"""Step 4 browser E2E: real PDF pipeline through UI + extraction review page."""
import uuid
from playwright.sync_api import sync_playwright

BASE = "http://localhost:3000"
OUT = "/home/user/screenshots"
results = []

def check(name, ok, detail=""):
    results.append((name, bool(ok)))
    print(("PASS" if ok else "FAIL"), "-", name, detail)

email = f"e2e4-{uuid.uuid4().hex[:8]}@example.com"

with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page(viewport={"width": 1366, "height": 900})

    # Register via real UI
    page.goto(BASE + "/login", wait_until="networkidle")
    page.fill("#auth-email", email)
    page.fill("#auth-password", "e2e-password-123")
    page.get_by_role("button", name="Create account and continue").click()
    page.wait_for_selector("text=Understand Your Insurance Policy", timeout=15000)
    page.wait_for_timeout(600)

    # Upload the synthetic 4-page policy; real pipeline runs server-side
    page.set_input_files("#pdf-file-input", "/tmp/pltest/step4-policy.pdf")
    page.wait_for_timeout(400)
    page.get_by_role("button", name="Upload and Analyse").click()
    page.wait_for_selector("text=Analysing Your Insurance Policy", timeout=10000)
    check("Processing screen (real backend)", "Development mode" not in page.content())
    page.wait_for_selector("text=View Analysis Results", timeout=60000)
    check("Pipeline completes -> results link", page.locator("text=View Analysis Results").is_visible())
    page.screenshot(path=f"{OUT}/18-processing-real-step4.png", full_page=True)

    # Analysis overview now populated from extraction (still no pros/cons: Step 6)
    page.get_by_role("link", name="View Analysis Results").click()
    page.wait_for_selector("text=Your Policy Analysis", timeout=15000)
    page.wait_for_timeout(800)
    content = page.content()
    check("Overview shows extracted insurer", "SampleCare Insurance Ltd" in content)
    check("Overview shows extracted premium", "Rs.12,500" in content)
    check("No pipeline-pending notice now", "analysis content not generated yet" not in content)
    check("Pros still honestly empty (Step 6)", "No benefits were found" in content)
    page.screenshot(path=f"{OUT}/19-analysis-extracted-overview.png", full_page=True)

    # Extraction review page
    page.get_by_role("link", name="View Extraction Details").click()
    page.wait_for_selector("text=Document Extraction Review", timeout=15000)
    page.wait_for_timeout(800)
    content = page.content()
    check("Fields: insurer extracted", "SampleCare Insurance Ltd" in content)
    check("Fields: premium extracted", "Rs.12,500" in content)
    check("Fields: copayment 20%", "20%" in content)
    check("Fields: maternity Not found (explicit)", "Not found" in content)
    check("Sections detected", "WAITING PERIODS" in content and "EXCLUSIONS" in content)
    check("Stages logged", "extracting_text" in content and "segmenting_clauses" in content)
    page.screenshot(path=f"{OUT}/20-extraction-review-top.png", full_page=True)

    # Page navigation: Page 2 shows waiting-period text
    page.get_by_role("tab", name="Page 2").click()
    page.wait_for_timeout(400)
    check("Page 2 tab shows waiting period text", "initial waiting period is 30 days" in page.content())

    # Negation clause intact in clause list
    page.locator("#clause-category").scroll_into_view_if_needed()
    page.select_option("#clause-category", "exclusion")
    page.wait_for_timeout(500)
    check("Negation clause intact under Exclusion filter",
          "not covered unless approved in writing" in page.content())
    page.screenshot(path=f"{OUT}/21-extraction-clauses.png", full_page=True)
    page.select_option("#clause-category", "all")

    # Tables rendered
    page.locator("text=Extracted tables").scroll_into_view_if_needed()
    page.wait_for_timeout(400)
    check("Table extracted in UI", "Benefit" in page.content() and "Hospitalisation" in page.content())
    page.screenshot(path=f"{OUT}/22-extraction-tables.png", full_page=True)

    # Ownership: second user's token gets 404 on extraction endpoints
    isolation = page.evaluate("""async () => {
      const email = 'other4-' + Math.random().toString(36).slice(2,10) + '@example.com';
      const reg = await fetch('/api/v1/auth/register', {method:'POST', headers:{'Content-Type':'application/json'},
        body: JSON.stringify({email, password:'other-pass-123'})});
      const {access_token} = await reg.json();
      const docId = location.pathname.split('/')[2];
      const r = await fetch(`/api/v1/documents/${docId}/extracted-fields`, {headers:{Authorization:'Bearer '+access_token}});
      return r.status;
    }""")
    check("Other user -> 404 on extraction endpoints", isolation == 404, str(isolation))

    browser.close()

print("\n===== SUMMARY =====")
passed = sum(1 for _, ok in results if ok)
print(f"{passed}/{len(results)} checks passed")
for name, ok in results:
    if not ok:
        print("FAILED:", name)
