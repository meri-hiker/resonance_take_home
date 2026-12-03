"""Claim processing workflow.

This is the code from Claim_processing_workflow.ipynb, moved into a module so the
web app can call it. The logic is unchanged apart from the three marked edits:
the API key and Clean_data.md are located relative to the project, and the
notebook's inline run is removed.
"""
import json
import re
from pathlib import Path

import os

import pandas as pd

# Edit 1: the data folder and the API key are found relative to the project
# instead of the notebook's working directory.
DATA_DIR = Path(__file__).resolve().parent.parent / "Resonance - graduate preparation data"


def _load_api_key():
    """Read the key from ANTHROPIC_API_KEY, else from API_Key.txt in the data folder."""
    key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
    key_file = DATA_DIR / "API_Key.txt"
    if not key and key_file.exists():
        key = key_file.read_text().strip()
    return key


ANTHROPIC_API_KEY = _load_api_key()

CLAUDE_MODEL = "claude-opus-4-6"
CLAIM_BATCH_SIZE = 20

ALL_DENIAL_CODES = [
    "D01",
    "D02",
    "D03",
    "D04",
    "D05",
    "D06",
    "D07",
    "D08",
    "D09",
    "D10",
    "D99",
]

# One list per payer. PY02 and PY03 are empty until those rule sets are added.
RELEVANT_DENIAL_CODES = {
    "PY01": ["D01", "D02", "D03", "D05", "D07", "D08", "D09"],
    "PY02": [],
    "PY03": [],
}

NORTHWIND_PAYER_NAMES = {"PY01", "NORTHWIND HP", "NORTHWIND HEALTH PLAN"}
EVV_SERVICE_CODES = {"T1019", "T1005", "S5125"}
FILING_CHANGE = pd.Timestamp("2026-08-01")

CLAIM_COLUMNS = [
    "claim_id",
    "agency_id",
    "payer",
    "patient_id",
    "service_code",
    "date_of_service",
    "submitted_date",
    "units",
    "auth_id",
    "modifier",
    "frequency_code",
    "original_claim_id",
    "billed_amount",
]
EVV_COLUMNS = [
    "visit_id",
    "caregiver_id",
    "patient_id",
    "service_code",
    "clock_in",
    "clock_out",
    "verification_status",
]
AUTHORIZATION_COLUMNS = [
    "auth_id",
    "patient_id",
    "payer_id",
    "service_code",
    "start_date",
    "end_date",
    "units_authorized",
]

CLEAN_CHECK_PROMPT = """
Check each claim for the formatting issues below. A formatting difference can make a later exact-text comparison miss a visit or an authorization. Do not decide whether the claim should be paid, and do not invent a patient, visit, authorization, unit count, date or status.

Set clean_needed to 1 when the claim row itself has at least one of these:
1. service_code has leading or trailing whitespace. A different code is not a whitespace problem.
2. payer needs its name fixed (section 6 of the source document): after trimming and uppercasing it is PY01, NORTHWIND HP or NORTHWIND HEALTH PLAN, and the stored text is not exactly PY01. Any other payer text, including a near match, does not count.
3. date_of_service or submitted_date is a parseable slash date. In this project a slash date is month/day/year. An ISO date (YYYY-MM-DD) is already clean. An unparseable date is not something to guess.
4. modifier has leading or trailing whitespace. A missing modifier is missing. Do not treat the text "nan" as a modifier that needs cleaning.

Set clean_needed to 0 when none of those are present. Do not flag a claim because an EVV service code differs, because a historical file has repeated rows, or because two different service codes look similar.

Use the repr fields to see whitespace. Return JSON only, with this shape:
{"claims": [{"claim_id": "C000001", "clean_needed": 1, "issues": ["service_code has trailing whitespace"]}]}
Include every claim_id once. issues is an empty list when clean_needed is 0.
""".strip()

