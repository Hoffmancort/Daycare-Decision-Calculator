from __future__ import annotations

import math
from typing import Dict, List, Tuple

from assumptions import (
    DEPENDENT_CARE_CONFIG_2026,
    FEDERAL_BRACKETS_2026,
    PAYROLL_TAX_CONFIG_2026,
    STANDARD_DEDUCTION_2026,
    STATE_TAX_CONFIG_2026,
)
from models import TaxBreakdown


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(value, high))


def _progressive_tax(taxable_income: float, brackets: List[Tuple[float, float]]) -> float:
    income = max(0.0, taxable_income)
    tax = 0.0
    lower_bound = 0.0
    for upper_bound, rate in brackets:
        if income <= lower_bound:
            break
        bracket_income = min(income, upper_bound) - lower_bound
        if bracket_income > 0:
            tax += bracket_income * rate
        lower_bound = upper_bound
    return max(0.0, tax)


def _marginal_rate(taxable_income: float, brackets: List[Tuple[float, float]]) -> float:
    income = max(0.0, taxable_income)
    for upper_bound, rate in brackets:
        if income <= upper_bound:
            return rate
    return brackets[-1][1]


def federal_income_tax_detailed(taxable_income_after_deductions: float, filing_status: str) -> float:
    brackets = FEDERAL_BRACKETS_2026[filing_status]
    return _progressive_tax(taxable_income_after_deductions, brackets)


def state_income_tax_detailed(taxable_income: float, filing_status: str, state: str) -> float:
    state_code = state.upper()
    detailed = STATE_TAX_CONFIG_2026["detailed"]
    if state_code in detailed:
        state_cfg = detailed[state_code]
        state_type = state_cfg.get("type")
        if state_type == "none":
            return 0.0
        if state_type == "flat":
            return max(0.0, taxable_income) * float(state_cfg["rate"])
        if state_type == "progressive":
            brackets = state_cfg["brackets"][filing_status]
            return _progressive_tax(max(0.0, taxable_income), brackets)
    fallback = STATE_TAX_CONFIG_2026["fallback_effective_rates"].get(state_code, 0.04)
    return max(0.0, taxable_income) * fallback


def payroll_taxes_detailed(
    wage_income: float,
    self_employment_income: float,
    filing_status: str,
) -> Dict[str, float]:
    wage = max(0.0, wage_income)
    self_emp = max(0.0, self_employment_income)

    ss_employee_rate = PAYROLL_TAX_CONFIG_2026["social_security_employee_rate"]
    ss_employer_rate = PAYROLL_TAX_CONFIG_2026["social_security_employer_rate"]
    med_employee_rate = PAYROLL_TAX_CONFIG_2026["medicare_employee_rate"]
    med_employer_rate = PAYROLL_TAX_CONFIG_2026["medicare_employer_rate"]
    wage_base = PAYROLL_TAX_CONFIG_2026["social_security_wage_base"]
    addl_rate = PAYROLL_TAX_CONFIG_2026["additional_medicare_rate"]
    addl_threshold = PAYROLL_TAX_CONFIG_2026["additional_medicare_thresholds"][filing_status]
    se_factor = PAYROLL_TAX_CONFIG_2026["self_employment_net_earnings_factor"]

    # Self-employment taxes are computed on net earnings proxy, then charged at
    # both employee and employer portions to approximate SE tax burden.
    self_emp_net = self_emp * se_factor

    employee_ss_taxable = min(wage, wage_base)
    remaining_ss_base = max(0.0, wage_base - employee_ss_taxable)
    self_emp_ss_taxable = min(self_emp_net, remaining_ss_base)

    social_security = (
        employee_ss_taxable * ss_employee_rate
        + self_emp_ss_taxable * (ss_employee_rate + ss_employer_rate)
    )
    medicare = wage * med_employee_rate + self_emp_net * (med_employee_rate + med_employer_rate)
    additional_medicare = max(0.0, wage + self_emp_net - addl_threshold) * addl_rate
    total = social_security + medicare + additional_medicare

    return {
        "social_security_tax": social_security,
        "medicare_tax": medicare,
        "additional_medicare_tax": additional_medicare,
        "payroll_tax_total": total,
    }


