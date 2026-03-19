from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List, Optional

from assumptions import DISCLAIMER_TEXT
from models import AppInputs, ScenarioProjection, ScenarioResult

LAST_SCENARIO_FILE = Path(".last_scenario.json")


def safe_divide(numerator: float, denominator: float, default: float = 0.0) -> float:
    if abs(denominator) < 1e-12:
        return default
    return numerator / denominator


def format_currency(value: float) -> str:
    return f"${value:,.0f}"


def format_percent(value: float) -> str:
    return f"{value * 100:.1f}%"


def validate_inputs(inputs: AppInputs) -> List[str]:
    issues: List[str] = []
    if inputs.household.number_of_children < 0:
        issues.append("Number of children cannot be negative.")
    if inputs.household.years_to_model < 1:
        issues.append("Years to model must be at least 1.")

    for label, value in (
        ("Spouse A work fraction", inputs.hybrid.spouse_a_work_fraction),
        ("Spouse B work fraction", inputs.hybrid.spouse_b_work_fraction),
        ("Hybrid childcare paid fraction", inputs.hybrid.childcare_paid_fraction),
    ):
        if value < 0 or value > 1:
            issues.append(f"{label} must be between 0 and 1.")

    if inputs.childcare.daycare_months_per_year < 0 or inputs.childcare.daycare_months_per_year > 12:
        issues.append("Daycare months per year must be between 0 and 12.")
    if inputs.hybrid.daycare_months < 0 or inputs.hybrid.daycare_months > 12:
        issues.append("Hybrid daycare months must be between 0 and 12.")
    if inputs.household.tax_mode not in ("simple", "detailed"):
        issues.append("Tax mode must be simple or detailed.")

    return issues


def scenario_to_json_string(inputs: AppInputs) -> str:
    return json.dumps(inputs.to_dict(), indent=2)


def scenario_from_json_string(raw: str) -> AppInputs:
    data = json.loads(raw)
    return AppInputs.from_dict(data)


def save_scenario_to_json(inputs: AppInputs, path: str) -> Path:
    target = Path(path).expanduser().resolve()
    target.write_text(scenario_to_json_string(inputs), encoding="utf-8")
    return target


def load_scenario_from_json(path: str) -> AppInputs:
    source = Path(path).expanduser().resolve()
    raw = source.read_text(encoding="utf-8")
    return scenario_from_json_string(raw)


def persist_last_scenario(inputs: AppInputs, path: Path = LAST_SCENARIO_FILE) -> None:
    path.write_text(scenario_to_json_string(inputs), encoding="utf-8")


def load_last_scenario(path: Path = LAST_SCENARIO_FILE) -> Optional[AppInputs]:
    if not path.exists():
        return None
    try:
        return scenario_from_json_string(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError, TypeError, ValueError):
        return None


def _runner_up_scenario(
    winner_scenario: str,
    scenario_projections: Dict[str, ScenarioProjection],
) -> str:
    ranked = sorted(scenario_projections.items(), key=lambda item: item[1].cumulative_total, reverse=True)
    for key, _ in ranked:
        if key != winner_scenario:
            return key
    return winner_scenario


def _top_hidden_driver_phrases(winner: ScenarioResult, runner_up: ScenarioResult) -> List[str]:
    deltas = {
        "childcare cost": runner_up.childcare_cost - winner.childcare_cost,
        "work-related costs": runner_up.work_related_cost_burden - winner.work_related_cost_burden,
        "employer benefits retained": winner.retained_employer_benefits - runner_up.retained_employer_benefits,
        "career-effect penalty": runner_up.long_term_career_penalty - winner.long_term_career_penalty,
        "daycare tax savings": winner.daycare_tax_savings - runner_up.daycare_tax_savings,
        "household outsourcing savings": winner.household_outsourcing_savings - runner_up.household_outsourcing_savings,
    }
    ranked = sorted(deltas.items(), key=lambda item: abs(item[1]), reverse=True)
    top = []
    for name, value in ranked[:3]:
        if value > 0:
            top.append(f"lower {name}")
        elif value < 0:
            top.append(f"higher {name}")
        else:
            top.append(f"similar {name}")
    return top


def generate_decision_summary(
    *,
    winner_scenario: str,
    scenario_results: Dict[str, ScenarioResult],
    scenario_projections: Dict[str, ScenarioProjection],
    sensitivity_table: List[Dict[str, float]],
) -> str:
    winner = scenario_results[winner_scenario]
    runner_up_key = _runner_up_scenario(winner_scenario, scenario_projections)
    runner_up = scenario_results[runner_up_key]

    annual_delta = winner.annual_after_tax_household_cash_flow - runner_up.annual_after_tax_household_cash_flow
    monthly_delta = annual_delta / 12.0
    top_assumptions = [row["variable"] for row in sensitivity_table[:3]] if sensitivity_table else []
    hidden_factors = _top_hidden_driver_phrases(winner, runner_up)

    assumptions_text = ", ".join(top_assumptions) if top_assumptions else "key tax and cost assumptions"
    hidden_text = ", ".join(hidden_factors) if hidden_factors else "net cash-flow differences"

    return (
        f"{winner.scenario_name} is financially strongest by cumulative cash flow over the selected years and leads {runner_up.scenario_name} "
        f"by about {format_currency(annual_delta)} per year ({format_currency(monthly_delta)} per month). "
        f"The most influential assumptions are {assumptions_text}. "
        f"Hidden drivers include {hidden_text}. "
        f"Non-financial preferences still matter, and this tool is an estimate. {DISCLAIMER_TEXT}"
    )
