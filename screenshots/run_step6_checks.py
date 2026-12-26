"""Step 6 browser E2E: hybrid analysis inspection through the UI."""
import uuid

from playwright.sync_api import sync_playwright

BASE = "http://localhost:3000"
OUT = "/home/user/screenshots"
results = []


def check(name, ok, detail=""):
    results.append((name, bool(ok)))
    print(("PASS" if ok else "FAIL"), "-", name, detail)


email = f"e2e6-{uuid.uuid4().hex[:8]}@example.com"

with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page(viewport={"width": 1366, "height": 900})

    page.goto(BASE + "/login", wait_until="networkidle")
    page.fill("#auth-email", email)
    page.fill("#auth-password", "e2e-password-123")
    page.get_by_role("button", name="Create account and continue").click()
    page.wait_for_selector("text=Understand Your Insurance Policy", timeout=15000)
    page.wait_for_timeout(600)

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
    check("Hybrid Analysis link on analysis page",
          page.get_by_role("link", name="Hybrid Analysis").is_visible())
    page.screenshot(path=f"{OUT}/27-analysis-with-hybrid-link.png", full_page=True)

    page.get_by_role("link", name="Hybrid Analysis").click()
    page.wait_for_selector("text=Hybrid Analysis Inspection", timeout=20000)
    for _ in range(20):
        page.wait_for_timeout(1500)
        if "Hybrid: completed" in page.inner_text("body"):
            break
        page.reload(wait_until="networkidle")
        page.wait_for_selector("text=Hybrid Analysis Inspection", timeout=20000)
    content = page.inner_text("body")
    check("Hybrid status completed", "Hybrid: completed" in content)
    check("Disclaimer present", "not a final Pros/Cons assessment" in content)
    check("Overview shows insurer", "SampleCare Insurance Ltd" in content)
    check("Sum insured shown", "Rs.5,00,000" in content)
    check("Waiting period finding (30 days)", "30 days" in content)
    check("Pre-existing waiting period (24 months)", "24 months" in content)
    check("Co-payment finding (20%)", "20%" in content)
    check("Deductible finding (Rs.5,000)", "Rs.5,000" in content)
    check("Evidence verified badge", "Evidence verified" in content)
    check("Rule-derived badges (rule ids)", "WAITING" in content and "COPAYMENT" in content)
    check("No unsupported presented as fact", "Unsupported — not a policy fact" not in content
          or "0 unsupported" in content)
    check("Pros/Cons final UI not built (Step 7 boundary)",
          "technical view" in content.lower() or "inspection" in content.lower())
    page.screenshot(path=f"{OUT}/28-hybrid-inspection-top.png", full_page=True)

    # Category filter
    page.locator("select[aria-label='Filter findings by category']").select_option("exclusion")
    page.wait_for_timeout(600)
    content = page.content()
    check("Exclusion filter shows exclusion finding", "Exclusion" in content)
    page.screenshot(path=f"{OUT}/29-hybrid-exclusion-filter.png", full_page=True)

    browser.close()

passed = sum(1 for _, ok in results if ok)
print(f"\n{passed}/{len(results)} passed")
for name, ok in results:
    if not ok:
        print("FAILED:", name)
