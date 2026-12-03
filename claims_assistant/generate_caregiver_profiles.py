"""Generate fictional caregiver profiles with Claude, one per unique caregiver_id.

Run once from the project root:

    .resonance_venv/bin/python claims_assistant/generate_caregiver_profiles.py

The profiles are written to claims_assistant/caregiver_profiles.json. They are
made up. Each one is shaped by that caregiver's real EVV history (which services
they perform, how many visits, how long they have been recording visits), so the
profile is consistent with the data, but the names and bios are invented.
"""

import json
import sys

import anthropic
import pandas as pd

import data
import workflow

BATCH = 20

PROMPT = """
Create fictional profiles for home care caregivers. All names and details are invented; they do not describe real people.

For every caregiver in the list return:
- name: a plausible full name. Use a varied mix of cultural backgrounds. Every name must be unique.
- role: one of "Home Health Aide", "Personal Care Aide", "Respite Care Aide", "Attendant Care Worker". Pick the one that best fits the services they perform most.
- years_experience: an integer from 1 to 20. Caregivers with more recorded visits should tend to have more experience.
- languages: a list of one to three languages, English included for most.
- specialties: a list of two or three short phrases that fit their services (for example "Mobility support", "Companionship", "Medication reminders").
- bio: one warm, professional sentence of 20 to 30 words.

Service codes: T1019 is personal care, T1005 is respite care, S5125 is attendant care.

Return JSON only, with this shape and every caregiver_id exactly once:
{"profiles": [{"caregiver_id": "CG0001", "name": "...", "role": "...", "years_experience": 7, "languages": ["English"], "specialties": ["..."], "bio": "..."}]}
""".strip()


def caregiver_summaries():
    evv = data.evv_visits().copy()
    evv["service_code"] = evv["service_code"].astype(str).str.strip()
    out = []
    for cid, rows in evv.groupby("caregiver_id"):
        mix = rows["service_code"].value_counts()
        out.append(
            {
                "caregiver_id": cid,
                "visits_recorded": int(len(rows)),
                "services": {code: int(n) for code, n in mix.items()},
                "patients_seen": int(rows["patient_id"].nunique()),
            }
        )
    return out


def fix_duplicate_names(client, profiles):
    """Batches are generated independently, so ask Claude to rename any repeated name."""
    for _ in range(3):
        seen, repeats = set(), []
        for cid in sorted(profiles):
            name = profiles[cid]["name"]
            if name in seen:
                repeats.append(cid)
            seen.add(name)
        if not repeats:
            return
        print(f"Renaming {len(repeats)} repeated names")
        taken = sorted({p["name"] for cid, p in profiles.items() if cid not in repeats})
        user = json.dumps(
            {
                "instructions": "Give each caregiver_id a new fictional full name, varied in cultural background, that is not in names_taken and is unique within your answer. Keep the name consistent with the languages listed. Return JSON only: {\"names\": {\"CG0001\": \"Full Name\"}}",
                "names_taken": taken,
                "caregivers": [{"caregiver_id": c, "languages": profiles[c]["languages"]} for c in repeats],
            }
        )
        payload = workflow._call_claude(client, "You write fictional names and return JSON only.", user)
        for cid, name in payload.get("names", {}).items():
            if cid in repeats and name not in taken:
                profiles[cid]["name"] = name
                taken.append(name)


def fix_mismatched_bios(client, profiles):
    """A renamed caregiver's bio still names the old person, so rewrite those bios."""
    stale = [c for c, p in profiles.items() if p["name"].split()[0] not in p["bio"]]
    if not stale:
        return
    print(f"Rewriting {len(stale)} bios to match their new names")
    user = json.dumps(
        {
            "instructions": "For each caregiver write one warm, professional sentence of 20 to 30 words that uses their first name. Keep it consistent with their role and specialties. Return JSON only: {\"bios\": {\"CG0001\": \"...\"}}",
            "caregivers": [{k: profiles[c][k] for k in ("caregiver_id", "name", "role", "specialties")} for c in stale],
        }
    )
    payload = workflow._call_claude(client, "You write fictional bios and return JSON only.", user)
    for cid, bio in payload.get("bios", {}).items():
        if cid in stale:
            profiles[cid]["bio"] = bio


def main():
    client = anthropic.Anthropic(api_key=workflow.ANTHROPIC_API_KEY)
    summaries = caregiver_summaries()
    existing = data.load_profiles()
    todo = [s for s in summaries if s["caregiver_id"] not in existing]
    print(f"{len(summaries)} caregivers, {len(todo)} still need a profile.")

    for start in range(0, len(todo), BATCH):
        batch = todo[start : start + BATCH]
        user = json.dumps({"instructions": PROMPT, "caregivers": batch})
        payload = workflow._call_claude(client, "You write fictional profiles and return JSON only.", user)
        wanted = {s["caregiver_id"] for s in batch}
        for profile in payload.get("profiles", []):
            if profile.get("caregiver_id") in wanted:
                existing[profile["caregiver_id"]] = profile
        print(f"  batch {start // BATCH + 1}: {len(existing)} profiles so far")
        data.PROFILES_PATH.write_text(json.dumps(existing, indent=2, ensure_ascii=False))

    fix_duplicate_names(client, existing)
    fix_mismatched_bios(client, existing)
    data.PROFILES_PATH.write_text(json.dumps(existing, indent=2, ensure_ascii=False))

    missing = sorted({s["caregiver_id"] for s in summaries} - set(existing))
    if missing:
        print(f"Still missing: {missing}. Run the script again to fill them in.")
        sys.exit(1)
    print(f"Wrote {data.PROFILES_PATH}")


if __name__ == "__main__":
    main()
