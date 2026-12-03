# Prompt: Check claim data for sources of false positives

You are reviewing data used by a rule-based health-insurance claims checker. Your task is to inspect the supplied data for the data-entry and formatting issues described below, explain which records are affected, and prepare clearly documented, safe formatting corrections where appropriate.

A **false positive** occurs when a check flags a claim for a denial reason that does not actually apply. A formatting discrepancy can make two records that refer to the same thing appear different, but a discrepancy alone does not prove that a claim is payable or that a denial is wrong. The current PY01 notebook already handles several of the inconsistencies below; distinguish an issue found in the data from an issue that the current code fails to handle.

## Inputs and scope

Inspect the following files when available:

- `Data/claims_to_check.csv`: claims to be assessed.
- `Data/claims_history.csv`: historical claims and payer outcomes.
- `Data/evv_visits.csv`: electronic visit verification records.
- `Data/authorizations.csv`: authorizations and their approved units.
- `PY01_Rule_based.ipynb`: the current PY01 checking logic.
- `Claude_Instructions/False_positive_sources.md`: the source of the issues in this prompt. Read its current contents before starting and use this prompt alongside it.

The checks in the notebook apply to **PY01 / Northwind**. Profile the supplied data across payers when useful, but identify which affected records are PY01. Do not assume a rule for another payer is the same as a PY01 rule. If an input is missing or cannot be read, say which checks you could not complete; do not invent results.

## General instructions

1. Examine the actual values in the files, including leading and trailing whitespace that may not be obvious when displayed. Retain the original raw values for comparison.
2. Check both sides of a relationship, not just the claim. Use `claim_id`, `visit_id` and `auth_id` as appropriate to identify records. The relevant relationships are:
   - Claims to EVV: `patient_id`, `service_code` and the claim's `date_of_service` compared with the date of the visit's `clock_in`. There may be multiple visits for a claim.
   - Claims to authorizations: `auth_id`, followed by checks of patient, service, payer and authorization dates.
   - Claims to earlier submissions: payer, patient, service and service date; the notebook uses submission dates and frequency codes to assess duplicates.
   - Paid historical claims to authorization balances: `auth_id`, with historical `units` used to calculate consumption.
3. Examine the actual notebook logic before saying that an issue causes a false positive. Identify the relevant function, columns and denial code where possible. A value may be inconsistent but already handled by the code.
4. Report **observed issues**, **issues already handled**, and **uncertain cases needing review** separately. Do not present an illustrative example or a hypothetical issue as a real error.
5. Do not alter substantive claim facts, infer a correct value from a plausible match, or invent missing visits, authorizations, units, dates or statuses. When identity, date meaning or the correct record is uncertain, flag it for human review.
6. Preserve the raw source files. If asked to produce cleaned data, create separate working copies and an audit log. Do not overwrite or silently discard information.

## Checks to perform

### 1. Service-code whitespace

- Check `service_code` in both claims files, EVV visits and authorizations for leading or trailing whitespace, including tabs or other whitespace characters.
- Count affected rows by file and payer where the payer can be determined; provide affected record identifiers and show original and trimmed values in a way that makes whitespace visible, for example using quotes or a character count.
- For affected PY01 claims, check whether the trimmed code matches supporting EVV and authorization records. Use patient, date and authorization identifiers as applicable; do not treat a code match alone as proof the records belong together.
- Explain the potential consequences of an exact, untrimmed comparison: a supporting visit might be missed for D01, verified time could be undercounted for D09, or a matching authorization could be missed for D08. Check the notebook first: its current service comparisons strip leading and trailing whitespace. Report whether that protection covers the specific case rather than automatically labeling it a false positive.
- If preparing cleaned data, trim leading and trailing service-code whitespace consistently on each relevant table, preserving the original value and logging the change. Do not silently correct a different code or assume other variations are equivalent.

### 2. Payer-name variants

- Inspect `payer` in both claims files and `payer_id` in authorizations. Identify distinct raw values, counts and whitespace or capitalization differences.
- The supplied source identifies `PY01`, `NORTHWIND HP` and `Northwind Health Plan` as Northwind claim-payer names and `PY01` as the authorization payer ID. Check whether the current data uses these forms and whether the notebook recognizes them after trimming and uppercasing.
- Identify records where the same confirmed payer is represented differently across sources and where an exact-text match could misclassify the payer. For PY01, explain whether the notebook already handles the case for authorization or duplicate checks.
- Where a normalized comparison field is requested, map only confirmed Northwind aliases to a common identifier such as `PY01`; preserve the original payer label. Flag unknown or ambiguous aliases for review rather than assigning them to a payer based on similarity.

### 3. Date formats and interpretation

