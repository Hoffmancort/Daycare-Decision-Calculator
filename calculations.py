from __future__ import annotations

from typing import Dict, List, Tuple

import numpy as np
import pandas as pd

from assumptions import (
    COMMUTE_TIME_VALUE_PER_HOUR,
    FULL_TIME_HOURS_PER_YEAR,
    SCENARIO_NAMES,
    SENSITIVITY_DEFAULT_SWINGS,
    VEHICLE_DEPRECIATION_CURVE,
    VEHICLE_MAINTENANCE_BASE_ANNUAL,
    VEHICLE_MAINTENANCE_CURVE,
    VEHICLE_OTHER_AUTO_BASE_ANNUAL,
    VEHICLE_OTHER_AUTO_CURVE,
)
from models import (
    AppInputs,
    BreakEvenResult,
    CalculationOutputs,
    ProjectionYearResult,
    ScenarioProjection,
    ScenarioResult,
    TaxBreakdown,
)
from tax import household_tax_estimate
from utils import generate_decision_summary


def _clamp(value: float, lower: float = 0.0, upper: float = 1.0) -> float:
    return max(lower, min(value, upper))


def _year_growth(rate: float, year: int) -> float:
    return float(np.power(1.0 + rate, max(0, year - 1)))


def _clone_inputs(inputs: AppInputs) -> AppInputs:
    return AppInputs.from_dict(inputs.to_dict())


def _rate_from_age_curve(age_years: int, curve: List[Tuple[int, float]]) -> float:
    for max_age, rate in curve:
        if age_years <= max_age:
            return rate
    return curve[-1][1] if curve else 0.0


def estimate_commute_breakdown(costs, reference_year: int = 2026) -> Dict[str, float]:
    annual_miles = max(0.0, float(costs.commute_miles_per_week)) * 52.0
    commute_time_cost = max(0.0, float(costs.commute_time_hours_per_week)) * 52.0 * COMMUTE_TIME_VALUE_PER_HOUR
    parking_tolls_transit = max(0.0, float(costs.parking_tolls_transit))

    basic_cost_per_mile = max(0.0, float(costs.commute_cost_per_mile))

    vehicle_year = int(max(1900, min(reference_year + 1, getattr(costs, "vehicle_year", reference_year))))
    vehicle_age = max(0, reference_year - vehicle_year)
    vehicle_value = max(0.0, float(getattr(costs, "vehicle_value", 0.0)))
    mpg = max(1.0, float(getattr(costs, "vehicle_mpg", 1.0)))
    fuel_cost_per_gallon = max(0.0, float(getattr(costs, "fuel_cost_per_gallon", 0.0)))
    fuel_component_per_mile = fuel_cost_per_gallon / mpg

    depreciation_rate = _rate_from_age_curve(vehicle_age, VEHICLE_DEPRECIATION_CURVE)
    maintenance_rate = _rate_from_age_curve(vehicle_age, VEHICLE_MAINTENANCE_CURVE)
    other_auto_rate = _rate_from_age_curve(vehicle_age, VEHICLE_OTHER_AUTO_CURVE)

    auto_depreciation_annual = vehicle_value * depreciation_rate
    auto_maintenance_annual = (vehicle_value * maintenance_rate) + VEHICLE_MAINTENANCE_BASE_ANNUAL
    auto_other_annual = (vehicle_value * other_auto_rate) + VEHICLE_OTHER_AUTO_BASE_ANNUAL

    auto_depreciation_per_mile = (auto_depreciation_annual / annual_miles) if annual_miles > 0 else 0.0
    auto_maintenance_per_mile = (auto_maintenance_annual / annual_miles) if annual_miles > 0 else 0.0
    auto_other_per_mile = (auto_other_annual / annual_miles) if annual_miles > 0 else 0.0

    use_advanced = bool(getattr(costs, "use_advanced_commute_costs", False))
    auto_depreciation_enabled = bool(getattr(costs, "auto_depreciation_estimate", True))
    auto_maintenance_enabled = bool(getattr(costs, "auto_maintenance_estimate", True))
    auto_other_enabled = bool(getattr(costs, "auto_other_auto_estimate", True))

    selected_depreciation_per_mile = (
        auto_depreciation_per_mile
        if auto_depreciation_enabled
        else max(0.0, float(getattr(costs, "depreciation_cost_per_mile", 0.0)))
    )
    selected_maintenance_per_mile = (
        auto_maintenance_per_mile
        if auto_maintenance_enabled
        else max(0.0, float(getattr(costs, "maintenance_cost_per_mile", 0.0)))
    )
    selected_other_per_mile = (
        auto_other_per_mile
        if auto_other_enabled
        else max(0.0, float(getattr(costs, "other_auto_cost_per_mile", 0.0)))
    )

    insurance_annual = max(0.0, float(getattr(costs, "insurance_cost_monthly", 0.0))) * 12.0
    advanced_per_mile = (
        fuel_component_per_mile
        + selected_depreciation_per_mile
        + selected_maintenance_per_mile
        + selected_other_per_mile
    )
    effective_cost_per_mile = advanced_per_mile if use_advanced else basic_cost_per_mile
    annual_mileage_cost = annual_miles * effective_cost_per_mile
    annual_insurance_cost = insurance_annual if use_advanced else 0.0
    annual_commute_cost = annual_mileage_cost + annual_insurance_cost + commute_time_cost + parking_tolls_transit

    return {
        "annual_miles": annual_miles,
        "vehicle_age_years": float(vehicle_age),
        "fuel_component_per_mile": fuel_component_per_mile,
        "auto_depreciation_per_mile": auto_depreciation_per_mile,
        "auto_maintenance_per_mile": auto_maintenance_per_mile,
        "auto_other_per_mile": auto_other_per_mile,
        "selected_depreciation_per_mile": selected_depreciation_per_mile,
        "selected_maintenance_per_mile": selected_maintenance_per_mile,
        "selected_other_per_mile": selected_other_per_mile,
        "effective_cost_per_mile": effective_cost_per_mile,
        "annual_mileage_cost": annual_mileage_cost,
        "annual_insurance_cost": annual_insurance_cost,
        "annual_time_cost": commute_time_cost,
        "annual_parking_tolls_transit": parking_tolls_transit,
        "annual_commute_cost": annual_commute_cost,
    }


