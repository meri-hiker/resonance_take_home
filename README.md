# Resonance take-home: claim denial prediction

Notebooks that check healthcare claims against payer denial rules (PY01 / Northwind) and use Claude to flag and clean formatting issues.

## Layout

```
Resonance - graduate preparation data/
├── Claim_processing_workflow.ipynb   # end-to-end workflow (Claude + PY01 rules)
├── PY01_Rule_based.ipynb             # PY01 denial rules
├── Explorations/                     # data exploration notebooks
├── Claude_Instructions/              # prompts/rules read by the workflow
├── payers/                           # payer manuals and bulletins (NOT in git)
├── Data/                             # CSV inputs (NOT in git, see below)
├── API_Key.txt                       # Anthropic key (NOT in git, see below)
├── Task_README.md, billing_basics.md, denial_codes.md   # supplied by Resonance (NOT in git)
```

## Claim Assistant web app

`claims_assistant/` turns the workflow notebook into a web app for agency billing teams.

```bash
.resonance_venv/bin/python claims_assistant/app.py
```

Then open http://127.0.0.1:8000.

- **Caregiver**: pick a profile, clock in and out, fill in the EVV visit fields and send the visit to the patient's agency.
- **Agency admin**: pick an agency, turn a visit into a claim, and read the Assistant's recommendation. The claim goes through the same Claude cleaning, PY01 denial rules and recommendation function as the notebook. *Claim history* lists the agency's past claims with the payer's decision.

Files:

| File                                  | Purpose                                                                                                                                                                               |
| ------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `workflow.py`                       | The code from `Claim_processing_workflow.ipynb`, moved into a module (three small marked edits for file paths and the API key). If you change the notebook logic, copy it here too. |
| `explain.py`                        | Plain-language meaning and suggested fix for each denial code                                                                                                                         |
| `data.py`, `store.py`, `app.py` | Data loading, SQLite storage of visits and checked claims (`app_state.db`, not in git), Flask routes                                                                                |
| `static/`                           | The front end (HTML, CSS, JavaScript; no build step)                                                                                                                                  |
| `generate_caregiver_profiles.py`    | One-off script that asked Claude for fictional profiles, saved in `caregiver_profiles.json`                                                                                         |

Only PY01 (Northwind) claims are checked, as in the notebook. The API key is read from `ANTHROPIC_API_KEY` or `API_Key.txt`.

## Setup

```bash
python3 -m venv .resonance_venv
source .resonance_venv/bin/activate
pip install -r requirements.txt
```

Open each notebook with its own folder as the working directory (the Jupyter and VS Code default). Paths in the notebooks are relative to the notebook.

## Files that are not in the repo

These are listed in `.gitignore`. Add them locally before running the notebooks.

- `Resonance - graduate preparation data/Data/` needs `claims_history.csv`, `claims_to_check.csv`, `authorizations.csv` and `evv_visits.csv`.
- `Resonance - graduate preparation data/API_Key.txt` holds your Anthropic API key on a single line. It is only needed by `Claim_processing_workflow.ipynb`.
- `Resonance - graduate preparation data/Task_README.md`, `billing_basics.md` and `denial_codes.md` are part of the supplied exercise pack. `claims_assistant/explain.py` has its own copy of the denial code meanings, so the app does not read these files.
- `Resonance - graduate preparation data/payers/` holds the payer manuals and bulletins supplied with the exercise. The Resonance exercise `.docx` and `.pdf` are also kept out of the repo.
- `Resonance - graduate preparation data/claim_processing_results.csv` is written by the workflow notebook.
