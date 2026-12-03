"""Read-only reference data for the app, loaded once from the CSV files."""

import json
from functools import lru_cache
from pathlib import Path

import pandas as pd

from workflow import DATA_DIR

APP_DIR = Path(__file__).resolve().parent
PROFILES_PATH = APP_DIR / "caregiver_profiles.json"

SERVICE_LABELS = {
    "T1019": "Personal care",
    "T1005": "Respite care",
    "S5125": "Attendant care",
}
VERIFICATION_STATUSES = ["verified", "manual_edit_pending", "rejected"]


@lru_cache(maxsize=1)
def claims_history():
    return pd.read_csv(DATA_DIR / "Data" / "claims_history.csv")


@lru_cache(maxsize=1)
def claims_to_check():
    return pd.read_csv(DATA_DIR / "Data" / "claims_to_check.csv")


@lru_cache(maxsize=1)
def evv_visits():
    return pd.read_csv(DATA_DIR / "Data" / "evv_visits.csv")


@lru_cache(maxsize=1)
def authorizations():
    return pd.read_csv(DATA_DIR / "Data" / "authorizations.csv")


@lru_cache(maxsize=1)
def patient_agency():
    """patient_id -> agency_id. Every patient in the data belongs to exactly one agency."""
    both = pd.concat([claims_history(), claims_to_check()])[["patient_id", "agency_id"]]
    return both.drop_duplicates("patient_id").set_index("patient_id")["agency_id"].to_dict()


@lru_cache(maxsize=1)
def agency_ids():
    return sorted(set(patient_agency().values()))


@lru_cache(maxsize=1)
def rates_by_service():
    """Billed amount per unit for each service code, read from the history."""
    h = claims_history()
    per_unit = (h["billed_amount"] / h["units"]).round(2)
    return per_unit.groupby(h["service_code"].astype(str).str.strip()).agg(lambda s: s.mode().iloc[0]).to_dict()


@lru_cache(maxsize=1)
def caregiver_ids():
    return sorted(evv_visits()["caregiver_id"].unique())


def caregiver_patients(caregiver_id):
    """Patients this caregiver has visited before, most visited first."""
    visits = evv_visits()
    mine = visits.loc[visits["caregiver_id"] == caregiver_id, "patient_id"]
    return list(mine.value_counts().index)


def load_profiles():
    if PROFILES_PATH.exists():
        return json.loads(PROFILES_PATH.read_text())
    return {}


def caregiver_directory():
    """One entry per caregiver_id, using the generated profile when there is one."""
    profiles = load_profiles()
    out = []
    for cid in caregiver_ids():
        p = profiles.get(cid, {})
        out.append(
            {
                "caregiver_id": cid,
                "name": p.get("name") or cid,
                "role": p.get("role") or "Caregiver",
                "years_experience": p.get("years_experience"),
                "languages": p.get("languages") or [],
                "bio": p.get("bio") or "",
                "specialties": p.get("specialties") or [],
            }
        )
    return out