def _scenario_controls(inputs: AppInputs) -> Dict[str, Dict[str, float]]:
    return {
        "A": {
            "spouse_a_work_fraction": 1.0,
            "spouse_b_work_fraction": 1.0,
            "childcare_paid_fraction": 1.0,
            "daycare_months": inputs.childcare.daycare_months_per_year,
            "override_a": inputs.spouse_a.earned_income_override,
            "override_b": inputs.spouse_b.earned_income_override,
        },
        "B": {
            "spouse_a_work_fraction": 0.0,
            "spouse_b_work_fraction": 1.0,
            "childcare_paid_fraction": 0.0,
            "daycare_months": 0.0,
            "override_a": inputs.spouse_a.earned_income_override,
            "override_b": inputs.spouse_b.earned_income_override,
        },
        "C": {
            "spouse_a_work_fraction": 1.0,
            "spouse_b_work_fraction": 0.0,
            "childcare_paid_fraction": 0.0,
            "daycare_months": 0.0,
            "override_a": inputs.spouse_a.earned_income_override,
            "override_b": inputs.spouse_b.earned_income_override,
        },
        "D": {
            "spouse_a_work_fraction": _clamp(inputs.hybrid.spouse_a_work_fraction),
            "spouse_b_work_fraction": _clamp(inputs.hybrid.spouse_b_work_fraction),
            "childcare_paid_fraction": _clamp(inputs.hybrid.childcare_paid_fraction),
            "daycare_months": _clamp(inputs.hybrid.daycare_months / 12.0, 0.0, 1.0) * 12.0,
            "override_a": (
                inputs.hybrid.spouse_a_earned_income_override
                if inputs.hybrid.spouse_a_earned_income_override is not None
                else inputs.spouse_a.earned_income_override
            ),
            "override_b": (
                inputs.hybrid.spouse_b_earned_income_override
                if inputs.hybrid.spouse_b_earned_income_override is not None
                else inputs.spouse_b.earned_income_override
            ),
        },
    }


def _spouse_year_values(spouse, work_fraction: float, year: int, inflation_rate: float) -> Dict[str, float]:
    growth = _year_growth(spouse.annual_raise_assumption, year)
    inflation = _year_growth(inflation_rate, year)

    wage_income = (spouse.gross_annual_salary + spouse.bonus_variable_comp) * growth
    self_employment_income = spouse.self_employment_income * growth
    wage_income *= work_fraction
    self_employment_income *= work_fraction
    gross_income = wage_income + self_employment_income

    retirement_contribution = wage_income * spouse.retirement_contribution_pct
    health_insurance_payroll_deduction = spouse.health_insurance_payroll_deduction * work_fraction * inflation
    hsa_fsa = spouse.hsa_fsa_contributions * work_fraction * inflation
    dependent_care_fsa = spouse.dependent_care_fsa_contribution * work_fraction

    eligible_for_match = min(retirement_contribution, wage_income * spouse.employer_match_cap)
    employer_match_value = eligible_for_match * spouse.employer_retirement_match_pct
    employer_override = spouse.annual_employer_benefit_value_override * work_fraction * inflation

    earned_income_for_limits = (
        spouse.earned_income_override if spouse.earned_income_override is not None else gross_income
    )

    return {
        "wage_income": wage_income,
        "self_employment_income": self_employment_income,
        "gross_income": gross_income,
        "retirement_contribution": retirement_contribution,
        "health_insurance_payroll_deduction": health_insurance_payroll_deduction,
        "hsa_fsa_contribution": hsa_fsa,
        "dependent_care_fsa_contribution": dependent_care_fsa,
        "employer_match_value": employer_match_value,
        "employer_override_benefit_value": employer_override,
        "earned_income_for_limits": max(0.0, earned_income_for_limits),
    }


