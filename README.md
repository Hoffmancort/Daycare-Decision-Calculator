# Daycare Decision Calculator

Production-quality, local-first Streamlit app for comparing household childcare/work scenarios with tax and long-term career impact estimates.

## What It Does
- Compares four scenarios:
  - `A`: both spouses work + daycare
  - `B`: spouse A stays home
  - `C`: spouse B stays home
  - `D`: custom part-time / hybrid
- Models:
  - federal/state/payroll taxes (`simple` and `detailed` modes)
  - Social Security, Medicare, Additional Medicare threshold logic
  - dependent-care FSA and child/dependent-care credit coordination (no double counting)
  - work-related costs, employer benefits, household production values, and career penalties
- Produces annual and monthly outputs, multi-year cumulative comparisons, and break-even values.

## Project Structure
- `app.py` Streamlit UI
- `calculations.py` Scenario engine, projection logic, and break-even
- `tax.py` Tax estimation logic
- `models.py` Typed dataclasses for inputs/outputs
- `assumptions.py` 2026 config and defaults
- `utils.py` Validation, formatting, persistence, summary helpers
- `tests/` Unit tests
- `sample_scenario.json` Example scenario

## Setup (Windows PowerShell)
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

## Run
```powershell
streamlit run app.py
```

## Run Tests
```powershell
pytest -q
```

## Scenario Persistence
- The app auto-persists the current scenario to `.last_scenario.json`.

## Important Notes
- This tool provides financial estimates only and is **not** tax, legal, or investment advice.
- Tax outcomes vary by jurisdiction and personal circumstances.
- Use a licensed tax professional for filing decisions.
