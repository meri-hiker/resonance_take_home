"""Claim Assistant web app.

Run from the project root:

    .resonance_venv/bin/python claims_assistant/app.py

then open http://127.0.0.1:8000
"""

import math
import threading
from datetime import date

import numpy as np
import pandas as pd
from flask import Flask, jsonify, request, send_from_directory

import data
import explain
import store
import workflow as wf

app = Flask(__name__, static_folder="static", static_url_path="/static")

# Claims are processed one at a time so ids and the duplicate check stay consistent.
PROCESS_LOCK = threading.Lock()


# ---------- helpers ----------

class ApiError(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.message = message
        self.status = status


@app.errorhandler(ApiError)
def handle_api_error(err):
    return jsonify({"error": err.message}), err.status


def plain(value):
    """Make a pandas/numpy value safe for JSON."""
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating, float)):
        return None if math.isnan(value) else float(value)
    if value is pd.NA or value is None:
        return None
    if isinstance(value, (np.bool_,)):
        return bool(value)
    return value


def plain_row(series):
    return {k: plain(v) for k, v in series.items()}


def clean_text(value):
    return None if value is None else str(value)


def duration_minutes(clock_in, clock_out):
    delta = pd.to_datetime(clock_out) - pd.to_datetime(clock_in)
    return round(delta.total_seconds() / 60)


def visit_view(visit):
    out = dict(visit)
    out["minutes"] = duration_minutes(visit["clock_in"], visit["clock_out"])
    out["service_label"] = data.SERVICE_LABELS.get(visit["service_code"], visit["service_code"])
    return out


def all_evv():
    """The supplied EVV file plus every visit a caregiver has submitted in the app."""
    mine = pd.DataFrame(store.visits(), columns=["visit_id", "caregiver_id", "patient_id", "service_code", "clock_in", "clock_out", "verification_status"])
    mine = mine[wf.EVV_COLUMNS]
    return pd.concat([data.evv_visits(), mine], ignore_index=True)


def all_history():
    """The supplied claim history plus claims checked in the app that were recommended for sending.

    A rejected claim is assumed not to have been sent, so it does not count as an
    earlier submission for the duplicate check (D05). Accepted claims have no
    status yet, so they do not use up authorization units (D02).
    """
    sent = [
        {**c["row"], "status": None}
        for c in store.claims()
        if str(c["recommendation"]).startswith("Accept")
    ]
    history = data.claims_history()
    if not sent:
        return history
    extra = pd.DataFrame(sent)
    extra = extra[[c for c in wf.CLAIM_COLUMNS + ["status"] if c in extra.columns]]
    return pd.concat([history, extra], ignore_index=True)


# ---------- reference data ----------

@app.get("/")
def index():
    return send_from_directory(app.static_folder, "index.html")


@app.get("/api/config")
def config():
    return jsonify(
        {
            "agencies": data.agency_ids(),
            "services": [{"code": c, "label": l} for c, l in data.SERVICE_LABELS.items()],
            "verification_statuses": data.VERIFICATION_STATUSES,
            "denial_codes": explain.MEANINGS,
            "payer_examples": ["PY01", "NORTHWIND HP", "Northwind Health Plan"],
            "today": date.today().isoformat(),
        }
    )


# ---------- caregivers ----------

@app.get("/api/caregivers")
def caregivers():
    return jsonify(data.caregiver_directory())


@app.get("/api/caregivers/<caregiver_id>")
def caregiver(caregiver_id):
    match = next((c for c in data.caregiver_directory() if c["caregiver_id"] == caregiver_id), None)
    if not match:
        raise ApiError("Unknown caregiver.", 404)
    owners = data.patient_agency()
    patients = [{"patient_id": p, "agency_id": owners.get(p)} for p in data.caregiver_patients(caregiver_id)]
    return jsonify({**match, "patients": patients})


@app.get("/api/caregivers/<caregiver_id>/visits")
def caregiver_visits(caregiver_id):
    return jsonify([visit_view(v) for v in store.visits(caregiver_id=caregiver_id)])


