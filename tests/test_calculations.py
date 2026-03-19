from calculations import run_calculations
from models import AppInputs


def test_run_calculations_returns_all_scenarios() -> None:
    inputs = AppInputs()
    outputs = run_calculations(inputs)
    assert set(outputs.scenario_results.keys()) == {"A", "B", "C", "D"}
    assert set(outputs.scenario_projections.keys()) == {"A", "B", "C", "D"}
    assert outputs.winner_scenario in {"A", "B", "C", "D"}


def test_handles_zero_income_spouse_and_high_daycare() -> None:
    inputs = AppInputs()
    inputs.spouse_b.gross_annual_salary = 0.0
    inputs.spouse_b.bonus_variable_comp = 0.0
    inputs.spouse_b.self_employment_income = 0.0
    inputs.childcare.daycare_tuition_per_child = 50000.0
    inputs.childcare.daycare_months_per_year = 12.0
    outputs = run_calculations(inputs)
    scenario_a = outputs.scenario_results["A"]
    assert scenario_a.childcare_cost > 0.0
    assert scenario_a.annual_after_tax_household_cash_flow < 0.0


def test_supports_self_employment_income() -> None:
    inputs = AppInputs()
    inputs.spouse_a.self_employment_income = 20000.0
    inputs.spouse_a.is_self_employed = True
    outputs = run_calculations(inputs)
    scenario_a = outputs.scenario_results["A"]
    assert scenario_a.annual_gross_income > 0.0
    assert scenario_a.payroll_taxes_paid >= 0.0


def test_partial_year_daycare_and_hybrid_scaling() -> None:
    inputs = AppInputs()
    inputs.childcare.daycare_tuition_per_child = 12000.0
    inputs.childcare.meal_fees = 1200.0
    inputs.childcare.daycare_months_per_year = 6.0
    inputs.hybrid.spouse_a_work_fraction = 0.5
    inputs.hybrid.spouse_b_work_fraction = 0.8
    inputs.hybrid.childcare_paid_fraction = 0.4
    inputs.hybrid.daycare_months = 5.0
    outputs = run_calculations(inputs)
    scenario_a = outputs.scenario_results["A"]
    scenario_d = outputs.scenario_results["D"]
    assert scenario_a.childcare_cost > 0.0
    assert scenario_d.childcare_cost < scenario_a.childcare_cost


def test_childcare_cost_zero_when_no_children() -> None:
    inputs = AppInputs()
    inputs.household.number_of_children = 0
    inputs.household.child_ages = []
    outputs = run_calculations(inputs)
    assert outputs.scenario_results["A"].childcare_cost == 0.0