def _dependent_care_credit_rate(agi: float) -> float:
    cfg = DEPENDENT_CARE_CONFIG_2026
    phaseout_start = cfg["credit_phaseout_start"]
    if agi <= phaseout_start:
        return cfg["credit_rate_max"]
    steps = math.floor((agi - phaseout_start) / cfg["credit_phaseout_step_income"])
    rate_drop = steps * cfg["credit_phaseout_step_rate"]
    return _clamp(cfg["credit_rate_max"] - rate_drop, cfg["credit_rate_min"], cfg["credit_rate_max"])


def _dependent_care_expense_cap(num_children: int) -> float:
    cfg = DEPENDENT_CARE_CONFIG_2026
    if num_children <= 1:
        return cfg["credit_expense_cap_one_child"]
    return cfg["credit_expense_cap_two_or_more"]


def _dependent_care_fsa_limit(filing_status: str) -> float:
    return DEPENDENT_CARE_CONFIG_2026["fsa_limit"][filing_status]


def estimate_combined_marginal_rate(
    tax_mode: str,
    filing_status: str,
    state: str,
    taxable_income_base: float,
    wage_income: float,
    simple_federal_rate: float,
    simple_state_rate: float,
    simple_payroll_rate: float,
) -> float:
    if tax_mode == "simple":
        return _clamp(simple_federal_rate + simple_state_rate + simple_payroll_rate, 0.0, 0.65)

    std_deduction = STANDARD_DEDUCTION_2026[filing_status]
    federal_taxable = max(0.0, taxable_income_base - std_deduction)
    federal_rate = _marginal_rate(federal_taxable, FEDERAL_BRACKETS_2026[filing_status])

    state_code = state.upper()
    detailed = STATE_TAX_CONFIG_2026["detailed"]
    if state_code in detailed:
        state_cfg = detailed[state_code]
        if state_cfg["type"] == "none":
            state_rate = 0.0
        elif state_cfg["type"] == "flat":
            state_rate = float(state_cfg["rate"])
        else:
            state_rate = _marginal_rate(max(0.0, taxable_income_base), state_cfg["brackets"][filing_status])
    else:
        state_rate = STATE_TAX_CONFIG_2026["fallback_effective_rates"].get(state_code, 0.04)

    wage_base = PAYROLL_TAX_CONFIG_2026["social_security_wage_base"]
    payroll_rate = PAYROLL_TAX_CONFIG_2026["medicare_employee_rate"]
    if wage_income < wage_base:
        payroll_rate += PAYROLL_TAX_CONFIG_2026["social_security_employee_rate"]
    addl_threshold = PAYROLL_TAX_CONFIG_2026["additional_medicare_thresholds"][filing_status]
    if wage_income > addl_threshold:
        payroll_rate += PAYROLL_TAX_CONFIG_2026["additional_medicare_rate"]

    return _clamp(federal_rate + state_rate + payroll_rate, 0.0, 0.65)


