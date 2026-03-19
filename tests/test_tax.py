from tax import (
    federal_income_tax_detailed,
    household_tax_estimate,
    payroll_taxes_detailed,
    state_income_tax_detailed,
)


def test_federal_income_tax_detailed_basic_progressive() -> None:
    tax_low = federal_income_tax_detailed(20000.0, "single")
    tax_high = federal_income_tax_detailed(120000.0, "single")
    assert tax_low > 0
    assert tax_high > tax_low


def test_state_tax_detailed_il_flat_and_tx_none() -> None:
    taxable_income = 100000.0
    il_tax = state_income_tax_detailed(taxable_income, "married_filing_jointly", "IL")
    tx_tax = state_income_tax_detailed(taxable_income, "married_filing_jointly", "TX")
    assert round(il_tax, 2) == round(taxable_income * 0.0495, 2)
    assert tx_tax == 0.0


def test_payroll_taxes_additional_medicare_trigger() -> None:
    high_income = payroll_taxes_detailed(
        wage_income=300000.0,
        self_employment_income=0.0,
        filing_status="single",
    )
    lower_income = payroll_taxes_detailed(
        wage_income=150000.0,
        self_employment_income=0.0,
        filing_status="single",
    )
    assert high_income["additional_medicare_tax"] > 0.0
    assert lower_income["additional_medicare_tax"] == 0.0


def test_household_tax_estimate_simple_mode() -> None:
    result = household_tax_estimate(
        tax_mode="simple",
        filing_status="married_filing_jointly",
        state="IL",
        taxable_income_before_dcfsa=100000.0,
        wage_income=100000.0,
        self_employment_income=0.0,
        lower_earner_earned_income=50000.0,
        childcare_expenses=12000.0,
        requested_dcfsa=5000.0,
        number_of_children=2,
        simple_federal_rate=0.12,
        simple_state_rate=0.05,
        simple_payroll_rate=0.0765,
        taxable_income_adjustment=0.0,
    )
    assert result.total_taxes > 0.0
    assert result.dependent_care_fsa_tax_savings >= 0.0
