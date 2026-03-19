from calculations import run_calculations
from models import AppInputs


def test_break_even_outputs_non_negative() -> None:
    inputs = AppInputs()
    outputs = run_calculations(inputs)
    assert outputs.break_even.break_even_daycare_cost >= 0.0
    assert outputs.break_even.break_even_second_earner_salary >= 0.0
    assert outputs.break_even.break_even_hourly_wage >= 0.0


def test_break_even_hourly_matches_salary_scale() -> None:
    inputs = AppInputs()
    outputs = run_calculations(inputs)
    salary = outputs.break_even.break_even_second_earner_salary
    hourly = outputs.break_even.break_even_hourly_wage
    if salary == 0.0:
        assert hourly == 0.0
    else:
        assert abs((salary / 2080.0) - hourly) < 1e-6