def _work_related_cost(costs, work_fraction: float, year: int, inflation_rate: float, reference_year: int) -> float:
    inflation = _year_growth(inflation_rate, year)
    commute = estimate_commute_breakdown(costs, reference_year=reference_year)
    annual_total = (
        commute["annual_commute_cost"]
        + costs.work_wardrobe
        + costs.lunches_meals
        + costs.licenses_dues
        + costs.extra_convenience_spending
        + costs.extra_outsourced_household_services
    )
    return max(0.0, annual_total * work_fraction * inflation)


def _childcare_cost(
    inputs: AppInputs,
    childcare_paid_fraction: float,
    daycare_months: float,
    year: int,
) -> float:
    if childcare_paid_fraction <= 0.0 or daycare_months <= 0.0:
        return 0.0
    num_children = max(0, inputs.household.number_of_children)
    if num_children == 0:
        return 0.0
    inflation = _year_growth(inputs.childcare.expected_childcare_inflation, year)
    time_factor = _clamp(daycare_months / 12.0, 0.0, 1.0)
    paid_factor = _clamp(childcare_paid_fraction, 0.0, 1.0)
    scale = paid_factor * time_factor
    return max(
        0.0,
        (
            # Tuition input is treated as total cost across all children.
            inputs.childcare.daycare_tuition_per_child
            + inputs.childcare.registration_fees
            + inputs.childcare.annual_supply_fees
            + inputs.childcare.meal_fees
            + inputs.childcare.transportation_cost
            + inputs.childcare.late_fee_estimate
            + inputs.childcare.backup_care_babysitter_cost
            + inputs.childcare.school_break_summer_care_cost
        )
        * scale
        * inflation,
    )


def _stay_home_value(inputs: AppInputs, work_fraction_a: float, work_fraction_b: float, year: int) -> float:
    annual_base = (
        inputs.stay_home_values.childcare_personally_provided_value
        + inputs.stay_home_values.extra_household_labor_value
        + inputs.stay_home_values.reduction_outsourced_cleaning
        + inputs.stay_home_values.reduction_food_delivery_takeout
        + inputs.stay_home_values.flexibility_emergency_coverage_value
        + (inputs.stay_home_values.custom_monthly_household_savings_if_stay_home * 12.0)
    )
    non_work_fraction = _clamp((1.0 - work_fraction_a) + (1.0 - work_fraction_b), 0.0, 1.0)
    inflation = _year_growth(inputs.household.inflation_rate, year)
    return annual_base * non_work_fraction * inflation


def _career_penalty(
    inputs: AppInputs,
    potential_a: float,
    potential_b: float,
    work_fraction_a: float,
    work_fraction_b: float,
    year: int,
) -> float:
    # Percent-based career penalty applies to foregone earning potential from
    # reduced workforce participation; fixed components capture retirement and
    # long-run earning proxies.
    penalty_pct = (
        inputs.career_effects.expected_reentry_wage_penalty_pct
        + inputs.career_effects.probability_adjusted_promotion_loss
        + inputs.career_effects.skill_depreciation_penalty
    )
    pct_component = (potential_a * (1.0 - work_fraction_a) + potential_b * (1.0 - work_fraction_b)) * penalty_pct
    fixed_component = (
        inputs.career_effects.retirement_contribution_loss
        + inputs.career_effects.social_security_lifetime_earnings_impact_proxy
        + inputs.career_effects.custom_career_penalty_annual_amount
    ) * ((1.0 - work_fraction_a) + (1.0 - work_fraction_b))

    years_out = max(0, inputs.career_effects.years_out_of_workforce)
    years_factor = 1.0 if year <= years_out else 0.6
    inflation = _year_growth(inputs.household.inflation_rate, year)
    return max(0.0, (pct_component + fixed_component) * years_factor * inflation)


def _scale_tax_breakdown(breakdown: TaxBreakdown, multiplier: float) -> TaxBreakdown:
    if abs(multiplier - 1.0) < 1e-12:
        return breakdown
    multiplier = max(0.0, multiplier)
    return TaxBreakdown(
        federal_income_tax=breakdown.federal_income_tax * multiplier,
        state_income_tax=breakdown.state_income_tax * multiplier,
        payroll_tax=breakdown.payroll_tax * multiplier,
        social_security_tax=breakdown.social_security_tax * multiplier,
        medicare_tax=breakdown.medicare_tax * multiplier,
        additional_medicare_tax=breakdown.additional_medicare_tax * multiplier,
        dependent_care_fsa_tax_savings=breakdown.dependent_care_fsa_tax_savings * multiplier,
        dependent_care_credit=breakdown.dependent_care_credit * multiplier,
        total_taxes=breakdown.total_taxes * multiplier,
    )


