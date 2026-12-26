# Questions to Ask Generation (Step 7 §5)

Questions are generated **only from real Step 6 findings** — no generic
templates detached from the document, nothing based on invented
conditions. Each stored question carries `related_finding_id`,
`related_condition`, page reference, priority and validation status in
`extra`, and duplicate question texts are suppressed.

## Generators

| Source finding | Question shape | Priority |
|---|---|---|
| Missing sum insured | "What is the sum insured…, and where is it stated?" | high |
| Missing waiting period | "Is there a waiting period (initial/PED/disease-specific)?" | high |
| Missing copay/deductible/premium | confirm whether/how it applies | medium |
| Missing schedule | request complete schedule | high |
| Co-payment (verified) | "Does the 20% co-payment apply to every claim or only specific treatments?" (age-condition variant when stated) | high |
| Deductible, frequency unstated | "per claim, per hospitalization, or per year?" | high |
| Waiting period | which treatments; accident/other exemptions? | high |
| Exclusion | any exceptions elsewhere (accidents/emergencies)? | medium |
| Room rent | proportionate reduction or room-only cap? | medium |
| Sub-limit | conditions; shared with overall sum insured? | medium |
| Claim condition | exactly what must be submitted, by when? | medium |
| Conflicting finding | "Two parts appear to conflict… which applies — confirm in writing?" | high |
| Partially supported / requires_review | confirm exact meaning of the clause (page cited) | medium |

Questions are **not** generated when the clause already answers the scope
(e.g. deductible frequency stated ⇒ no frequency question), avoiding
noise. Question text interpolates only verbatim extracted values.

## UI

QuestionsSection (Step 2 component, extended): numbered list with
priority badges, "why ask", related condition + page, per-question Copy
and Copy-All (clipboard with honest fallback message). Verified vs
clarification-needed items are visually separated by the conflicting /
review chips.