def household_tax_estimate(
    *,
    tax_mode: str,
    filing_status: str,
    state: str,
    taxable_income_before_dcfsa: float,
    wage_income: float,
    self_employment_income: float,
    lower_earner_earned_income: float,
    childcare_expenses: float,
    requested_dcfsa: float,
    number_of_children: int,
    simple_federal_rate: float,
    simple_state_rate: float,
    simple_payroll_rate: float,
    taxable_income_adjustment: float = 0.0,
) -> TaxBreakdown:
    taxable_base = max(0.0, taxable_income_before_dcfsa)
    wage_income = max(0.0, wage_income)
    self_emp_income = max(0.0, self_employment_income)
    childcare_expenses = max(0.0, childcare_expenses)
    lower_earner_limit = max(0.0, lower_earner_earned_income)
    requested_dcfsa = max(0.0, requested_dcfsa)

    # Dependent-care FSA is capped by statutory limit, childcare spend, and
    # lower-earner earned income (earned-income limitation).
    dcfsa_limit = _dependent_care_fsa_limit(filing_status)
    dcfsa_used = min(requested_dcfsa, dcfsa_limit, childcare_expenses, lower_earner_limit)

    expense_cap = _dependent_care_expense_cap(number_of_children)
    credit_eligible_expenses = max(
        0.0,
        min(childcare_expenses, expense_cap, lower_earner_limit) - dcfsa_used,
    )
    credit_rate = _dependent_care_credit_rate(taxable_base)

    def compute_tax_components(
        taxable_income_for_income_taxes: float,
        wage_for_payroll: float,
        self_emp_for_payroll: float,
        federal_credit: float,
    ) -> Dict[str, float]:
        if tax_mode == "simple":
            income_tax_base = max(0.0, taxable_income_for_income_taxes)
            federal_before_credit = income_tax_base * simple_federal_rate
            federal_tax = max(0.0, federal_before_credit - federal_credit)
            state_tax = income_tax_base * simple_state_rate
            payroll_total = max(0.0, wage_for_payroll + self_emp_for_payroll) * simple_payroll_rate
            social_security = payroll_total * 0.81
            medicare = payroll_total * 0.19
            additional_medicare = 0.0
            return {
                "federal_tax": federal_tax,
                "state_tax": state_tax,
                "payroll_tax_total": payroll_total,
                "social_security_tax": social_security,
                "medicare_tax": medicare,
                "additional_medicare_tax": additional_medicare,
            }

        taxable_income_adjusted = max(
            0.0,
            taxable_income_for_income_taxes + taxable_income_adjustment,
        )
        federal_taxable = max(0.0, taxable_income_adjusted - STANDARD_DEDUCTION_2026[filing_status])
        federal_before_credit = federal_income_tax_detailed(federal_taxable, filing_status)
        federal_tax = max(0.0, federal_before_credit - federal_credit)
        state_tax = state_income_tax_detailed(taxable_income_adjusted, filing_status, state)
        payroll = payroll_taxes_detailed(wage_for_payroll, self_emp_for_payroll, filing_status)
        return {
            "federal_tax": federal_tax,
            "state_tax": state_tax,
            "payroll_tax_total": payroll["payroll_tax_total"],
            "social_security_tax": payroll["social_security_tax"],
            "medicare_tax": payroll["medicare_tax"],
            "additional_medicare_tax": payroll["additional_medicare_tax"],
        }

    baseline = compute_tax_components(
        taxable_income_for_income_taxes=taxable_base,
        wage_for_payroll=wage_income,
        self_emp_for_payroll=self_emp_income,
        federal_credit=0.0,
    )
    with_dcfsa_no_credit = compute_tax_components(
        taxable_income_for_income_taxes=max(0.0, taxable_base - dcfsa_used),
        wage_for_payroll=max(0.0, wage_income - dcfsa_used),
        self_emp_for_payroll=self_emp_income,
        federal_credit=0.0,
    )
    # Credit is applied only to eligible expenses not already used for DCFSA.
    with_full = compute_tax_components(
        taxable_income_for_income_taxes=max(0.0, taxable_base - dcfsa_used),
        wage_for_payroll=max(0.0, wage_income - dcfsa_used),
        self_emp_for_payroll=self_emp_income,
        federal_credit=credit_eligible_expenses * credit_rate,
    )

    baseline_total = baseline["federal_tax"] + baseline["state_tax"] + baseline["payroll_tax_total"]
    with_dcfsa_total = (
        with_dcfsa_no_credit["federal_tax"]
        + with_dcfsa_no_credit["state_tax"]
        + with_dcfsa_no_credit["payroll_tax_total"]
    )
    with_full_total = with_full["federal_tax"] + with_full["state_tax"] + with_full["payroll_tax_total"]

    dcfsa_savings = max(0.0, baseline_total - with_dcfsa_total)
    credit_savings = max(0.0, with_dcfsa_total - with_full_total)

    return TaxBreakdown(
        federal_income_tax=with_full["federal_tax"],
        state_income_tax=with_full["state_tax"],
        payroll_tax=with_full["payroll_tax_total"],
        social_security_tax=with_full["social_security_tax"],
        medicare_tax=with_full["medicare_tax"],
        additional_medicare_tax=with_full["additional_medicare_tax"],
        dependent_care_fsa_tax_savings=dcfsa_savings,
        dependent_care_credit=credit_savings,
        total_taxes=with_full_total,
    )