- Inspect `date_of_service` and `submitted_date` in both claims files, `clock_in` and `clock_out` in EVV, and `start_date` and `end_date` in authorizations. Summarize the formats actually present and list missing, invalid or unparseable values.
- The source describes ISO dates and slash dates in the claim files, with evidence that the observed slash format is month/day/year. Confirm the date convention for the input being checked. For an ambiguous value such as `11/06/2026`, do not assume a convention if the source convention cannot be established.
- Check the notebook's date parsing and date-only normalization against the observed formats. Explain whether inconsistent formatting could affect visit matching, authorization dates, duplicate comparisons or timely-filing calculations, and whether the current code already handles it.
- If making a cleaned working copy, convert dates to a consistent representation only when their interpretation is supported. Keep original values and record the conversion. Put ambiguous and unparseable dates into a review list; do not guess. Preserve timestamp information for EVV durations.

### 4. Repeated historical claim rows

- Group `claims_history.csv` by `claim_id`. Report the number of repeated IDs and distinguish fully identical rows from rows with the same ID but conflicting values. Show the affected claim IDs and, for conflicts, the fields and values that differ.
- Explain how counting an identical paid claim more than once could overstate used authorization units and create a false D02. Check whether the notebook already deduplicates the input before calculating balances.
- For an authorized cleaned working copy, identical copies may be represented once for the calculation; record the ID, number of copies and treatment in the audit log. Keep the original data intact. Do not automatically discard a conflicting same-ID row: flag it for review because it may contain a correction or other material difference.

### 5. Modifier whitespace

- Inspect `modifier` in both claims files for leading and trailing whitespace. Count affected rows and show their identifiers and raw and trimmed values. Treat genuinely missing modifiers as missing, not as the text `nan` or an automatically invalid value.
- Check the PY01 notebook to determine whether any current PY01 function reads this field. Explain that whitespace could affect a future modifier-based comparison, but do not call it a current PY01 false-positive source unless the actual code supports that conclusion.
- If preparing a cleaned copy, trim whitespace without changing the modifier's substantive value; preserve the original and log the change.

### 6. Fixing the payer name

A payer can be written several ways for the same plan. An exact-text comparison treats each spelling as a different payer, so a claim can be sorted to the wrong payer or fail to match its authorization or an earlier submission. Fixing the name means rewriting the `payer` value on the claim to one standard identifier.

**How to fix it**

1. Read the raw `payer` value. Remove leading and trailing whitespace, then compare it in upper case. Do not change the stored text until the comparison identifies the payer.
2. Use only the confirmed list below. Each row is a known spelling and the identifier to store.

   | Spelling after trimming and uppercasing | Store |
   |---|---|
   | `PY01` | `PY01` |
   | `NORTHWIND HP` | `PY01` |
   | `NORTHWIND HEALTH PLAN` | `PY01` |

3. Set `clean_needed` to 1 when the stored `payer` is not exactly `PY01` but matches a row in the table. A value with leading or trailing whitespace around `PY01` also counts.
4. When cleaning, return the identifier from the table as the new `payer`. Change nothing else on the claim. Do not use the payer name to change the patient, authorization, units, dates or service code.
5. Write one sentence for the change, for example `Rewrote the payer label Northwind Health Plan as PY01.` The sentence ends with a full stop and names the original label.

**What not to do**

- Do not map a value to a payer because it looks similar. `PY02`, `PY03`, `HARBOR MEDICAID`, `SUMMIT CARE` and any spelling not in the table keep their stored text. They are not cleaned, and they do not set `clean_needed`.
- Do not treat a missing payer as an alias. Leave it missing.
- Do not guess a typo. A value such as `NORTHWND HP` is not in the table, so leave it unchanged and do not mark it as cleaned.
- A payer that already reads exactly `PY01` is clean.

Fixing the name removes a source of false positives from D05 and from any check that selects Northwind claims by payer text. It does not show that a claim is payable.

## Results to return

Provide a clear report with:

1. **Coverage:** which files were checked, which could not be checked, and the total rows inspected in each.
2. **Findings by issue:** counts by file, PY01 counts where identifiable, affected record IDs, column names, and representative raw and normalized values. Identify whether the current notebook handles each observed issue.
3. **Claim-level evidence:** for each potentially affected PY01 claim, show the claim ID, relevant linked record ID or IDs, the exact mismatch, the denial check that could be affected, and whether a false positive is demonstrated, merely possible, or not caused by the current code. If there are many records, provide a complete machine-readable list and a concise summary.
4. **Review queue:** ambiguous dates, conflicting duplicate IDs, unknown payer aliases and other cases from these checks that cannot be resolved with the supplied evidence. Explain what evidence would resolve each case.
5. **Cleaning audit, if cleaned copies are requested:** source file, record identifier, column, original value, cleaned value, reason and whether the change was applied or deferred. Include output filenames and counts of changed rows. Do not claim that data was cleaned unless a change was actually made.

A historical claim's `status` and `denial_code` are useful evidence, but a different recorded denial code does not by itself prove the rule's flag is wrong: a claim may fail more than one check and the payer may report only one code. Avoid describing any claim as certainly payable solely because a formatting issue was corrected.
