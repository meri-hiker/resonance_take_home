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
├── Task_README.md, billing_basics.md, denial_codes.md
```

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
- `Resonance - graduate preparation data/payers/` holds the payer manuals and bulletins supplied with the exercise. The Resonance exercise `.docx` and `.pdf` are also kept out of the repo.
- `Resonance - graduate preparation data/claim_processing_results.csv` is written by the workflow notebook.
