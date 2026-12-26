"""Step 2 automated UI checks + screenshots (development mock environment)."""
from playwright.sync_api import sync_playwright

BASE = "http://localhost:3000"
OUT = "/home/user/screenshots"
results = []

def check(name, ok, detail=""):
    results.append((name, bool(ok), detail))
    print(("PASS" if ok else "FAIL"), "-", name, detail)

def overflow(page):
    return page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1")

with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page(viewport={"width": 1366, "height": 900})
    page.goto(BASE + "/", wait_until="networkidle")
    page.wait_for_timeout(800)

    check("Dashboard heading visible", page.get_by_role("heading", name="Understand Your Insurance Policy").is_visible())
    check("Sample data labelled", page.locator("text=Sample data").first.is_visible())
    check("Recent analysis row visible", page.locator("text=sample-health-policy.pdf").first.is_visible())
    page.screenshot(path=f"{OUT}/01-dashboard-desktop.png", full_page=True)

    # Invalid file validation
    page.set_input_files("#pdf-file-input", "/tmp/pltest/bad.txt")
    page.wait_for_timeout(300)
    check("Invalid (.txt) rejected with alert", page.locator("[role=alert]").first.is_visible())

    # Oversized file validation
    page.set_input_files("#pdf-file-input", "/tmp/pltest/huge.pdf")
    page.wait_for_timeout(300)
    check("Oversized PDF rejected", "larger than the maximum" in page.content())

    # Valid file selection + preview + remove
    page.set_input_files("#pdf-file-input", "/tmp/pltest/policy.pdf")
    page.wait_for_timeout(300)
    check("Valid PDF preview shows filename", page.locator("text=policy.pdf", has_text="policy.pdf").first.is_visible() if False else page.get_by_text("policy.pdf", exact=True).is_visible())
    check("Upload and Analyse button appears", page.get_by_role("button", name="Upload and Analyse").is_visible())

    # Upload + processing flow (mock stages, no fake %)
    page.get_by_role("button", name="Upload and Analyse").click()
    page.wait_for_selector("text=Analysing Your Insurance Policy", timeout=10000)
    check("Processing screen shown", page.locator("text=Reading policy document").is_visible() or page.locator("text=Uploading document").is_visible())
    check("Mock processing labelled", "Development mode" in page.content())
    check("No fake percentage shown", "%" not in page.locator("section[aria-labelledby=processing-heading]").inner_text())
    page.screenshot(path=f"{OUT}/02-processing.png", full_page=True)
    page.wait_for_selector("text=View Analysis Results", timeout=30000)
    check("Processing completes -> results link", page.locator("text=View Analysis Results").is_visible())

    # Analysis page
    page.get_by_role("link", name="View Analysis Results").click()
    page.wait_for_selector("text=Your Policy Analysis", timeout=10000)
    page.wait_for_timeout(600)
    check("Overview shows provider", "SampleCare Insurance (fictional)" in page.content())
    check("Overview shows 'Not found' for premium", "Not found in the uploaded document." in page.content())
    check("Pros section present", page.locator("text=What is good about this policy?").is_visible())
    check("Cons section present", page.locator("text=What should you be careful about?").is_visible())
    check("Questions section present", page.locator("text=Questions you should ask before deciding").is_visible())
    check("Sample badge on analysis", "Sample data — development only" in page.content())
    page.screenshot(path=f"{OUT}/03-analysis-desktop.png", full_page=True)

    # Evidence expand
    page.get_by_role("button", name="Show evidence").first.scroll_into_view_if_needed()
    page.get_by_role("button", name="Show evidence").first.click()
    page.wait_for_timeout(300)
    check("Evidence expands with clause + page", "Clause 3.2" in page.content() and "Page 4" in page.content())
    page.screenshot(path=f"{OUT}/04-evidence-expanded.png", full_page=True)

    # Copy buttons exist
    check("Copy question button present", page.get_by_role("button", name="Copy All Questions").is_visible())
    check("Per-question Copy present", page.locator("button:has-text('Copy')").count() >= 5)

    # Assistant (mock)
    page.locator("#assistant-input").scroll_into_view_if_needed()
    page.get_by_role("button", name="Ask", exact=True).first.scroll_into_view_if_needed()
    page.fill("#assistant-input", "What are the waiting periods?")
    page.get_by_role("button", name="Ask", exact=True).click()
    page.wait_for_selector("text=30-day initial waiting period", timeout=10000)
    check("Assistant mock reply with source", "Sample data" in page.content())
    page.screenshot(path=f"{OUT}/05-assistant.png", full_page=True)

    # Report actions: download disabled + explained
    page.get_by_role("heading", name="Report Actions").scroll_into_view_if_needed()
    dl = page.get_by_role("button", name="Download PDF")
    check("Download PDF disabled (backend not connected)", dl.is_disabled())
    check("Download explanation shown", "PDF download becomes available" in page.content())

    # Email modal: validation then confirm -> not-sent notice; Esc closes
    page.get_by_role("button", name="Send via Email").click()
    page.wait_for_selector("[role=dialog][aria-label='Send report by Email']", timeout=5000)
    page.screenshot(path=f"{OUT}/06-email-modal.png")
    page.get_by_role("button", name="Confirm Send").click()
    page.wait_for_timeout(300)
    check("Email invalid recipient blocked", page.get_by_text("Please enter a valid recipient email address.").is_visible())
    page.fill("#email-recipient", "family@example.com")
    page.get_by_role("button", name="Confirm Send").click()
    page.wait_for_timeout(300)
    check("Email confirm shows NOT SENT notice", "nothing was sent" in page.content())
    page.keyboard.press("Escape")
    page.wait_for_timeout(300)
    check("Email modal closes with Escape", page.locator("[role=dialog][aria-label='Send report by Email']").count() == 0)

    # WhatsApp modal
    page.get_by_role("button", name="Send via WhatsApp").click()
    page.wait_for_selector("[role=dialog][aria-label='Send report on WhatsApp']", timeout=5000)
    page.fill("#wa-phone", "9198765")  # missing '+' -> invalid E.164
    page.get_by_role("button", name="Confirm Send").click()
    page.wait_for_timeout(300)
    check("WhatsApp invalid number blocked", page.get_by_text("Please enter the phone number with country code").is_visible())
    page.fill("#wa-phone", "+919876543210")
    page.get_by_role("button", name="Confirm Send").click()
    page.wait_for_timeout(300)
    check("WhatsApp confirm shows NOT SENT notice", "nothing was sent" in page.content())
    page.screenshot(path=f"{OUT}/07-whatsapp-modal-notice.png")
    page.keyboard.press("Escape")
    page.wait_for_timeout(300)

    # Policies page: search/filter/delete flow
    page.goto(BASE + "/policies", wait_until="networkidle")
    page.wait_for_timeout(500)
    check("Policies page loads", page.get_by_role("heading", name="My Policies").is_visible())
    page.fill("#policy-search", "samplecare")
    page.wait_for_timeout(300)
    check("Policies search filters", page.locator("text=sample-health-policy.pdf").is_visible())
    page.fill("#policy-search", "zzz-no-match")
    page.wait_for_timeout(300)
    check("Policies empty state on no match", "No policies found" in page.content())
    page.fill("#policy-search", "")
    page.wait_for_timeout(300)
    page.get_by_role("button", name="Delete sample-health-policy.pdf").click()
    page.wait_for_timeout(200)
    check("Delete requires confirmation", page.get_by_role("button", name="Confirm delete").is_visible())
    page.get_by_role("button", name="Confirm delete").click()
    page.wait_for_timeout(400)
    check("Mock delete removes row + notice", "Removed from this development list" in page.content())
    page.screenshot(path=f"{OUT}/08-policies.png", full_page=True)

    # History page
    page.goto(BASE + "/history", wait_until="networkidle")
    page.wait_for_timeout(500)
    check("History page loads with report status", "Not generated yet" in page.content())
    page.screenshot(path=f"{OUT}/09-history.png", full_page=True)

    # Sidebar navigation desktop
    page.get_by_role("link", name="My Policies").first.click()
    page.wait_for_selector("text=Manage the insurance documents", timeout=8000)
    check("Sidebar navigation to Policies works", "/policies" in page.url)

    # Responsive checks
    for width, label in [(375, "375"), (390, "390"), (768, "768"), (1920, "1920")]:
        pg = browser.new_page(viewport={"width": width, "height": 900})
        pg.goto(BASE + "/", wait_until="networkidle")
        pg.wait_for_timeout(600)
        check(f"No horizontal overflow at {label}px (dashboard)", overflow(pg))
        if label == "375":
            pg.screenshot(path=f"{OUT}/10-dashboard-mobile-375.png", full_page=True)
            # mobile drawer
            pg.get_by_role("button", name="Open navigation menu").click()
            pg.wait_for_timeout(400)
            check("Mobile drawer opens", pg.locator("text=New Analysis").is_visible())
            pg.screenshot(path=f"{OUT}/11-mobile-drawer.png")
            pg.goto(BASE + "/analysis/sample-policy", wait_until="networkidle")
            pg.wait_for_timeout(600)
            check("No horizontal overflow at 375px (analysis)", overflow(pg))
            pg.screenshot(path=f"{OUT}/12-analysis-mobile-375.png", full_page=True)
        pg.close()

    browser.close()

print("\n===== SUMMARY =====")
passed = sum(1 for _, ok, _ in results if ok)
print(f"{passed}/{len(results)} checks passed")
for name, ok, _ in results:
    if not ok:
        print("FAILED:", name)