def _evaluate_scenario_year(
    inputs: AppInputs,
    scenario_key: str,
    year: int,
    tax_liability_multiplier: float = 1.0,
) -> ScenarioResult:
    controls = _scenario_controls(inputs)[scenario_key]
    work_fraction_a = controls["spouse_a_work_fraction"]
    work_fraction_b = controls["spouse_b_work_fraction"]
    childcare_paid_fraction = controls["childcare_paid_fraction"]
    daycare_months = controls["daycare_months"]

    spouse_a_values = _spouse_year_values(inputs.spouse_a, work_fraction_a, year, inputs.household.inflation_rate)
    spouse_b_values = _spouse_year_values(inputs.spouse_b, work_fraction_b, year, inputs.household.inflation_rate)
    spouse_a_potential = _spouse_year_values(inputs.spouse_a, 1.0, year, inputs.household.inflation_rate)
    spouse_b_potential = _spouse_year_values(inputs.spouse_b, 1.0, year, inputs.household.inflation_rate)

    if controls["override_a"] is not None:
        spouse_a_values["earned_income_for_limits"] = max(0.0, float(controls["override_a"]))
    if controls["override_b"] is not None:
        spouse_b_values["earned_income_for_limits"] = max(0.0, float(controls["override_b"]))

    annual_gross_income = spouse_a_values["gross_income"] + spouse_b_values["gross_income"]
    total_wage_income = spouse_a_values["wage_income"] + spouse_b_values["wage_income"]
    total_self_employment_income = (
        spouse_a_values["self_employment_income"] + spouse_b_values["self_employment_income"]
    )
    taxable_income_before_dcfsa = max(
        0.0,
        annual_gross_income
        - spouse_a_values["retirement_contribution"]
        - spouse_b_values["retirement_contribution"]
        - spouse_a_values["health_insurance_payroll_deduction"]
        - spouse_b_values["health_insurance_payroll_deduction"]
        - spouse_a_values["hsa_fsa_contribution"]
        - spouse_b_values["hsa_fsa_contribution"],
    )

    requested_dcfsa = 0.0
    if inputs.benefits.dependent_care_fsa_availability:
        requested_dcfsa = (
            spouse_a_values["dependent_care_fsa_contribution"] + spouse_b_values["dependent_care_fsa_contribution"]
        )

    childcare_cost = _childcare_cost(
        inputs=inputs,
        childcare_paid_fraction=childcare_paid_fraction,
        daycare_months=daycare_months,
        year=year,
    )
    lower_earner_earned_income = min(
        spouse_a_values["earned_income_for_limits"],
        spouse_b_values["earned_income_for_limits"],
    )

    tax_breakdown = household_tax_estimate(
        tax_mode=inputs.household.tax_mode,
        filing_status=inputs.household.filing_status,
        state=inputs.household.state,
        taxable_income_before_dcfsa=taxable_income_before_dcfsa,
        wage_income=total_wage_income,
        self_employment_income=total_self_employment_income,
        lower_earner_earned_income=lower_earner_earned_income,
        childcare_expenses=childcare_cost,
        requested_dcfsa=requested_dcfsa,
        number_of_children=inputs.household.number_of_children,
        simple_federal_rate=inputs.tax_settings.simple_federal_rate,
        simple_state_rate=inputs.tax_settings.simple_state_rate,
        simple_payroll_rate=inputs.tax_settings.simple_payroll_rate,
        taxable_income_adjustment=inputs.tax_settings.taxable_income_adjustment,
    )
    tax_breakdown = _scale_tax_breakdown(tax_breakdown, tax_liability_multiplier)

    projection_year = int(inputs.household.tax_year + max(0, year - 1))
    work_related_costs = _work_related_cost(
        inputs.work_costs_a,
        work_fraction_a,
        year,
        inputs.household.inflation_rate,
        projection_year,
    )
    work_related_costs += _work_related_cost(
        inputs.work_costs_b,
        work_fraction_b,
        year,
        inputs.household.inflation_rate,
        projection_year,
    )

    shared_benefit_annual_value = (
        inputs.benefits.pension_accrual_value
        + inputs.benefits.stock_comp_bonus_value
        + inputs.benefits.life_disability_insurance_value
        + inputs.benefits.pto_value
        + inputs.benefits.paid_parental_leave_value
        + inputs.benefits.other_employer_benefits
    ) * _year_growth(inputs.household.inflation_rate, year)
    retained_shared_benefits = shared_benefit_annual_value * ((work_fraction_a + work_fraction_b) / 2.0)
    retained_employer_benefits = (
        retained_shared_benefits
        + spouse_a_values["employer_match_value"]
        + spouse_b_values["employer_match_value"]
        + spouse_a_values["employer_override_benefit_value"]
        + spouse_b_values["employer_override_benefit_value"]
    )

    baseline_retained_benefits = (
        shared_benefit_annual_value
        + spouse_a_potential["employer_match_value"]
        + spouse_b_potential["employer_match_value"]
        + spouse_a_potential["employer_override_benefit_value"]
        + spouse_b_potential["employer_override_benefit_value"]
    )
    health_insurance_diff_cost = (
        inputs.benefits.family_health_insurance_cost_difference_if_leave
        * max(0.0, 1.0 - min(work_fraction_a, work_fraction_b))
        * _year_growth(inputs.household.inflation_rate, year)
    )
    lost_employer_benefits = max(
        0.0,
        (baseline_retained_benefits - retained_employer_benefits) + health_insurance_diff_cost,
    )

    household_outsourcing_savings = _stay_home_value(inputs, work_fraction_a, work_fraction_b, year)
    long_term_career_penalty = _career_penalty(
        inputs,
        spouse_a_potential["gross_income"],
        spouse_b_potential["gross_income"],
        work_fraction_a,
        work_fraction_b,
        year,
    )

    total_lost_wages = max(
        0.0,
        (spouse_a_potential["gross_income"] + spouse_b_potential["gross_income"]) - annual_gross_income,
    )

    # Core cash-flow equation: take earned income, subtract taxes and outflows,
    # then add retained benefit value and stay-home household production.
    annual_after_tax_household_cash_flow = (
        annual_gross_income
        - spouse_a_values["retirement_contribution"]
        - spouse_b_values["retirement_contribution"]
        - spouse_a_values["health_insurance_payroll_deduction"]
        - spouse_b_values["health_insurance_payroll_deduction"]
        - spouse_a_values["hsa_fsa_contribution"]
        - spouse_b_values["hsa_fsa_contribution"]
        - tax_breakdown.total_taxes
        - childcare_cost
        - work_related_costs
        + retained_employer_benefits
        + household_outsourcing_savings
        - long_term_career_penalty
    )

    return ScenarioResult(
        scenario_key=scenario_key,
        scenario_name=SCENARIO_NAMES[scenario_key],
        annual_after_tax_household_cash_flow=annual_after_tax_household_cash_flow,
        monthly_after_tax_household_cash_flow=annual_after_tax_household_cash_flow / 12.0,
        annual_gross_income=annual_gross_income,
        taxes_paid=tax_breakdown.total_taxes,
        payroll_taxes_paid=tax_breakdown.payroll_tax,
        daycare_tax_savings=tax_breakdown.dependent_care_fsa_tax_savings + tax_breakdown.dependent_care_credit,
        lost_employer_benefits=lost_employer_benefits,
        retained_employer_benefits=retained_employer_benefits,
        work_related_cost_burden=work_related_costs,
        household_outsourcing_savings=household_outsourcing_savings,
        childcare_cost=childcare_cost,
        total_lost_wages=total_lost_wages,
        long_term_career_penalty=long_term_career_penalty,
        tax_breakdown=tax_breakdown,
    )


