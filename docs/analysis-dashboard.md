# Analysis Dashboard (Step 7 §10–11)

The Step 2 analysis page (`/analysis/[id]`) is the main dashboard; Step 7
wires it to real Step 6+7 data instead of rebuilding it.

## Page composition (existing components reused)

- **PolicyOverview** — insurer, policy name/type, sum insured, premium,
  period, waiting periods, co-payment, important conditions from Step 4
  fields; missing values render "Not found in the uploaded document."
  (never 0/guessed). Analysis date/status shown via the page header area.
- **ProsSection / ConsSection** — FindingCards with title, category,
  explanation, why-it-matters/potential-impact, evidence status badge,
  page badge, **priority badge**, validation chip (partial/conflicting/
  review visually distinct), evidence excerpt toggle, feedback row.
- **QuestionsSection** — questions with why-ask, related condition,
  page, priority badges, per-question Copy + Copy All (with clipboard
  fallback message).
- Disclaimer footer: the app does not replace insurer/advisor advice.

## Evidence navigation (§11 fallback path, implemented)

Private storage means the raw PDF is never served to the browser.
Clicking "Show evidence" displays the exact supporting clause; the
"Open this page in the document" button deep-links to the extraction
review (`/documents/{id}/extraction?page=N`), which preselects that page
tab showing the original extracted text for the page. Exact text +
page navigation is the §11-sanctioned fallback when in-PDF highlighting
isn't reliable.

## States

Loading (spinner), error (retry), empty sections with honest copy,
pipeline-pending notice while extraction/hybrid run, mock/sample-data
notice in development mode. Mobile layout inherits the Step 2 responsive
design (verified in E2E at desktop; components use existing classes).

## Multilingual readiness (§13)

UI strings live in components (English now); finding schemas are
language-independent (values/excerpts/pages unchanged by language);
Step 14 can localize labels and explanation generation without schema
changes. No translation engine was built in Step 7.
