from tax import household_tax_estimate


def _run_case(
    *,
    lower_earner_earned_income: float,
    requested_dcfsa: float,
    number_of_children: int,
) -> float:
    no_benefit = household_tax_estimate(
        tax_mode="simple",
        filing_status="married_filing_jointly",
        state="IL",
        taxable_income_before_dcfsa=110000.0,
        wage_income=110000.0,
        self_employment_income=0.0,
        lower_earner_earned_income=lower_earner_earned_income,
        childcare_expenses=0.0,
        requested_dcfsa=0.0,
        number_of_children=number_of_children,
        simple_federal_rate=0.12,
        simple_state_rate=0.05,
        simple_payroll_rate=0.0765,
        taxable_income_adjustment=0.0,
    )
    with_benefit = household_tax_estimate(
        tax_mode="simple",
        filing_status="married_filing_jointly",
        state="IL",
        taxable_income_before_dcfsa=110000.0,
        wage_income=110000.0,
        self_employment_income=0.0,
        lower_earner_earned_income=lower_earner_earned_income,
        childcare_expenses=15000.0,
        requested_dcfsa=requested_dcfsa,
        number_of_children=number_of_children,
        simple_federal_rate=0.12,
        simple_state_rate=0.05,
        simple_payroll_rate=0.0765,
        taxable_income_adjustment=0.0,
    )
    assert with_benefit.total_taxes <= no_benefit.total_taxes
    savings_from_difference = no_benefit.total_taxes - with_benefit.total_taxes
    component_savings = with_benefit.dependent_care_fsa_tax_savings + with_benefit.dependent_care_credit
    assert abs(savings_from_difference - component_savings) < 1e-6
    return component_savings


def test_lower_earner_limit_reduces_dependent_care_benefit() -> None:
    low_income_savings = _run_case(
        lower_earner_earned_income=2000.0,
        requested_dcfsa=5000.0,
        number_of_children=2,
    )
    high_income_savings = _run_case(
        lower_earner_earned_income=60000.0,
        requested_dcfsa=5000.0,
        number_of_children=2,
    )
    assert high_income_savings > low_income_savings


def test_two_or_more_children_cap_exceeds_one_child_cap() -> None:
    one_child_savings = _run_case(
        lower_earner_earned_income=60000.0,
        requested_dcfsa=5000.0,
        number_of_children=1,
    )
    two_child_savings = _run_case(
        lower_earner_earned_income=60000.0,
        requested_dcfsa=5000.0,
        number_of_children=2,
    )
    assert two_child_savings >= one_child_savings
