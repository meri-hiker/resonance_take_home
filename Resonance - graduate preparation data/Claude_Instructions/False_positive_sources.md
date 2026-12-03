# Sources of false positives in the PY01 checks

## Scope and what “false positive” means here

- A **false positive** is a claim the code flags for a particular denial reason even though that reason does not apply to the actual claim and supporting records. A flag is not by itself a payer denial: another valid reason could still cause the payer to deny the claim.
- I reviewed `PY01_Rule_based.ipynb`, all rows of `claims_to_check.csv`, `claims_history.csv`, `evv_visits.csv` and `authorizations.csv`, plus the two PY01 payer documents. The notebook currently runs its checks on historical claims; it does not yet produce predictions for the new batch.
- **Observed** below means the formatting or other condition is present in these files. **Potential** means the code is vulnerable if such an entry occurs; it does not claim that an example is present or that the claim is actually valid.
- As a cross-check, I ran all seven notebook rules on the deduplicated history. None of the historical rows flagged by these rules has `status = paid`. This is useful evidence, but it does **not** prove that the flagged claims are validly denied: the payer may have denied a claim for a different reason, recorded an error, or relied on information outside these files. In particular, the notebook itself notes that a claim can break several rules while only one denial code is recorded.

## Observed inconsistencies that the current notebook already handles

- **Trailing spaces in claim service codes — handled for the current checks.**
  - **Where:** `claims_to_check.service_code` has 34 entries with trailing spaces; the raw `claims_history.csv` has 176 such rows. There are no trailing service-code spaces in the EVV or authorization files in this export. Counts cover all payers and, for history, include duplicate export rows.
  - **Concrete example:** PY01 claim `C019023` records `T1019 `, while its verified visit `V003713` records `T1019`. Both concern patient `PT0220` on 4 September 2026; the visit runs from 08:05 to 11:33.
  - **Why it matters:** A literal join could miss the visit or authorization, potentially producing a false D01 or D08, or omit some time and produce a false D09. The example does **not** suffer this problem in the current code: both claim and visit service codes are stripped before matching. The visit is 208 minutes, supporting 14 units under the stated rule, equal to the 14 units billed. This observation establishes support for D01/D09 only; it does not establish that the entire claim is payable.
  - **What to retain:** Continue trimming whitespace on both sides of every service-code comparison, including authorization matches and duplicate checks. Do not infer that all other possible formatting variations are handled.

- **Multiple names for the same payer — handled for the three known PY01 forms.**
  - **Where:** Both claim files use `PY01`, `NORTHWIND HP` and `Northwind Health Plan` for Northwind; authorizations use `payer_id = PY01`.
  - **Why it matters:** Treating these labels as different payers could incorrectly classify the authorization as belonging to another payer. The notebook uppercases and trims claim payer names and recognizes all three. For D05 it groups the three known names together as Northwind, rather than requiring the text to be identical.
  - **Limit:** This does not establish that unlisted aliases, internal extra spaces, or variations in `authorizations.payer_id` are handled.

- **Two date formats — handled for the formats observed in claim fields.**
  - **Where:** Both claim files contain ISO dates such as `2026-09-04` and slash dates such as `09/13/2026`; the latter demonstrates month/day/year formatting in this export. For example, `C019032` has `11/06/2026` as its service date. EVV timestamps use `YYYY-MM-DD HH:MM` in the current export.
  - **Why it matters:** Comparing dates as text, or interpreting the slash dates as day/month/year, can select the wrong visit or authorization window and calculate the wrong filing limit. For example, interpreting `11/06/2026` as 11 June instead of 6 November changes the date by months.
  - **Current handling:** The claim-date code uses `pd.to_datetime(..., format="mixed")`; it parses the observed slash dates as month/day/year in this run and normalizes dates for D01, D02, D03, D08 and D09. This is not a guarantee for a future export with genuinely mixed US and UK date conventions. Validate the date convention at ingestion rather than guessing ambiguous values.

- **Identical repeated historical rows — handled on the notebook's current history load.**
  - **Where:** `claims_history.csv` contains 3,862 rows but 3,830 distinct claim IDs: 32 duplicate rows. I checked that the repeated IDs have identical complete rows in this export.
  - **Why it matters:** Counting an identical paid claim twice could reduce an authorization's apparent remaining balance and create a false D02 on a later claim. The initial notebook load drops repeated `claim_id` values, and D02 also deduplicates its input by `claim_id`.
  - **Limit:** If future rows share an ID but differ, silently keeping the first row could discard a correction and misstate the balance. Check whether duplicate-ID rows are identical; investigate conflicting records instead of selecting one arbitrarily.

- **Whitespace in modifiers — observed but not a current PY01 false-positive mechanism.**
  - **Where:** Seven new-batch rows and 87 raw historical rows have leading or trailing spaces in `modifier`, such as ` U1` or `U3 `.
  - **Why it matters:** A future modifier-based rule could incorrectly flag a valid modifier if it compares exact strings. None of the seven PY01 functions reads `modifier`, and the PY01 excerpts reviewed do not specify a modifier rule. Therefore these entries are not shown to cause a false positive in this notebook.
