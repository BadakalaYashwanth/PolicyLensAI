# Finding Feedback (Step 7 §12)

## UX

Every real-backend Pro/Con card shows five feedback buttons:
**Helpful · Unclear · Evidence mismatch · Incorrect · Missing info**.
Clicking submits once and shows "Thanks — feedback recorded." (buttons
then disable). Mock mode hides the row (nothing is stored).

## API

- `POST /analyses/{id}/findings/{finding_id}/feedback`
  `{feedback_type, comment?}` → 201. Types are enum-validated server-side
  (`helpful|unclear|evidence_mismatch|incorrect_explanation|
  missing_information`); comment ≤1000 chars; whitespace-only ⇒ null.
- `GET /analyses/{id}/findings/{finding_id}/feedback` — owner's list.
- Ownership: analysis owner only (others 404). Finding must belong to
  the analysis (404 otherwise).

## Storage

Migration `c8d9e0f1a2b3`: `finding_feedback(id, analysis_id, finding_id,
user_id, feedback_type, comment, created_at)` with FKs to analyses,
analysis_findings, users and indexes. Feedback is **never** auto-fed
into training; it is data for human review / future annotation batches.
No feedback content is exposed to other users.
