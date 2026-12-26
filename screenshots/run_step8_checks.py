"""Step 8 browser E2E: policy assistant (RAG-grounded chat)."""
import uuid

from playwright.sync_api import sync_playwright

BASE = "http://localhost:3000"
OUT = "/home/user/screenshots"
results = []


def check(name, ok, detail=""):
    results.append((name, bool(ok)))
    print(("PASS" if ok else "FAIL"), "-", name, detail)


# Fixture /tmp/pltest/step8-policy.pdf is pre-generated with the backend venv
# (PyMuPDF): rich synthetic policy with waiting/co-payment/deductible/
# room-rent/exclusion/claim clauses across 2 pages.
email = f"e2e8-{uuid.uuid4().hex[:8]}@example.com"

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
    page.wait_for_selector("text=View Analysis Results", timeout=90000)
    page.get_by_role("link", name="View Analysis Results").click()
    page.wait_for_selector("text=Your Policy Analysis", timeout=15000)
    page.wait_for_selector("text=What is good about this policy?", timeout=30000)

    card = page.locator(".assistant-card")
    card.scroll_into_view_if_needed()
    page.wait_for_selector("text=Have a question about this policy?", timeout=20000)
    # Conversation initializes (create or load) — wait until chips/input ready
    page.wait_for_selector("#assistant-input", timeout=20000)
    page.wait_for_timeout(1500)
    text = card.inner_text()
    check("Assistant section present", "Have a question about this policy?" in text)
    check("Backend policy-specific suggestions", "co-payment percentage" in text)
    check("Real backend (no mock notice)", "Development mode" not in text)
    check("Assistant disclaimer", "not insurance advice" in text)

    def ask(question, expect_substr, timeout=30000):
        page.fill("#assistant-input", question)
        page.get_by_role("button", name="Ask").click()
        page.wait_for_function(
            """([sel, needle]) => {
                const el = document.querySelector(sel);
                return el && el.innerText.includes(needle);
            }""",
            arg=[".assistant-card", expect_substr],
            timeout=timeout,
        )
        page.wait_for_timeout(600)

    ask("What is the waiting period?", "30 days")
    text = card.inner_text()
    check("Waiting period answer (30 days)", "30 days" in text)
    check("Pre-existing waiting period (24 months)", "24 months" in text)
    check("Evidence status badge", "Explicitly stated in policy" in text)
    check("Evidence excerpt shown", "waiting period is 30 days" in text)
    check("Evidence page link shown", "Page 1" in text)
    card.scroll_into_view_if_needed()
    page.screenshot(path=f"{OUT}/34-assistant-answered.png", full_page=True)

    # Follow-up relying on conversation context
    ask("How long is that?", "waiting period of 30 days")
    text = card.inner_text()
    check("Follow-up uses conversation context", "waiting period of 30 days" in text.lower())

    # Suggestion chip (backend-driven) for co-payment
    page.get_by_role("button", name="What is the co-payment percentage?").click()
    page.wait_for_function(
        """() => {
            const el = document.querySelector('.assistant-card');
            return el && el.innerText.includes('20%');
        }""",
        timeout=30000,
    )
    page.wait_for_timeout(600)
    text = card.inner_text()
    check("Co-payment chip answer (20%)", "20%" in text)
    page.screenshot(path=f"{OUT}/35-assistant-evidence.png", full_page=True)

    # Missing information stays honest
    ask("Does this policy cover dental implantation?", "could not find sufficient information")
    text = card.inner_text()
    check("Missing-info honest answer", "could not find sufficient information" in text.lower())
    check("Not-found status badge", "Not found in document" in text)

    # Conversation persists across reload within the analysis
    page.reload(wait_until="networkidle")
    page.wait_for_selector("text=Have a question about this policy?", timeout=20000)
    card.scroll_into_view_if_needed()
    page.wait_for_function(
        """() => {
            const el = document.querySelector('.assistant-card');
            return el && el.innerText.includes('dental implantation');
        }""",
        timeout=30000,
    )
    page.wait_for_timeout(600)
    text = card.inner_text()
    check("Conversation history persists after reload", "dental implantation" in text)
    page.screenshot(path=f"{OUT}/36-assistant-persisted.png", full_page=True)

    # Clear conversation removes persisted history (UI state)
    page.get_by_role("button", name="Clear conversation").click()
    page.wait_for_function(
        """() => {
            const el = document.querySelector('.assistant-card');
            return el && el.innerText.includes('No questions yet');
        }""",
        timeout=20000,
    )
    check("Clear conversation resets chat", "No questions yet" in card.inner_text())

    passed = sum(1 for _, ok in results if ok)
    print(f"\n{passed}/{len(results)} checks passed")
    browser.close()