@app.post("/api/visits")
def submit_visit():
    body = request.get_json(force=True)
    visit = {k: str(body.get(k, "")).strip() for k in ("caregiver_id", "patient_id", "service_code", "clock_in", "clock_out", "verification_status")}
    for key, value in visit.items():
        if not value:
            raise ApiError(f"{key.replace('_', ' ').capitalize()} is required.")
    if visit["caregiver_id"] not in data.caregiver_ids():
        raise ApiError("Unknown caregiver.", 404)
    agency_id = data.patient_agency().get(visit["patient_id"])
    if not agency_id:
        raise ApiError(f"Patient {visit['patient_id']} was not found.")
    if visit["service_code"] not in data.SERVICE_LABELS:
        raise ApiError("Choose one of the listed services.")
    if visit["verification_status"] not in data.VERIFICATION_STATUSES:
        raise ApiError("Choose one of the listed verification statuses.")
    try:
        clock_in, clock_out = pd.to_datetime(visit["clock_in"]), pd.to_datetime(visit["clock_out"])
    except (ValueError, TypeError):
        raise ApiError("Clock in and clock out must be valid dates and times.")
    if clock_out <= clock_in:
        raise ApiError("Clock out must be after clock in.")
    visit["clock_in"] = clock_in.strftime("%Y-%m-%d %H:%M")
    visit["clock_out"] = clock_out.strftime("%Y-%m-%d %H:%M")
    visit_id = store.add_visit(visit, agency_id)
    return jsonify(visit_view(store.get_visit(visit_id))), 201


# ---------- agency: visits and claim drafts ----------

@app.get("/api/agencies/summary")
def agencies_summary():
    """Visits still waiting for a claim, per agency, so admins can see where caregivers' visits landed."""
    waiting = {a: 0 for a in data.agency_ids()}
    for v in store.visits():
        if not v["claim_id"] and v["agency_id"] in waiting:
            waiting[v["agency_id"]] += 1
    return jsonify(waiting)


def check_agency(agency_id):
    if agency_id not in data.agency_ids():
        raise ApiError("Unknown agency.", 404)


@app.get("/api/agencies/<agency_id>/visits")
def agency_visits(agency_id):
    check_agency(agency_id)
    names = {c["caregiver_id"]: c["name"] for c in data.caregiver_directory()}
    out = []
    for v in store.visits(agency_id=agency_id):
        v = visit_view(v)
        v["caregiver_name"] = names.get(v["caregiver_id"], v["caregiver_id"])
        out.append(v)
    return jsonify(out)


def suggested_auth(patient_id, service_code, service_date):
    auths = data.authorizations()
    auths = auths[
        (auths["patient_id"] == patient_id)
        & (auths["service_code"].astype(str).str.strip() == service_code)
        & (auths["payer_id"] == "PY01")
        & (pd.to_datetime(auths["start_date"]) <= service_date)
        & (pd.to_datetime(auths["end_date"]) >= service_date)
    ]
    return None if auths.empty else str(auths.iloc[0]["auth_id"])


@app.get("/api/agencies/<agency_id>/claim-draft")
def claim_draft(agency_id):
    """Starting values for the claim form. With a visit_id they come from the visit."""
    check_agency(agency_id)
    draft = {
        "agency_id": agency_id,
        "payer": "PY01",
        "patient_id": "",
        "service_code": "",
        "date_of_service": "",
        "submitted_date": date.today().isoformat(),
        "units": "",
        "auth_id": "",
        "modifier": "",
        "frequency_code": "1",
        "original_claim_id": "",
        "billed_amount": "",
        "visit_id": "",
    }
    visit_id = request.args.get("visit_id")
    if visit_id:
        visit = store.get_visit(visit_id)
        if not visit or visit["agency_id"] != agency_id:
            raise ApiError("Visit not found for this agency.", 404)
        if visit["claim_id"]:
            raise ApiError(f"Visit {visit_id} already has claim {visit['claim_id']}.", 409)
        minutes = duration_minutes(visit["clock_in"], visit["clock_out"])
        units = int(wf._supported_units(pd.Series([minutes])).iloc[0])
        service_date = pd.to_datetime(visit["clock_in"]).normalize()
        rate = data.rates_by_service().get(visit["service_code"])
        draft.update(
            visit_id=visit_id,
            patient_id=visit["patient_id"],
            service_code=visit["service_code"],
            date_of_service=service_date.strftime("%Y-%m-%d"),
            units=str(units),
            billed_amount=f"{units * rate:.2f}" if rate else "",
            auth_id=suggested_auth(visit["patient_id"], visit["service_code"], service_date) or "",
        )
    return jsonify({"draft": draft, "rates": data.rates_by_service()})


