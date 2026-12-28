# Design notes

## Flow
CSV files -> checks and cleaning in memory -> pseudonyms and date shift -> DuckDB -> count-only API

## Cleaning rules
- Dates: first 10 characters, as written. No timezone conversion. Impossible dates and dates before birth are rejected.
- Exact duplicate rows are removed (1,249 lab rows).
- Blank STOP means still active and is kept. A STOP before START is blanked (70 rows).
- Unknown patients, blank codes, blank values and rows with the wrong number of fields are rejected.
- Drug names are reduced to the generic ingredient. Combination drugs give one row per ingredient.
- One unit per test. Known conversions are applied, the same unit written two ways is unified, anything else is rejected.
- Text results are kept only when 10 or more patients share the same answer.

## Privacy
- Only listed columns are read into the store. Names, addresses, SSN, encounter IDs and
  diagnosis or lab descriptions never get in.
- Patient IDs become keyed hashes (HMAC), stable across runs with the same key.
- One date shift per patient, chosen so the 18th birthday moves by exactly the same amount.
- Counts under 10 are refused, and so are counts that leave fewer than 10 patients outside the group.
- My own addition: a leak check that searches the stored text for raw IDs, names and addresses,
  and deletes the output if it finds one. The idea: treat privacy like a test. It is a safety net, not proof.

## Several queries that together reveal one person
Two allowed counts can differ by one (for example 40 and 41), which points to one patient.
I would: log queries per user, refuse a query whose patient set differs from an earlier one by
fewer than 10, limit the number of queries, and add small random noise if exact counts are not needed.
This is not coded.

## Limits and what I left out
- Shifted dates and gender can still help someone who already knows a lot about a patient.
- Unit fixes are a small hand-written table; a new data set may need more entries.
- Drug names come from text rules, not an RxNorm lookup. A few brand-only packs (for example Yaz) keep the brand name.
- Drug names come from the source text, so unexpected text there could be stored.
- Narrow lab thresholds can isolate one patient, like the query pairs above.
- No login or user interface.
- The same design would suit school records: student in place of patient.

## AI log
- Used AI (Claude) to write the code, tests and the first draft of this page.
- What it got wrong:
  1. The first date shift range was too short and crashed on some birth dates.
  2. The first unit rule threw away 14,680 rows, mostly valid kidney function results.
  3. It first dropped all text results, including common ones like smoking status.
- A second AI review found free text being stored, a risky globulin unit rule and a crash on
  uneven CSV rows. All three were fixed and tested.
- What was changed: wider shift range with a fallback, a unified unit table, and the 10-patient rule for text.
## My own changes and rejections
- Kept the brief's research question (metformin, type 2 diabetes, HbA1c). Outside AI advice
  suggested a readmission or length-of-stay question, but that is not what was asked.
- Kept the refusal limit at under 10, not the suggested under 5. The brief requires 10,
  and a lower limit would expose smaller groups.
- Did not add age bands or short ZIP codes. ZIP is not stored at all, and the question
  needs dates to work out age 18+ and "after the first metformin date".
- Edge cases checked: HbA1c on the same day as first metformin is not counted, mmol/mol is
  converted, wrong units, impossible dates and unknown patients are rejected, and a query
  for one patient is refused.