CLEAN_APPLY_PROMPT = """
Apply only the safe formatting corrections below. Do not change patient, caregiver, claim, visit or authorization identifiers, units, billed amount, frequency, dates that do not parse, or a service code that differs by more than whitespace.

Allowed changes:
- Trim leading and trailing whitespace on service_code.
- Trim leading and trailing whitespace on modifier. Leave a missing modifier missing.
- Fix the payer name as described in section 6 of the source document. If the trimmed, uppercased payer is PY01, NORTHWIND HP or NORTHWIND HEALTH PLAN, store PY01. Leave every other payer value as it is.
- Rewrite a parseable date_of_service or submitted_date to YYYY-MM-DD. Read a slash date as month/day/year.

Return JSON only:
{"claims": [{"claim_id": "C000001", "fields": {"service_code": "T1019"}, "sentences": ["Trimmed the trailing space on the service code."]}]}
Include a claim only when you are changing it. fields contains only changed columns. sentences has one sentence per change, and each sentence ends with a full stop.
""".strip()


def as_frame(data, name, required_columns):
    """Accept a DataFrame or a CSV path and check the required columns."""
    if data is None:
        raise ValueError(f"Paste the {name} into the input cell before running the workflow.")
    if isinstance(data, str):
        frame = pd.read_csv(data)
    else:
        frame = pd.DataFrame(data).copy()
    missing = [column for column in required_columns if column not in frame.columns]
    if missing:
        raise ValueError(f"{name} is missing columns: {missing}")
    return frame


def canonical_payer(payer):
    """Map a confirmed Northwind label to PY01. Leave every other payer as entered."""
    if pd.isna(payer):
        return ""
    name = str(payer).strip().upper()
    if name in NORTHWIND_PAYER_NAMES:
        return "PY01"
    return name


def _text_or_blank(value):
    if pd.isna(value):
        return None
    return str(value)


def _claim_records(frame):
    records = []
    for row in frame.itertuples(index=False):
        records.append(
            {
                "claim_id": str(row.claim_id),
                "payer": _text_or_blank(row.payer),
                "payer_repr": repr(row.payer),
                "patient_id": _text_or_blank(row.patient_id),
                "service_code": _text_or_blank(row.service_code),
                "service_code_repr": repr(row.service_code),
                "date_of_service": _text_or_blank(row.date_of_service),
                "submitted_date": _text_or_blank(row.submitted_date),
                "modifier": _text_or_blank(row.modifier),
                "modifier_repr": repr(row.modifier),
            }
        )
    return records


def _evv_records(frame):
    records = []
    for row in frame.itertuples(index=False):
        records.append(
            {
                "visit_id": _text_or_blank(row.visit_id),
                "patient_id": _text_or_blank(row.patient_id),
                "service_code": _text_or_blank(row.service_code),
                "service_code_repr": repr(row.service_code),
                "clock_in": _text_or_blank(row.clock_in),
                "clock_out": _text_or_blank(row.clock_out),
                "verification_status": _text_or_blank(row.verification_status),
            }
        )
    return records


def _parse_json_object(text):
    stripped = text.strip()
    if stripped.startswith("```"):
        stripped = re.sub(r"^```(?:json)?\s*", "", stripped)
        stripped = re.sub(r"\s*```$", "", stripped)
    try:
        value = json.loads(stripped)
    except json.JSONDecodeError:
        start = stripped.find("{")
        end = stripped.rfind("}")
        if start < 0 or end < start:
            raise ValueError("Claude did not return a JSON object.") from None
        value = json.loads(stripped[start : end + 1])
    if not isinstance(value, dict):
        raise ValueError("Claude did not return a JSON object.")
    return value


def _claude_client(client):
    if client is not None:
        return client
    key = ANTHROPIC_API_KEY.strip() if isinstance(ANTHROPIC_API_KEY, str) else ""
    if not key:
        raise ValueError(
            "No Anthropic API key found. Set ANTHROPIC_API_KEY or put the key in "
            "'Resonance - graduate preparation data/API_Key.txt'."
        )
    import anthropic

    return anthropic.Anthropic(api_key=key)