def _build_projection(
    inputs: AppInputs,
    scenario_key: str,
    tax_liability_multiplier: float = 1.0,
) -> ScenarioProjection:
    yearly_results: List[ProjectionYearResult] = []
    cumulative = 0.0
    career_total = 0.0
    for year in range(1, max(1, inputs.household.years_to_model) + 1):
        result = _evaluate_scenario_year(
            inputs=inputs,
            scenario_key=scenario_key,
            year=year,
            tax_liability_multiplier=tax_liability_multiplier,
        )
        cumulative += result.annual_after_tax_household_cash_flow
        career_total += result.long_term_career_penalty
        yearly_results.append(
            ProjectionYearResult(
                year=year,
                annual_cash_flow=result.annual_after_tax_household_cash_flow,
                cumulative_cash_flow=cumulative,
                childcare_cost=result.childcare_cost,
                gross_income=result.annual_gross_income,
                taxes_paid=result.taxes_paid,
                career_penalty=result.long_term_career_penalty,
            )
        )

    return ScenarioProjection(
        scenario_key=scenario_key,
        yearly=yearly_results,
        cumulative_total=cumulative,
        career_penalty_total=career_total,
    )


def _compute_core_results(
    inputs: AppInputs,
    tax_liability_multiplier: float = 1.0,
) -> Tuple[Dict[str, ScenarioResult], Dict[str, ScenarioProjection], str]:
    scenario_results = {
        key: _evaluate_scenario_year(
            inputs=inputs,
            scenario_key=key,
            year=1,
            tax_liability_multiplier=tax_liability_multiplier,
        )
        for key in SCENARIO_NAMES
    }
    scenario_projections = {
        key: _build_projection(inputs, key, tax_liability_multiplier=tax_liability_multiplier)
        for key in SCENARIO_NAMES
    }
    winner = max(scenario_projections.items(), key=lambda item: item[1].cumulative_total)[0]
    return scenario_results, scenario_projections, winner


