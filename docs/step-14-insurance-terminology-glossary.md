# Step 14 — Insurance terminology glossary

The glossary (`GLOSSARY` in `backend/app/services/translation_service.py`)
holds **33 insurance terms**, each translated into all 9 non-English
languages. It is the single source used by deterministic templates, UI
strings, and delivery framing, so a term is spelled consistently everywhere.

## Terms

| # | English term |
|---|--------------|
| 1 | policy |
| 2 | insurance |
| 3 | coverage |
| 4 | exclusion |
| 5 | waiting period |
| 6 | co-payment |
| 7 | deductible |
| 8 | sum insured |
| 9 | premium |
| 10 | room rent limit |
| 11 | sub-limit |
| 12 | claim |
| 13 | hospitalisation |
| 14 | pre-existing disease |
| 15 | maternity |
| 16 | daycare treatment |
| 17 | cashless |
| 18 | network hospital |
| 19 | policyholder |
| 20 | insurer |
| 21 | renewal |
| 22 | ambulance |
| 23 | dental treatment |
| 24 | cancer |
| 25 | surgery |
| 26 | intensive care |
| 27 | claim deadline |
| 28 | proportionate deduction |
| 29 | age condition |
| 30 | per day |
| 31 | per claim |
| 32 | claim condition |
| 33 | per policy year |

Example (co-payment statement, all languages from the same glossary):

- Telugu: పాలసీ 20% కో-పేమెంట్‌ను పేర్కొంది.
- Hindi: पॉलिसी 20% सह-भुगतान बताती है।

## Rules

- **Completeness is enforced by test**: every term must have a non-empty
  entry for all 10 languages, and every `STRINGS` key likewise
  (`tests/test_step14.py`). A missing translation fails CI instead of
  silently leaking English.
- **Numbers are never part of glossary entries.** Amounts, percentages, and
  durations are interpolated from the source values and then protected by
  `validate_translation`.
- **Terms keep policy meaning, not literal word-for-word calques**, where a
  standard Indian-insurance usage exists (e.g. waiting period, sum insured).
  Native-speaker review is still outstanding — see
  `docs/step-14-translation-evaluation.md` — so these entries should be
  treated as consistent working translations, not certified legal wording.
- The reference language for legal meaning remains the English policy text;
  the glossary only affects how app-generated explanations are phrased.
