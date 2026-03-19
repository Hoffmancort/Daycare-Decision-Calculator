from calculations import run_calculations
from models import AppInputs


def test_decision_summary_contains_required_elements() -> None:
    outputs = run_calculations(AppInputs())
    summary = outputs.decision_summary.lower()
    assert "financially strongest" in summary
    assert "per year" in summary
    assert "per month" in summary
    assert "non-financial preferences still matter" in summary