def _best_stay_home_scenario(scenario_results: Dict[str, ScenarioResult]) -> str:
    return "B" if scenario_results["B"].annual_after_tax_household_cash_flow >= scenario_results["C"].annual_after_tax_household_cash_flow else "C"


def _break_even_daycare_cost(inputs: AppInputs, comparator_value: float) -> float:
    childcare_fields = [
        "daycare_tuition_per_child",
        "registration_fees",
        "annual_supply_fees",
        "meal_fees",
        "transportation_cost",
        "late_fee_estimate",
        "backup_care_babysitter_cost",
        "school_break_summer_care_cost",
    ]

    def scenario_a_value_for_childcare_factor(factor: float) -> Tuple[float, float]:
        trial = _clone_inputs(inputs)
        factor = max(0.0, factor)
        for field_name in childcare_fields:
            setattr(trial.childcare, field_name, max(0.0, getattr(trial.childcare, field_name) * factor))
        result = _evaluate_scenario_year(trial, "A", 1)
        return result.annual_after_tax_household_cash_flow, result.childcare_cost

    zero_value, _ = scenario_a_value_for_childcare_factor(0.0)
    if zero_value < comparator_value:
        return 0.0

    low = 0.0
    high = 1.0
    high_value, _ = scenario_a_value_for_childcare_factor(high)
    while high_value > comparator_value and high < 256.0:
        high *= 2.0
        high_value, _ = scenario_a_value_for_childcare_factor(high)

    for _ in range(45):
        mid = (low + high) / 2.0
        value, _ = scenario_a_value_for_childcare_factor(mid)
        if value > comparator_value:
            low = mid
        else:
            high = mid
    _, break_even_childcare_cost = scenario_a_value_for_childcare_factor(high)
    return break_even_childcare_cost


def _break_even_second_earner_salary(inputs: AppInputs, comparator_value: float) -> Tuple[float, float]:
    spouse_a_total = (
        inputs.spouse_a.gross_annual_salary + inputs.spouse_a.bonus_variable_comp + inputs.spouse_a.self_employment_income
    )
    spouse_b_total = (
        inputs.spouse_b.gross_annual_salary + inputs.spouse_b.bonus_variable_comp + inputs.spouse_b.self_employment_income
    )
    second_earner = "A" if spouse_a_total <= spouse_b_total else "B"

    def scenario_a_value_for_salary(gross_salary: float) -> float:
        trial = _clone_inputs(inputs)
        if second_earner == "A":
            trial.spouse_a.gross_annual_salary = max(0.0, gross_salary)
        else:
            trial.spouse_b.gross_annual_salary = max(0.0, gross_salary)
        return _evaluate_scenario_year(trial, "A", 1).annual_after_tax_household_cash_flow

    low = 0.0
    low_value = scenario_a_value_for_salary(low)
    if low_value >= comparator_value:
        return 0.0, 0.0

    current_salary = inputs.spouse_a.gross_annual_salary if second_earner == "A" else inputs.spouse_b.gross_annual_salary
    high = max(50000.0, current_salary * 3.0 + 50000.0)
    for _ in range(45):
        mid = (low + high) / 2.0
        value = scenario_a_value_for_salary(mid)
        if value >= comparator_value:
            high = mid
        else:
            low = mid

    break_even_salary = high
    break_even_hourly = break_even_salary / FULL_TIME_HOURS_PER_YEAR
    return break_even_salary, break_even_hourly


def _compute_break_even(
    inputs: AppInputs,
    scenario_results: Dict[str, ScenarioResult],
) -> BreakEvenResult:
    comparator_scenario = _best_stay_home_scenario(scenario_results)
    comparator_value = scenario_results[comparator_scenario].annual_after_tax_household_cash_flow
    break_even_daycare = _break_even_daycare_cost(inputs, comparator_value)
    break_even_salary, break_even_hourly = _break_even_second_earner_salary(inputs, comparator_value)
    return BreakEvenResult(
        break_even_daycare_cost=break_even_daycare,
        break_even_second_earner_salary=break_even_salary,
        break_even_hourly_wage=break_even_hourly,
    )


def _metric_gap_from_projections(scenario_projections: Dict[str, ScenarioProjection]) -> float:
    cumulative_totals = sorted((proj.cumulative_total for proj in scenario_projections.values()), reverse=True)
    if not cumulative_totals:
        return 0.0
    if len(cumulative_totals) == 1:
        return cumulative_totals[0]
    return cumulative_totals[0] - cumulative_totals[1]


