"""Step 7 browser E2E: main analysis experience (Pros/Cons/Questions)."""
import uuid

from playwright.sync_api import sync_playwright

BASE = "http://localhost:3000"
OUT = "/home/user/screenshots"
results = []


def check(name, ok, detail=""):
    results.append((name, bool(ok)))
    print(("PASS" if ok else "FAIL"), "-", name, detail)


email = f"e2e7-{uuid.uuid4().hex[:8]}@example.com"

with sync_playwright() as p:
    browser = p.chromium.launch()
    context = browser.new_context(
        viewport={"width": 1366, "height": 900},
        permissions=["clipboard-read", "clipboard-write"],
    )
    page = context.new_page()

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
    page.wait_for_selector("text=View Analysis Results", timeout=90000)
    page.get_by_role("link", name="View Analysis Results").click()
    page.wait_for_selector("text=Your Policy Analysis", timeout=15000)
    # Wait for Step 7 content (hybrid + presentation run inside the job)
    page.wait_for_selector("text=What is good about this policy?", timeout=30000)
    for _ in range(15):
        page.wait_for_timeout(1500)
        if "Questions you should ask" in page.inner_text("body") and "30 days" in page.inner_text("body"):
            break
        page.reload(wait_until="networkidle")
        page.wait_for_selector("text=What is good about this policy?", timeout=30000)
    text = page.inner_text("body")
    check("Overview insurer", "SampleCare Insurance Ltd" in text)
    check("Overview sum insured", "Rs.5,00,000" in text)
    check("Pros section present", "What is good about this policy?" in text)
    check("Cons section present", "What should you be careful about?" in text)
    check("Questions section present", "Questions you should ask" in text)
    check("Waiting period con (30 days)", "30 days" in text)
    check("Co-payment con (20%)", "20%" in text)
    check("Deductible con (Rs.5,000)", "Rs.5,000" in text)
    check("Priority badge shown", "priority" in text.lower())
    check("No unsupported presented as fact", "Unsupported — not a policy fact" not in text)
    check("Not a replacement for advice disclaimer",
          "does not replace" in text)
    page.screenshot(path=f"{OUT}/30-analysis-pros-cons-top.png", full_page=True)

    # Evidence expand + deep link to extraction page
    page.get_by_role("button", name="Show evidence").first.click()
    page.wait_for_timeout(500)
    text = page.inner_text("body")
    check("Evidence excerpt visible", "Supporting clause" in text)
    check("Open-in-document link present", "Open this page in the document" in text)
    page.screenshot(path=f"{OUT}/31-analysis-evidence-open.png", full_page=True)
    page.get_by_role("link", name="Open this page in the document").first.click()
    page.wait_for_selector("text=Document Extraction Review", timeout=20000)
    page.wait_for_timeout(1000)
    check("Deep link lands on extraction review", "extraction" in page.url)
    page.screenshot(path=f"{OUT}/32-extraction-deep-link.png", full_page=True)

    # Back to analysis: feedback + copy questions
    page.go_back()
    page.wait_for_selector("text=Your Policy Analysis", timeout=20000)
    page.wait_for_timeout(800)
    page.get_by_role("button", name="Mark finding as Helpful").first.click()
    page.wait_for_timeout(800)
    check("Feedback accepted (thanks shown)", "Thanks — feedback recorded." in page.inner_text("body"))

    page.get_by_role("button", name="Copy All Questions").scroll_into_view_if_needed()
    page.get_by_role("button", name="Copy All Questions").click()
    page.wait_for_timeout(600)
    text = page.inner_text("body")
    check("Copy-all feedback state", "Copied" in text)
    page.screenshot(path=f"{OUT}/33-questions-copy-feedback.png", full_page=True)

    browser.close()

passed = sum(1 for _, ok in results if ok)
print(f"\n{passed}/{len(results)} passed")
for name, ok in results:
    if not ok:
        print("FAILED:", name)
