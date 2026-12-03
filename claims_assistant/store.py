"""Small SQLite store for what users create in the app: visits and processed claims."""

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent / "app_state.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS visits (
    visit_id TEXT PRIMARY KEY,
    caregiver_id TEXT NOT NULL,
    patient_id TEXT NOT NULL,
    service_code TEXT NOT NULL,
    clock_in TEXT NOT NULL,
    clock_out TEXT NOT NULL,
    verification_status TEXT NOT NULL,
    agency_id TEXT NOT NULL,
    submitted_at TEXT NOT NULL,
    claim_id TEXT
);
CREATE TABLE IF NOT EXISTS claims (
    claim_id TEXT PRIMARY KEY,
    agency_id TEXT NOT NULL,
    visit_id TEXT,
    created_at TEXT NOT NULL,
    recommendation TEXT NOT NULL,
    payload TEXT NOT NULL
);
"""


@contextmanager
def connect():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        conn.executescript(SCHEMA)
        yield conn
        conn.commit()
    finally:
        conn.close()


def _next_id(conn, table, column, prefix):
    """Ids made by the app start at <prefix>00001 so they never clash with the CSV ids."""
    last = conn.execute(f"SELECT MAX({column}) FROM {table}").fetchone()[0]
    number = int(last[len(prefix) :]) + 1 if last else 1
    return f"{prefix}{number:05d}"


def now_text():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


# ---- visits ----

def add_visit(visit, agency_id):
    with connect() as conn:
        visit_id = _next_id(conn, "visits", "visit_id", "V9")
        conn.execute(
            "INSERT INTO visits VALUES (?,?,?,?,?,?,?,?,?,NULL)",
            (
                visit_id,
                visit["caregiver_id"],
                visit["patient_id"],
                visit["service_code"],
                visit["clock_in"],
                visit["clock_out"],
                visit["verification_status"],
                agency_id,
                now_text(),
            ),
        )
    return visit_id


def visits(agency_id=None, caregiver_id=None):
    sql, args = "SELECT * FROM visits WHERE 1=1", []
    if agency_id:
        sql += " AND agency_id=?"
        args.append(agency_id)
    if caregiver_id:
        sql += " AND caregiver_id=?"
        args.append(caregiver_id)
    sql += " ORDER BY visit_id DESC"
    with connect() as conn:
        return [dict(r) for r in conn.execute(sql, args)]


def get_visit(visit_id):
    with connect() as conn:
        row = conn.execute("SELECT * FROM visits WHERE visit_id=?", (visit_id,)).fetchone()
    return dict(row) if row else None


# ---- claims ----

def new_claim_id():
    with connect() as conn:
        return _next_id(conn, "claims", "claim_id", "C9")


def save_claim(claim_id, agency_id, visit_id, recommendation, payload):
    with connect() as conn:
        conn.execute(
            "INSERT INTO claims VALUES (?,?,?,?,?,?)",
            (claim_id, agency_id, visit_id, now_text(), recommendation, json.dumps(payload)),
        )
        if visit_id:
            conn.execute("UPDATE visits SET claim_id=? WHERE visit_id=?", (claim_id, visit_id))


def claims(agency_id=None):
    sql, args = "SELECT * FROM claims", []
    if agency_id:
        sql += " WHERE agency_id=?"
        args.append(agency_id)
    sql += " ORDER BY claim_id DESC"
    with connect() as conn:
        rows = conn.execute(sql, args).fetchall()
    out = []
    for r in rows:
        item = json.loads(r["payload"])
        item.update(claim_id=r["claim_id"], created_at=r["created_at"], visit_id=r["visit_id"])
        out.append(item)
    return out
