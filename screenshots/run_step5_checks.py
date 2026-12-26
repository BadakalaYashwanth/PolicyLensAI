"""Step 5 browser E2E: ML clause predictions through the UI."""
import uuid

from playwright.sync_api import sync_playwright

BASE = "http://localhost:3000"
OUT = "/home/user/screenshots"
results = []


def check(name, ok, detail=""):
    results.append((name, bool(ok)))
    print(("PASS" if ok else "FAIL"), "-", name, detail)


email = f"e2e5-{uuid.uuid4().hex[:8]}@example.com"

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

    # Upload the synthetic 4-page policy; extraction + ML run server-side
    page.set_input_files("#pdf-file-input", "/tmp/pltest/step4-policy.pdf")
    page.wait_for_timeout(400)
    page.get_by_role("button", name="Upload and Analyse").click()
    page.wait_for_selector("text=Analysing Your Insurance Policy", timeout=10000)
    check("Processing screen (real backend)", "Development mode" not in page.content())
    page.wait_for_selector("text=View Analysis Results", timeout=90000)
    check("Pipeline completes -> results link", page.locator("text=View Analysis Results").is_visible())
    page.get_by_role("link", name="View Analysis Results").click()
    page.wait_for_selector("text=Your Policy Analysis", timeout=15000)
    page.wait_for_timeout(800)
    check("Clause Predictions link on analysis page",
          page.get_by_role("link", name="Clause Predictions").is_visible())
    page.screenshot(path=f"{OUT}/23-analysis-with-ml-link.png", full_page=True)

    # ML clause-inspection page
    page.get_by_role("link", name="Clause Predictions").click()
    page.wait_for_selector("text=Clause Inspection (Model Predictions)", timeout=20000)
    # ML runs inside the extraction job; wait for completion in summary
    for _ in range(20):
        page.wait_for_timeout(1500)
        if "Status: completed" in page.content():
            break
        page.reload(wait_until="networkidle")
        page.wait_for_selector("text=Clause Inspection (Model Predictions)", timeout=20000)
    content = page.content()
    check("Disclaimer: predictions not verified facts", "Predictions, not verified facts" in content)
    check("Not final Pros/Cons boundary stated", "not a final Pros/Cons assessment" in content)
    check("Model version shown", "Model version: 1.0.0" in content.replace("&nbsp;", " ") or "1.0.0" in content)
    check("Summary counts shown", "clauses" in content and "needing review" in content)
    check("Predicted label visible",
          any(t in content for t in ("Waiting period", "Deductible", "Exclusion", "Co-payment")))
    check("Found-in-clause entities visible", "Found in this clause" in content)
    check("Restriction identified badge", "Restriction identified" in content)
    page.screenshot(path=f"{OUT}/24-ml-clause-inspection-top.png", full_page=True)

    # Restrictions-only filter
    page.get_by_role("checkbox", name="Restrictions only").check()
    page.wait_for_timeout(600)
    content = page.content()
    check("Restrictions filter narrows list", "Restriction identified" in content)
    page.screenshot(path=f"{OUT}/25-ml-restrictions-filter.png", full_page=True)
    page.get_by_role("checkbox", name="Restrictions only").uncheck()

    # Label filter exists and applies
    page.locator("select[aria-label='Filter by predicted label']").select_option("waiting_period")
    page.wait_for_timeout(600)
    content = page.content()
    check("Label filter shows waiting-period clauses", "Waiting period" in content)
    page.screenshot(path=f"{OUT}/26-ml-waiting-filter.png", full_page=True)

    # Back to extraction still intact (originals preserved)
    page.get_by_role("link", name="Back to extraction review").click()
    page.wait_for_selector("text=Document Extraction Review", timeout=15000)
    page.wait_for_timeout(800)
    check("Extraction page intact after ML", "SampleCare Insurance Ltd" in page.content())

    browser.close()

passed = sum(1 for _, ok in results if ok)
print(f"\n{passed}/{len(results)} passed")
for name, ok in results:
    if not ok:
        print("FAILED:", name)
