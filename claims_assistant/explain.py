"""Plain-language meaning and suggested fix for each denial code."""

import pandas as pd

import workflow as wf

MEANINGS = {
    "D01": "No verified EVV visit for the date of service",
    "D02": "Units exceed the authorization's remaining units",
    "D03": "Claim received after the payer's timely filing limit",
    "D04": "Missing or invalid modifier",
    "D05": "Duplicate claim",
    "D06": "Daily unit maximum exceeded",
    "D07": "Prior authorization number missing",
    "D08": "Authorization not valid for this patient, service or date of service",
    "D09": "Billed units exceed the EVV-verified time",
    "D10": "Payer contract-specific denial",
    "D99": "Other, referred for manual review",
}

FIXES = {
    "D01": (
        "Check that the caregiver's visit was recorded and verified for this patient, service and date. "
        "If the visit is only pending or was rejected, get it verified first. "
        "If the visit did not happen, do not bill it."
    ),
    "D02": (
        "The authorization does not have enough units left. Lower the units to what remains, "
        "or ask the payer for a new or extended authorization before billing."
    ),
    "D03": (
        "The filing window has passed. Ask the payer whether a late-filing exception applies. "
        "Submit future claims sooner (30 days from the date of service, 45 days for services from 1 August 2026)."
    ),
    "D05": (
        "An earlier claim already covers this patient, service and date. Do not send it again as a new claim. "
        "If you are correcting the earlier claim, use frequency code 7 and put its ID in original claim ID."
    ),
    "D07": "Add the Northwind prior authorization number for this patient and service.",
    "D08": (
        "The authorization quoted does not cover this patient, service, payer and date of service. "
        "Find the authorization that does and quote that number instead."
    ),
    "D09": (
        "Lower the billed units to what the verified visit time supports. "
        "Units are 15 minutes each, and a leftover 8 minutes or more counts as one more unit."
    ),
}

# What each recommendation means for the person reading it.
RECOMMENDATION_MEANING = {
    "Accept": "No denial rule was triggered. This claim looks ready to send.",
    "Accept (PeerRec Check)": (
        "No rule for this payer was triggered, but a rule that belongs to another payer was. "
        "A peer should check the claim before it is sent."
    ),
    "Accept (AI Check)": (
        "No denial rule was triggered, but the Assistant edited the claim's formatting. "
        "Look over the changes before sending."
    ),
    "Accept (PeerRec Check and AI Check)": (
        "The Assistant edited the formatting and a rule belonging to another payer was triggered. "
        "A peer should check the claim before it is sent."
    ),
    "Reject": "The Assistant expects the payer to deny this claim. Fix the points below before sending.",
}


def _days_text(row):
    service = pd.to_datetime(row["date_of_service"], format="mixed", errors="coerce")
    submitted = pd.to_datetime(row["submitted_date"], format="mixed", errors="coerce")
    if pd.isna(service) or pd.isna(submitted):
        return ""
    days = (submitted - service).days
    limit = 45 if service >= wf.FILING_CHANGE else 30
    return f" It was submitted {days} days after the service and the limit is {limit} days."


def _evv_text(row, evv):
    claim = pd.DataFrame([row])
    prepared = wf._prepared_claims(claim)
    minutes = wf._minutes_for_claims(prepared, evv).iloc[0]
    if pd.isna(minutes) or minutes <= 0:
        return ""
    supported = int(wf._supported_units(pd.Series([minutes])).iloc[0])
    return f" Verified visit time is {int(round(minutes))} minutes, which supports {supported} units. This claim bills {int(row['units'])}."


def findings_for(row, evv):
    """One entry per denial code the rules triggered on this claim."""
    relevant = set(wf.RELEVANT_DENIAL_CODES.get(wf.canonical_payer(row["payer"]), []))
    out = []
    for code in wf.ALL_DENIAL_CODES:
        if int(row.get(code, 0)) != 1:
            continue
        detail = ""
        if code == "D03":
            detail = _days_text(row)
        elif code == "D09":
            detail = _evv_text(row, evv)
        out.append(
            {
                "code": code,
                "meaning": MEANINGS[code],
                "detail": detail.strip(),
                "relevant_to_payer": code in relevant,
                "fix": FIXES.get(code, "Send this claim to a colleague for manual review."),
            }
        )
    return out