def _call_claude(client, system, user):
    response = client.messages.create(
        model=CLAUDE_MODEL,
        max_tokens=4096,
        system=system,
        messages=[{"role": "user", "content": user}],
    )
    parts = []
    for block in response.content:
        text = getattr(block, "text", None)
        if text:
            parts.append(text)
    if not parts:
        raise ValueError("Claude returned an empty response.")
    return _parse_json_object("".join(parts))


def _batches(frame, size):
    for start in range(0, len(frame), size):
        yield frame.iloc[start : start + size]


def _clean_data_rules():
    """Read Claude_Instructions/Clean_data.md from the notebook directory when it is available."""
    # Edit 2: read the file from the data folder.
    candidates = [
        DATA_DIR / "Claude_Instructions" / "Clean_data.md",
    ]
    for path in candidates:
        if path.exists():
            return path.read_text()
    raise FileNotFoundError(f"Could not find {candidates[0]}.")


def flag_clean_needed(claims, evv, client=None):
    """Ask Claude which claims have a listed formatting issue."""
    api = _claude_client(client)
    rules = _clean_data_rules()
    clean_needed = pd.Series(0, index=claims.index, dtype=int)
    issues = pd.Series("", index=claims.index, dtype=object)
    claim_ids = claims["claim_id"].astype(str)
    total_batches = (len(claims) + CLAIM_BATCH_SIZE - 1) // CLAIM_BATCH_SIZE

    for batch_number, batch in enumerate(_batches(claims, CLAIM_BATCH_SIZE), start=1):
        patients = set(batch["patient_id"].astype(str))
        related_evv = evv.loc[evv["patient_id"].astype(str).isin(patients)]
        user = json.dumps(
            {
                "source_document": rules,
                "instructions": CLEAN_CHECK_PROMPT,
                "claims": _claim_records(batch),
                "evv_visits_for_these_patients": _evv_records(related_evv),
            }
        )
        print(f"Claude formatting check, batch {batch_number} of {total_batches}")
        payload = _call_claude(
            api,
            "You inspect claim formatting and return JSON only.",
            user,
        )
        returned = {}
        for item in payload.get("claims", []):
            returned[str(item["claim_id"])] = item
        missing = sorted(set(batch["claim_id"].astype(str)) - set(returned))
        if missing:
            raise ValueError(f"Claude omitted claim ids: {missing[:10]}")
        for idx, claim_id in claim_ids.loc[batch.index].items():
            item = returned[claim_id]
            clean_needed.loc[idx] = 1 if int(item["clean_needed"]) else 0
            listed = item.get("issues") or []
            issues.loc[idx] = "; ".join(str(issue) for issue in listed)
    return clean_needed, issues


def _accepted_change(column, old, new):
    """True when the new value is an allowed formatting correction of the old one."""
    if column == "service_code":
        return isinstance(new, str) and new == str(old).strip() and new != str(old)
    if column == "modifier":
        if pd.isna(old) or str(old).strip().lower() in {"", "nan"}:
            return False
        return isinstance(new, str) and new == str(old).strip() and new != str(old)
    if column == "payer":
        if pd.isna(old):
            return False
        raw = str(old).strip().upper()
        if raw in NORTHWIND_PAYER_NAMES and new == "PY01" and str(old).strip() != "PY01":
            return True
        return isinstance(new, str) and new == str(old).strip() and new != str(old)
    if column in {"date_of_service", "submitted_date"}:
        parsed = pd.to_datetime(old, format="mixed", errors="coerce")
        if pd.isna(parsed):
            return False
        iso = pd.Timestamp(parsed).strftime("%Y-%m-%d")
        return new == iso and str(old).strip() != iso
    return False


def _fallback_sentence(column, old, new):
    shown_old = "<missing>" if pd.isna(old) else repr(str(old))
    return f"Changed {column} from {shown_old} to {new!r}."


def _join_sentences(sentences):
    parts = []
    for sentence in sentences:
        text = " ".join(str(sentence).split())
        if not text:
            continue
        if not text.endswith("."):
            text += "."
        parts.append(text)
    return " ".join(parts)


