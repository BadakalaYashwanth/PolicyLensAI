"""Step 13 browser E2E: WhatsApp report flow (preview → confirm → send).

No Meta credentials exist in this environment, so the send step must
fail honestly with provider_not_configured — the UI must show that
failure (never fake success), and delivery history must record it.
"""
import uuid

from playwright.sync_api import sync_playwright

BASE = "http://localhost:3000"
OUT = "/home/user/screenshots"
results = []


def check(name, ok, detail=""):
    results.append((name, bool(ok)))
    print(("PASS" if ok else "FAIL"), "-", name, detail, flush=True)


email = f"e2e13-{uuid.uuid4().hex[:8]}@example.com"

with sync_playwright() as p:
    browser = p.chromium.launch()
    context = browser.new_context(viewport={"width": 1366, "height": 900})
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
    page.locator("text=Your Policy Analysis").first.wait_for(timeout=30000)
    page.wait_for_timeout(1500)

    page.get_by_role("button", name="Generate full report").click()
    page.wait_for_function(
        """() => {
            const h = [...document.querySelectorAll('h2')].find(e => e.innerText.includes('Report'));
            const card = h ? h.closest('section') : null;
            return card && card.innerText.includes('Full report · v1') && card.innerText.includes('Ready');
        }""",
        timeout=90000,
    )

    # Open the WhatsApp flow from the ready report row.
    page.get_by_role("button", name="WhatsApp full report version 1").click()
    page.wait_for_selector("#wa-phone", timeout=15000)
    page.wait_for_timeout(600)
    page.screenshot(path=f"{OUT}/49-whatsapp-form.png")

    # Invalid number → clear validation error, nothing sent.
    page.fill("#wa-phone", "12345")
    page.get_by_role("button", name="Preview message").click()
    page.wait_for_selector("text=complete international phone number", timeout=10000)
    check("Invalid phone shows validation error", True)
    page.screenshot(path=f"{OUT}/50-whatsapp-invalid-phone.png")

    # Valid international number → preview.
    page.fill("#wa-phone", "+91 98765 43210")
    page.fill("#wa-message", "Sharing your policy analysis report.")
    page.get_by_role("button", name="Preview message").click()
    page.wait_for_selector("text=WhatsApp preview", timeout=20000)
    page.wait_for_timeout(600)
    modal_text = page.locator("body").inner_text()
    check("Preview shows normalized recipient", "+919876543210" in modal_text)
    check("Preview shows report id", "Report ID:" in modal_text)
    check("Preview shows attachment", "Attachment:" in modal_text and ".pdf" in modal_text)
    check("Preview shows messaging restriction note", "24-hour" in modal_text)
    check("Preview shows expiry/single-use note", "used once" in modal_text)
    page.screenshot(path=f"{OUT}/51-whatsapp-preview.png")

    # Confirm & send: no provider configured → honest failure state.
    page.get_by_role("button", name="Confirm & send via WhatsApp").click()
    page.wait_for_selector("text=Start again", timeout=60000)
    page.wait_for_timeout(800)
    body = page.locator("body").inner_text()
    check("Failure state shown (not fake success)", "Nothing was delivered" in body)
    check("Provider-not-configured reason visible", "not configured" in body)
    page.screenshot(path=f"{OUT}/52-whatsapp-failed.png")

    # Delivery history records the failed attempt; retry prefills.
    page.wait_for_selector("text=Delivery history for this report", timeout=15000)
    hist = page.locator("body").inner_text()
    check("History shows Failed row", "Failed" in hist)
    check("History shows provider_not_configured", "provider_not_configured" in hist)
    check("Retry available for failed delivery",
          page.get_by_role("button", name="Retry").count() >= 1)

    page.get_by_role("button", name="Retry").first.click()
    page.wait_for_selector("#wa-phone", timeout=10000)
    recipient_val = page.input_value("#wa-phone")
    check("Retry prefills phone", recipient_val == "+919876543210", recipient_val)
    page.screenshot(path=f"{OUT}/53-whatsapp-retry-form.png")

    browser.close()

passed = sum(1 for _, ok in results if ok)
print(f"\n{passed}/{len(results)} checks passed")