def _apply_sensitivity_perturbation(base: AppInputs, variable: str, direction: int, swing: float) -> Tuple[AppInputs, float]:
    trial = _clone_inputs(base)
    factor = 1.0 + (swing * direction)
    tax_multiplier = 1.0

    if variable == "daycare_cost":
        fields = [
            "daycare_tuition_per_child",
            "registration_fees",
            "annual_supply_fees",
            "meal_fees",
            "transportation_cost",
            "late_fee_estimate",
            "backup_care_babysitter_cost",
            "school_break_summer_care_cost",
        ]
        for field_name in fields:
            setattr(trial.childcare, field_name, max(0.0, getattr(trial.childcare, field_name) * factor))
    elif variable == "second_earner_income":
        spouse_a_total = (
            trial.spouse_a.gross_annual_salary + trial.spouse_a.bonus_variable_comp + trial.spouse_a.self_employment_income
        )
        spouse_b_total = (
            trial.spouse_b.gross_annual_salary + trial.spouse_b.bonus_variable_comp + trial.spouse_b.self_employment_income
        )
        target = trial.spouse_a if spouse_a_total <= spouse_b_total else trial.spouse_b
        target.gross_annual_salary = max(0.0, target.gross_annual_salary * factor)
        target.bonus_variable_comp = max(0.0, target.bonus_variable_comp * factor)
        target.self_employment_income = max(0.0, target.self_employment_income * factor)
    elif variable == "marginal_tax_rate":
        tax_multiplier = max(0.0, factor)
    elif variable == "health_insurance_differential":
        trial.benefits.family_health_insurance_cost_difference_if_leave = max(
            0.0, trial.benefits.family_health_insurance_cost_difference_if_leave * factor
        )
    elif variable == "employer_match_value":
        trial.spouse_a.employer_retirement_match_pct = max(0.0, trial.spouse_a.employer_retirement_match_pct * factor)
        trial.spouse_b.employer_retirement_match_pct = max(0.0, trial.spouse_b.employer_retirement_match_pct * factor)
    elif variable == "commute_cost":
        trial.work_costs_a.commute_miles_per_week = max(0.0, trial.work_costs_a.commute_miles_per_week * factor)
        trial.work_costs_b.commute_miles_per_week = max(0.0, trial.work_costs_b.commute_miles_per_week * factor)
        trial.work_costs_a.commute_cost_per_mile = max(0.0, trial.work_costs_a.commute_cost_per_mile * factor)
        trial.work_costs_b.commute_cost_per_mile = max(0.0, trial.work_costs_b.commute_cost_per_mile * factor)
        trial.work_costs_a.fuel_cost_per_gallon = max(0.0, trial.work_costs_a.fuel_cost_per_gallon * factor)
        trial.work_costs_b.fuel_cost_per_gallon = max(0.0, trial.work_costs_b.fuel_cost_per_gallon * factor)
        trial.work_costs_a.insurance_cost_monthly = max(0.0, trial.work_costs_a.insurance_cost_monthly * factor)
        trial.work_costs_b.insurance_cost_monthly = max(0.0, trial.work_costs_b.insurance_cost_monthly * factor)
        trial.work_costs_a.maintenance_cost_per_mile = max(0.0, trial.work_costs_a.maintenance_cost_per_mile * factor)
        trial.work_costs_b.maintenance_cost_per_mile = max(0.0, trial.work_costs_b.maintenance_cost_per_mile * factor)
        trial.work_costs_a.depreciation_cost_per_mile = max(0.0, trial.work_costs_a.depreciation_cost_per_mile * factor)
        trial.work_costs_b.depreciation_cost_per_mile = max(0.0, trial.work_costs_b.depreciation_cost_per_mile * factor)
        trial.work_costs_a.other_auto_cost_per_mile = max(0.0, trial.work_costs_a.other_auto_cost_per_mile * factor)
        trial.work_costs_b.other_auto_cost_per_mile = max(0.0, trial.work_costs_b.other_auto_cost_per_mile * factor)
        trial.work_costs_a.commute_time_hours_per_week = max(
            0.0, trial.work_costs_a.commute_time_hours_per_week * factor
        )
        trial.work_costs_b.commute_time_hours_per_week = max(
            0.0, trial.work_costs_b.commute_time_hours_per_week * factor
        )
        trial.work_costs_a.parking_tolls_transit = max(0.0, trial.work_costs_a.parking_tolls_transit * factor)
        trial.work_costs_b.parking_tolls_transit = max(0.0, trial.work_costs_b.parking_tolls_transit * factor)
    elif variable == "career_penalty":
        trial.career_effects.expected_reentry_wage_penalty_pct = max(
            0.0, trial.career_effects.expected_reentry_wage_penalty_pct * factor
        )
        trial.career_effects.probability_adjusted_promotion_loss = max(
            0.0, trial.career_effects.probability_adjusted_promotion_loss * factor
        )
        trial.career_effects.skill_depreciation_penalty = max(
            0.0, trial.career_effects.skill_depreciation_penalty * factor
        )
        trial.career_effects.retirement_contribution_loss = max(
            0.0, trial.career_effects.retirement_contribution_loss * factor
        )
        trial.career_effects.social_security_lifetime_earnings_impact_proxy = max(
            0.0, trial.career_effects.social_security_lifetime_earnings_impact_proxy * factor
        )
        trial.career_effects.custom_career_penalty_annual_amount = max(
            0.0, trial.career_effects.custom_career_penalty_annual_amount * factor
        )
    elif variable == "childcare_inflation":
        trial.childcare.expected_childcare_inflation = max(
            0.0, trial.childcare.expected_childcare_inflation * factor
        )
    elif variable == "annual_raise":
        trial.spouse_a.annual_raise_assumption = max(0.0, trial.spouse_a.annual_raise_assumption * factor)
        trial.spouse_b.annual_raise_assumption = max(0.0, trial.spouse_b.annual_raise_assumption * factor)
    elif variable == "number_of_children":
        adjusted = int(round(trial.household.number_of_children * factor))
        trial.household.number_of_children = max(0, adjusted)
        if trial.household.number_of_children == 0:
            trial.household.child_ages = []
        elif len(trial.household.child_ages) != trial.household.number_of_children:
            trial.household.child_ages = [3 for _ in range(trial.household.number_of_children)]

    return trial, tax_multiplier