def clean_flagged_claims(claims, issues, client=None):
    """Ask Claude to fix flagged rows, then keep only allowed formatting changes."""
    cleaned = claims.copy()
    ai_cleaned = pd.Series(0, index=claims.index, dtype=int)
    details = pd.Series("", index=claims.index, dtype=object)
    flagged = claims.loc[claims["clean_needed"].eq(1)]
    if flagged.empty:
        return cleaned, ai_cleaned, details

    api = _claude_client(client)
    total_batches = (len(flagged) + CLAIM_BATCH_SIZE - 1) // CLAIM_BATCH_SIZE
    for batch_number, batch in enumerate(_batches(flagged, CLAIM_BATCH_SIZE), start=1):
        user = json.dumps(
            {
                "source_document": _clean_data_rules(),
                "instructions": CLEAN_APPLY_PROMPT,
                "claims": [
                    record | {"issues": issues.loc[idx]}
                    for idx, record in zip(batch.index, _claim_records(batch))
                ],
            }
        )
        print(f"Claude cleaning, batch {batch_number} of {total_batches}")
        payload = _call_claude(
            api,
            "You apply safe claim-formatting corrections and return JSON only.",
            user,
        )
        proposed = {str(item["claim_id"]): item for item in payload.get("claims", [])}
        for idx in batch.index:
            claim_id = str(cleaned.at[idx, "claim_id"])
            item = proposed.get(claim_id)
            if not item:
                continue
            applied_sentences = []
            proposed_fields = list((item.get("fields") or {}).items())
            sentences = item.get("sentences") or []
            for position, (column, new_value) in enumerate(proposed_fields):
                if column not in cleaned.columns:
                    continue
                old_value = cleaned.at[idx, column]
                if not _accepted_change(column, old_value, new_value):
                    continue
                cleaned.at[idx, column] = new_value
                if position < len(sentences) and str(sentences[position]).strip():
                    applied_sentences.append(sentences[position])
                else:
                    applied_sentences.append(_fallback_sentence(column, old_value, new_value))
            if not applied_sentences:
                continue
            details.at[idx] = _join_sentences(applied_sentences)
            ai_cleaned.at[idx] = 1
    return cleaned, ai_cleaned, details


def _prepared_claims(claims):
    """Clean the payer, service, dates and authorization number on each row."""
    prepared = claims.copy()
    prepared["payer_name"] = prepared["payer"].astype(str).str.strip().str.upper()
    prepared["is_northwind"] = prepared["payer_name"].isin(NORTHWIND_PAYER_NAMES)
    prepared["service"] = prepared["service_code"].astype(str).str.strip()
    prepared["service_date"] = pd.to_datetime(
        prepared["date_of_service"], format="mixed"
    ).dt.normalize()
    prepared["submitted"] = pd.to_datetime(
        prepared["submitted_date"], format="mixed"
    ).dt.normalize()
    prepared["units_billed"] = pd.to_numeric(prepared["units"])
    prepared["frequency"] = pd.to_numeric(prepared["frequency_code"])
    auth_text = prepared["auth_id"].astype(str).str.strip()
    prepared["auth_missing"] = (
        prepared["auth_id"].isna() | auth_text.eq("") | auth_text.str.lower().eq("nan")
    )
    return prepared


def _verified_minutes(evv_visits):
    """Minutes of verified visits, summed for each member, service and clock-in date."""
    visits = evv_visits.copy()
    visits["service"] = visits["service_code"].astype(str).str.strip()
    clock_in = pd.to_datetime(visits["clock_in"])
    clock_out = pd.to_datetime(visits["clock_out"])
    visits["service_date"] = clock_in.dt.normalize()
    visits["minutes"] = (clock_out - clock_in).dt.total_seconds() / 60
    verified = visits[visits["verification_status"].astype(str).str.strip().eq("verified")]
    return verified.groupby(["patient_id", "service", "service_date"])["minutes"].sum()


def _minutes_for_claims(claims, evv_visits):
    totals = _verified_minutes(evv_visits)
    key = pd.MultiIndex.from_arrays(
        [claims["patient_id"], claims["service"], claims["service_date"]]
    )
    matched = totals.reindex(key)
    return pd.Series(matched.to_numpy(), index=claims.index)