# ---------- agency: process a claim through the Assistant ----------

FIELDS_TEXT = ["payer", "patient_id", "service_code", "date_of_service", "submitted_date", "auth_id", "modifier", "original_claim_id"]


def parse_claim_form(agency_id, body):
    """Check the form and return one claim row. Text is left exactly as typed so the Assistant can clean it."""
    entered = {k: clean_text(body.get(k)) for k in FIELDS_TEXT}
    labels = {
        "payer": "Payer",
        "patient_id": "Patient ID",
        "service_code": "Service code",
        "date_of_service": "Date of service",
        "submitted_date": "Submitted date",
    }
    for key, label in labels.items():
        if not (entered[key] or "").strip():
            raise ApiError(f"{label} is required.")
    for key in ("date_of_service", "submitted_date"):
        if pd.isna(pd.to_datetime(entered[key], format="mixed", errors="coerce")):
            raise ApiError(f"{labels[key]} is not a date the Assistant can read. Use YYYY-MM-DD.")
    try:
        units = int(str(body.get("units", "")).strip())
        frequency = int(str(body.get("frequency_code", "")).strip())
        billed = float(str(body.get("billed_amount", "")).strip())
    except ValueError:
        raise ApiError("Units, frequency code and billed amount must be numbers.")
    if units <= 0:
        raise ApiError("Units must be more than zero.")
    if billed < 0:
        raise ApiError("Billed amount cannot be negative.")
    if wf.canonical_payer(entered["payer"]) != "PY01":
        raise ApiError(
            "This version of the Assistant only checks PY01 (Northwind) claims. "
            "Rules for the other payers have not been added yet."
        )
    for key in ("auth_id", "modifier", "original_claim_id"):
        if not (entered[key] or "").strip():
            entered[key] = None  # a blank field is a missing value, not text
    return {"agency_id": agency_id, **entered, "units": units, "frequency_code": frequency, "billed_amount": billed}


@app.post("/api/agencies/<agency_id>/claims")
def create_claim(agency_id):
    check_agency(agency_id)
    body = request.get_json(force=True)
    claim = parse_claim_form(agency_id, body)

    visit_id = (body.get("visit_id") or "").strip() or None
    if visit_id:
        visit = store.get_visit(visit_id)
        if not visit or visit["agency_id"] != agency_id:
            raise ApiError("Visit not found for this agency.", 404)
        if visit["claim_id"]:
            raise ApiError(f"Visit {visit_id} already has claim {visit['claim_id']}.", 409)

    with PROCESS_LOCK:
        claim_id = store.new_claim_id()
        frame = pd.DataFrame([{"claim_id": claim_id, **claim}])[wf.CLAIM_COLUMNS]
        evv = all_evv()
        try:
            result = wf.process_claims(frame, evv, data.authorizations(), all_history())
        except ValueError as err:
            # Missing API key, a bad response from Claude, or invalid input.
            raise ApiError(str(err), 502)
        except Exception as err:  # network or API failure
            raise ApiError(f"The Assistant could not process this claim: {err}", 502)
        row = plain_row(result.iloc[0])
        payload = {
            "agency_id": agency_id,
            "submitted": {"claim_id": claim_id, **{k: plain(v) for k, v in claim.items()}},
            "row": row,
            "recommendation": row["recommendation"],
            "meaning": explain.RECOMMENDATION_MEANING.get(row["recommendation"], ""),
            "findings": explain.findings_for(result.iloc[0], evv),
        }
        store.save_claim(claim_id, agency_id, visit_id, row["recommendation"], payload)
    saved = next(c for c in store.claims(agency_id) if c["claim_id"] == claim_id)
    return jsonify(saved), 201


@app.get("/api/agencies/<agency_id>/claims")
def agency_claims(agency_id):
    check_agency(agency_id)
    return jsonify(store.claims(agency_id))


# ---------- agency: historic claims ----------

@app.get("/api/agencies/<agency_id>/history")
def agency_history(agency_id):
    check_agency(agency_id)
    h = data.claims_history()
    h = h[h["agency_id"] == agency_id].drop_duplicates("claim_id").sort_values("claim_id", ascending=False)
    return jsonify([plain_row(r) for _, r in h.iterrows()])


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=8000, debug=False, threaded=True)