def _run_sensitivity_analysis(inputs: AppInputs, sensitivity_swings: Dict[str, float]) -> List[Dict[str, float]]:
    rows: List[Dict[str, float]] = []
    for variable, swing in sensitivity_swings.items():
        low_inputs, low_tax_multiplier = _apply_sensitivity_perturbation(inputs, variable, direction=-1, swing=swing)
        high_inputs, high_tax_multiplier = _apply_sensitivity_perturbation(inputs, variable, direction=1, swing=swing)
        _, low_projection, _ = _compute_core_results(low_inputs, tax_liability_multiplier=low_tax_multiplier)
        _, high_projection, _ = _compute_core_results(high_inputs, tax_liability_multiplier=high_tax_multiplier)
        low_metric = _metric_gap_from_projections(low_projection)
        high_metric = _metric_gap_from_projections(high_projection)
        impact = abs(high_metric - low_metric) / 2.0
        rows.append(
            {
                "variable": variable,
                "swing_pct": swing * 100.0,
                "low_metric": low_metric,
                "high_metric": high_metric,
                "impact": impact,
            }
        )

    df = pd.DataFrame(rows).sort_values("impact", ascending=False).reset_index(drop=True)
    return df.to_dict(orient="records")


def _build_non_financial_summary(
    inputs: AppInputs,
    scenario_results: Dict[str, ScenarioResult],
) -> List[Dict[str, float]]:
    annual_values = {k: v.annual_after_tax_household_cash_flow for k, v in scenario_results.items()}
    min_financial = min(annual_values.values())
    max_financial = max(annual_values.values())
    spread = max(1e-9, max_financial - min_financial)

    rows = []
    for scenario in ("A", "B", "C", "D"):
        rating = inputs.non_financial.ratings[scenario]
        non_financial_score = rating.average()
        financial_score = ((annual_values[scenario] - min_financial) / spread) * 10.0
        blended_score = None
        if inputs.non_financial.enable_blended_score:
            fw = _clamp(inputs.non_financial.financial_weight, 0.0, 1.0)
            blended_score = (financial_score * fw) + (non_financial_score * (1.0 - fw))
        rows.append(
            {
                "scenario": scenario,
                "financial_score_0_to_10": financial_score,
                "non_financial_score_0_to_10": non_financial_score,
                "blended_score_0_to_10": blended_score,
            }
        )

    df = pd.DataFrame(rows).sort_values("financial_score_0_to_10", ascending=False).reset_index(drop=True)
    return df.to_dict(orient="records")


def run_calculations(
    inputs: AppInputs,
    sensitivity_swings: Dict[str, float] | None = None,
) -> CalculationOutputs:
    sensitivity_swings = sensitivity_swings or SENSITIVITY_DEFAULT_SWINGS

    scenario_results, scenario_projections, winner_scenario = _compute_core_results(inputs)
    break_even = _compute_break_even(inputs, scenario_results)
    sensitivity_table = _run_sensitivity_analysis(inputs, sensitivity_swings)
    non_financial_summary = _build_non_financial_summary(inputs, scenario_results)
    decision_summary = generate_decision_summary(
        winner_scenario=winner_scenario,
        scenario_results=scenario_results,
        scenario_projections=scenario_projections,
        sensitivity_table=sensitivity_table,
    )

    return CalculationOutputs(
        scenario_results=scenario_results,
        scenario_projections=scenario_projections,
        break_even=break_even,
        winner_scenario=winner_scenario,
        winner_metric="Cumulative cash flow over selected years",
        sensitivity_table=sensitivity_table,
        decision_summary=decision_summary,
        non_financial_summary=non_financial_summary,
    )