def _supported_units(minutes):
    """Units a duration supports under the 8-minute rule."""
    full_units = (minutes // 15).astype(int)
    remainder = minutes - full_units * 15
    return full_units + remainder.ge(8).astype(int)


def is_py01_d01_missing_evv(claims, evv_visits):
    """True where Northwind would deny the claim for lack of a verified visit."""
    prepared = _prepared_claims(claims)
    verified_minutes = _minutes_for_claims(prepared, evv_visits)
    needs_visit = prepared["service"].isin(EVV_SERVICE_CODES)
    return prepared["is_northwind"] & needs_visit & verified_minutes.isna()


def is_py01_d02_over_authorization(claims, authorizations):
    """True where the claim bills more units than remain on its authorization."""
    prepared = _prepared_claims(claims).drop_duplicates(subset=["claim_id"])
    authorized = pd.to_numeric(authorizations.set_index("auth_id")["units_authorized"])
    ordered = prepared.sort_values(["submitted", "claim_id"], kind="mergesort")

    used = {}
    remaining_by_id = {}
    for row in ordered.itertuples(index=False):
        if row.auth_missing or row.auth_id not in authorized.index:
            continue
        already_paid = used.get(row.auth_id, 0)
        remaining_by_id[row.claim_id] = int(authorized.at[row.auth_id] - already_paid)
        if row.status == "paid":
            used[row.auth_id] = already_paid + int(row.units_billed)

    remaining = claims["claim_id"].map(remaining_by_id)
    units = pd.to_numeric(claims["units"])
    is_northwind = claims["payer"].astype(str).str.strip().str.upper().isin(NORTHWIND_PAYER_NAMES)
    return is_northwind & remaining.notna() & units.gt(remaining)


def is_py01_d03_late_filing(claims):
    """True where Northwind received the claim after its filing limit."""
    prepared = _prepared_claims(claims)
    days_after_service = (prepared["submitted"] - prepared["service_date"]).dt.days
    filing_limit = pd.Series(30, index=prepared.index)
    filing_limit = filing_limit.mask(prepared["service_date"] >= FILING_CHANGE, 45)
    return prepared["is_northwind"] & days_after_service.gt(filing_limit)


def is_py01_d05_duplicate(claims):
    """True where the row is a new Northwind claim and an earlier submission matches."""
    prepared = claims.loc[
        :,
        [
            "claim_id",
            "payer",
            "patient_id",
            "service_code",
            "date_of_service",
            "submitted_date",
            "frequency_code",
        ],
    ].copy()
    prepared["payer_name"] = prepared["payer"].astype(str).str.strip().str.upper()
    prepared["service"] = prepared["service_code"].astype(str).str.strip()
    prepared["service_date"] = pd.to_datetime(prepared["date_of_service"], format="mixed")
    prepared["submitted"] = pd.to_datetime(prepared["submitted_date"], format="mixed")
    prepared["frequency"] = pd.to_numeric(prepared["frequency_code"])
    prepared = prepared.drop_duplicates(subset=["claim_id"])
    prepared = prepared.sort_values(["submitted", "claim_id"], kind="mergesort")

    first_claim_for_visit = {}
    prior_by_claim_id = {}
    for row in prepared.itertuples(index=False):
        if row.payer_name not in NORTHWIND_PAYER_NAMES:
            continue
        visit = (row.patient_id, row.service, row.service_date)
        first_claim_id = first_claim_for_visit.get(visit)
        if first_claim_id is None:
            first_claim_for_visit[visit] = row.claim_id
        elif row.frequency == 1 and first_claim_id != row.claim_id:
            prior_by_claim_id[row.claim_id] = first_claim_id

    prior_claim_id = claims["claim_id"].map(prior_by_claim_id)
    return prior_claim_id.notna()


def is_py01_d07_auth_missing(claims):
    """True where a Northwind claim has no authorization number."""
    prepared = _prepared_claims(claims)
    return prepared["is_northwind"] & prepared["auth_missing"]


def is_py01_d08_auth_not_valid(claims, authorizations):
    """True where the quoted authorization does not cover this claim."""
    prepared = _prepared_claims(claims)
    approvals = authorizations.copy()
    approvals["service"] = approvals["service_code"].astype(str).str.strip()
    approvals["start"] = pd.to_datetime(approvals["start_date"]).dt.normalize()
    approvals["end"] = pd.to_datetime(approvals["end_date"]).dt.normalize()
    approvals = approvals.set_index("auth_id")

    known = ~prepared["auth_missing"] & prepared["auth_id"].isin(approvals.index)
    start = pd.to_datetime(prepared["auth_id"].map(approvals["start"]))
    end = pd.to_datetime(prepared["auth_id"].map(approvals["end"]))
    patient_ok = prepared["patient_id"].eq(prepared["auth_id"].map(approvals["patient_id"]))
    service_ok = prepared["service"].eq(prepared["auth_id"].map(approvals["service"]))
    payer_ok = prepared["auth_id"].map(approvals["payer_id"]).eq("PY01")
    date_ok = prepared["service_date"].ge(start) & prepared["service_date"].le(end)
    covered = known & patient_ok & service_ok & payer_ok & date_ok
    return prepared["is_northwind"] & ~prepared["auth_missing"] & ~covered


def is_py01_d09_over_evv_time(claims, evv_visits):
    """True where billed units exceed the verified visit time."""
    prepared = _prepared_claims(claims)
    verified_minutes = _minutes_for_claims(prepared, evv_visits).fillna(0)
    supported_units = _supported_units(verified_minutes)
    needs_visit = prepared["service"].isin(EVV_SERVICE_CODES)
    return (
        prepared["is_northwind"]
        & needs_visit
        & verified_minutes.gt(0)
        & prepared["units_billed"].gt(supported_units)
    )


def _history_for_rules(claims_history):
    if claims_history is None:
        raise ValueError("Paste claims_history into the input cell. D02 and D05 need it.")
    history = as_frame(claims_history, "claims history", CLAIM_COLUMNS)
    if "status" not in history.columns:
        raise ValueError("claims_history needs a status column so D02 can count paid units.")
    return history.drop_duplicates(subset=["claim_id"]).copy()


def check_denial_codes(claims, evv_visits, authorizations, claims_history):
    """Return one 0/1 column per denial code, aligned to claims."""
    if authorizations is None:
        raise ValueError("Paste authorizations into the input cell. D02 and D08 need them.")
    approvals = as_frame(authorizations, "authorizations", AUTHORIZATION_COLUMNS)
    history = _history_for_rules(claims_history)

    flags = pd.DataFrame(0, index=claims.index, columns=ALL_DENIAL_CODES, dtype=int)
    flags["D01"] = is_py01_d01_missing_evv(claims, evv_visits).astype(int)
    flags["D03"] = is_py01_d03_late_filing(claims).astype(int)
    flags["D07"] = is_py01_d07_auth_missing(claims).astype(int)
    flags["D08"] = is_py01_d08_auth_not_valid(claims, approvals).astype(int)
    flags["D09"] = is_py01_d09_over_evv_time(claims, evv_visits).astype(int)

    # A claim that is also in the history keeps its history status, but D02 and
    # D05 read the cleaned values. Claims not in the history are appended.
    cleaned_by_id = claims.drop_duplicates(subset=["claim_id"]).set_index("claim_id")
    in_history = history["claim_id"].isin(cleaned_by_id.index)
    shared_columns = [c for c in cleaned_by_id.columns if c in history.columns and c != "status"]
    history = history.copy()
    for column in shared_columns:
        replacement = history.loc[in_history, "claim_id"].map(cleaned_by_id[column])
        history[column] = history[column].astype(object)
        history.loc[in_history, column] = replacement.to_numpy()
    appended = claims.loc[~claims["claim_id"].isin(history["claim_id"])].copy()
    if "status" not in appended.columns:
        appended["status"] = pd.NA
    combined = pd.concat([history, appended], ignore_index=True)

    for code, rule in (
        ("D02", is_py01_d02_over_authorization(combined, approvals)),
        ("D05", is_py01_d05_duplicate(combined)),
    ):
        by_claim = pd.Series(rule.to_numpy(), index=combined["claim_id"])
        by_claim = by_claim[~by_claim.index.duplicated()]
        flags[code] = claims["claim_id"].map(by_claim).astype(int)
    return flags


def add_rdm_nrdm(claims, flags):
    """Sum relevant codes into RDM and the other codes into NRDM."""
    payer_keys = claims["payer"].map(canonical_payer)
    rdm = pd.Series(0, index=claims.index, dtype=int)
    nrdm = pd.Series(0, index=claims.index, dtype=int)
    known = set(RELEVANT_DENIAL_CODES)
    for payer_name, relevant in RELEVANT_DENIAL_CODES.items():
        rows = payer_keys.eq(payer_name)
        if not rows.any():
            continue
        other = [code for code in ALL_DENIAL_CODES if code not in relevant]
        if relevant:
            rdm.loc[rows] = flags.loc[rows, relevant].sum(axis=1).astype(int)
        if other:
            nrdm.loc[rows] = flags.loc[rows, other].sum(axis=1).astype(int)
    unknown = ~payer_keys.isin(known)
    if unknown.any():
        nrdm.loc[unknown] = flags.loc[unknown, ALL_DENIAL_CODES].sum(axis=1).astype(int)
    return rdm, nrdm


def recommend(rdm, nrdm, ai_cleaned):
    """Map the three scores to the five recommendation labels."""
    recommendation = pd.Series("Reject", index=rdm.index, dtype=object)
    clear = rdm.eq(0) & nrdm.eq(0) & ai_cleaned.eq(0)
    peer = rdm.eq(0) & nrdm.ge(1) & ai_cleaned.eq(0)
    ai_only = rdm.eq(0) & nrdm.eq(0) & ai_cleaned.eq(1)
    both = rdm.eq(0) & nrdm.ge(1) & ai_cleaned.eq(1)
    recommendation.loc[clear] = "Accept"
    recommendation.loc[peer] = "Accept (PeerRec Check)"
    recommendation.loc[ai_only] = "Accept (AI Check)"
    recommendation.loc[both] = "Accept (PeerRec Check and AI Check)"
    return recommendation


def process_claims(claims, evv, authorizations, claims_history, client=None):
    """Clean the PY01 claims with Claude, then score denial codes and recommend."""
    claims = as_frame(claims, "claims", CLAIM_COLUMNS).drop_duplicates().reset_index(drop=True)
    repeated = claims["claim_id"].duplicated(keep=False)
    if repeated.any():
        raise ValueError(
            "Same claim_id with different values: " + ", ".join(claims.loc[repeated, "claim_id"].unique()[:10])
        )
    evv = as_frame(evv, "EVV visits", EVV_COLUMNS)
    py01 = claims["payer"].map(canonical_payer).eq("PY01")
    held_out = int((~py01).sum())
    if held_out:
        print(f"Held out {held_out} claims that are not PY01.")
    claims = claims.loc[py01].copy()
    if claims.empty:
        raise ValueError("None of the claims are PY01.")

    clean_needed, issues = flag_clean_needed(claims, evv, client=client)
    claims["clean_needed"] = clean_needed
    cleaned, ai_cleaned, details = clean_flagged_claims(claims, issues, client=client)
    cleaned["clean_needed"] = clean_needed
    cleaned["ai_cleaned"] = ai_cleaned
    cleaned["clean_details"] = details

    flags = check_denial_codes(cleaned, evv, authorizations, claims_history)
    rdm, nrdm = add_rdm_nrdm(cleaned, flags)
    result = pd.concat([cleaned, flags], axis=1)
    result["RDM"] = rdm
    result["NRDM"] = nrdm
    result["recommendation"] = recommend(rdm, nrdm, result["ai_cleaned"])
    return result

