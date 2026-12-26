"""Step 3 real-backend integration checks (browser -> Next proxy -> FastAPI -> DB)."""
import uuid
from playwright.sync_api import sync_playwright

BASE = "http://localhost:3000"
OUT = "/home/user/screenshots"
results = []

def check(name, ok, detail=""):
    results.append((name, bool(ok)))
    print(("PASS" if ok else "FAIL"), "-", name, detail)

email = f"e2e-{uuid.uuid4().hex[:8]}@example.com"
password = "e2e-password-123"

with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page(viewport={"width": 1366, "height": 900})

    # 1. Unauthenticated upload is rejected by the real backend (401)
    page.goto(BASE + "/", wait_until="networkidle")
    page.set_input_files("#pdf-file-input", "/tmp/pltest/policy.pdf")
    page.wait_for_timeout(400)
    page.get_by_role("button", name="Upload and Analyse").click()
    page.wait_for_timeout(1500)
    check("Unauthenticated upload blocked (backend 401 -> UI error)",
          "Authentication required" in page.content())

    # 2. Register via real UI
    page.goto(BASE + "/login", wait_until="networkidle")
    page.screenshot(path=f"{OUT}/13-login-real.png", full_page=True)
    page.fill("#auth-email", email)
    page.fill("#auth-password", password)
    page.get_by_role("button", name="Create account and continue").click()
    page.wait_for_selector("text=Understand Your Insurance Policy", timeout=15000)
    page.wait_for_timeout(800)
    check("Register redirects to dashboard", "/login" not in page.url)
    check("Sidebar shows Signed in", "Signed in" in page.content())
    check("No sample-data banner in real mode", "Sample data" not in page.content())
    check("New user: empty recent state", "No analyses yet" in page.content())

    # 3. Real upload + polling to completion
    page.set_input_files("#pdf-file-input", "/tmp/pltest/policy.pdf")
    page.wait_for_timeout(400)
    page.get_by_role("button", name="Upload and Analyse").click()
    page.wait_for_selector("text=Analysing Your Insurance Policy", timeout=10000)
    check("Real processing screen (no mock label)", "Development mode" not in page.content())
    page.wait_for_selector("text=View Analysis Results", timeout=30000)
    check("Real backend polling reaches completion", page.locator("text=View Analysis Results").is_visible())
    page.screenshot(path=f"{OUT}/14-processing-real.png", full_page=True)

    # 4. Analysis page: honest pipeline-pending state, no fabricated content
    page.get_by_role("link", name="View Analysis Results").click()
    page.wait_for_selector("text=Your Policy Analysis", timeout=15000)
    page.wait_for_timeout(800)
    check("Pipeline-pending notice shown", "analysis content not generated yet" in page.content())
    check("Overview honestly Not found", "Not found in the uploaded document." in page.content())
    check("No fabricated pros", "No benefits were found" in page.content())
    check("No sample badge in real mode", "development only" not in page.content())
    page.screenshot(path=f"{OUT}/15-analysis-real-backend.png", full_page=True)

    # 5. Assistant ask -> backend 501 surfaced as error state (no fake answer)
    page.locator("#assistant-input").scroll_into_view_if_needed()
    page.fill("#assistant-input", "What does this policy cover?")
    page.get_by_role("button", name="Ask", exact=True).click()
    page.wait_for_selector("text=could not answer right now", timeout=10000)
    check("Assistant 501 -> clear error state", page.locator("text=could not answer right now").is_visible())

    # 6. Policies + History reflect the real backend record
    page.goto(BASE + "/policies", wait_until="networkidle")
    page.wait_for_selector("text=policy.pdf", timeout=10000)
    check("Real document listed in My Policies", page.locator("text=policy.pdf").is_visible())
    page.screenshot(path=f"{OUT}/16-policies-real.png", full_page=True)

    page.goto(BASE + "/history", wait_until="networkidle")
    page.wait_for_selector("text=policy.pdf", timeout=10000)
    check("Real analysis in History (report not generated)",
          "Not generated yet" in page.content())
    page.screenshot(path=f"{OUT}/17-history-real.png", full_page=True)

    # 7. API-level ownership isolation with a second account
    isolation = page.evaluate("""async ({email, password}) => {
      const reg = await fetch('/api/v1/auth/register', {method:'POST', headers:{'Content-Type':'application/json'},
        body: JSON.stringify({email, password})});
      const {access_token} = await reg.json();
      const mine = await (await fetch('/api/v1/documents', {headers:{Authorization:'Bearer '+access_token}})).json();
      return {status: reg.status, total: mine.total};
    }""", {"email": f"other-{uuid.uuid4().hex[:8]}@example.com", "password": "other-pass-123"})
    check("Second user sees zero of first user's documents",
          isolation["status"] == 201 and isolation["total"] == 0, str(isolation))

    # 8. Duplicate upload rejected by real backend with safe message
    page.goto(BASE + "/", wait_until="networkidle")
    page.wait_for_timeout(500)
    page.set_input_files("#pdf-file-input", "/tmp/pltest/policy.pdf")
    page.wait_for_timeout(400)
    page.get_by_role("button", name="Upload and Analyse").click()
    page.wait_for_timeout(2000)
    check("Duplicate upload rejected in UI", "already been uploaded" in page.content())

    browser.close()

print("\n===== SUMMARY =====")
passed = sum(1 for _, ok in results if ok)
print(f"{passed}/{len(results)} checks passed")
for name, ok in results:
    if not ok:
        print("FAILED:", name)
