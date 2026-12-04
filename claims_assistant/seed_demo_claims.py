"""Load a few already-checked claims into the app so "Claims checked" has content to show.

The claims come from claim_processing_results.csv, the output of
Claim_processing_workflow.ipynb, so every recommendation, flag and cleaning
note is the notebook's own. For each agency this adds up to two rejected claims
(different denial codes where possible), two claims the Assistant cleaned
(Accept (AI Check)) and two clean accepts.

Run from the project root (safe to repeat, existing claim ids are skipped):

    .resonance_venv/bin/python claims_assistant/seed_demo_claims.py
"""

import pandas as pd

import data
import explain
import store
import workflow as wf
from app import plain, plain_row

PER_GROUP = 2


def pick(rows, n):
    """First n rows, preferring a different first denial code on each."""
    chosen, seen = [], set()
    for _, row in rows.iterrows():
        code = next((c for c in wf.ALL_DENIAL_CODES if row[c] == 1), None)
        if code in seen:
            continue
        seen.add(code)
        chosen.append(row)
        if len(chosen) == n:
            return chosen
    for _, row in rows.iterrows():
        if len(chosen) == n:
            break
        if not any(row["claim_id"] == c["claim_id"] for c in chosen):
            chosen.append(row)
    return chosen


def main():
    results = pd.read_csv(wf.DATA_DIR / "claim_processing_results.csv").sort_values("claim_id", ascending=False)
    # The claim as originally entered, before the Assistant cleaned it.
    raw = data.claims_history().drop_duplicates("claim_id").set_index("claim_id")[wf.CLAIM_COLUMNS[1:]]
    existing = {c["claim_id"] for c in store.claims()}
    evv = data.evv_visits()
    added = 0

    for agency, rows in results.groupby("agency_id"):
        groups = [
            rows[rows["recommendation"] == "Reject"],
            rows[rows["recommendation"] == "Accept (AI Check)"],
            rows[rows["recommendation"] == "Accept"],
        ]
        for group in groups:
            for row in pick(group, PER_GROUP):
                claim_id = row["claim_id"]
                if claim_id in existing:
                    continue
                entered = {"claim_id": claim_id, **{k: plain(v) for k, v in raw.loc[claim_id].items()}}
                payload = {
                    "agency_id": agency,
                    "submitted": entered,
                    "row": plain_row(row),
                    "recommendation": row["recommendation"],
                    "meaning": explain.RECOMMENDATION_MEANING.get(row["recommendation"], ""),
                    "findings": explain.findings_for(row, evv),
                }
                store.save_claim(claim_id, agency, None, row["recommendation"], payload)
                added += 1
    print(f"Added {added} claims from claim_processing_results.csv.")


if __name__ == "__main__":
    main()
