from __future__ import annotations

import hashlib
import inspect
from functools import wraps

import numpy as np
import pandas as pd
import plotly.express as px
import streamlit as st

from assumptions import (
    COMMUTE_TIME_VALUE_PER_HOUR,
    DEPENDENT_CARE_NOTE,
    DISCLAIMER_TEXT,
    FEDERAL_BRACKETS_2026,
    PAYROLL_TAX_CONFIG_2026,
    SCENARIO_NAMES,
    STATE_TAX_CONFIG_2026,
    STANDARD_DEDUCTION_2026,
)
from calculations import estimate_commute_breakdown, run_calculations
from models import AppInputs
from utils import (
    format_currency,
    load_last_scenario,
    persist_last_scenario,
    validate_inputs,
)


st.set_page_config(page_title="Daycare Decision Calculator", layout="wide")

st.markdown(
    """
<style>
.main {
    background-color: #f8f9fb;
}
.block-container {
    padding-top: 1.5rem;
    max-width: 1250px;
}
h1, h2, h3 {
    color: #1f2937;
}
[data-testid="stMetricValue"] {
    color: #0f172a;
}
</style>
""",
    unsafe_allow_html=True,
)


def _get_reset_token() -> int:
    return int(st.session_state.get("_reset_token", 0))


def _key_with_reset_token(base_key: str) -> str:
    return f"{base_key}__reset_{_get_reset_token()}"


def _build_auto_widget_key(widget_name: str, args, kwargs) -> str:
    label = kwargs.get("label")
    if label is None and args:
        label = args[0]
    label_text = str(label if label is not None else widget_name)

    frame = inspect.currentframe()
    location = "unknown"
    try:
        caller = frame.f_back if frame is not None else None
        while caller is not None:
            filename = caller.f_code.co_filename.replace("\\", "/")
            if filename.endswith("/app.py"):
                location = f"{caller.f_code.co_name}:{caller.f_lineno}"
                break
            caller = caller.f_back
    finally:
        del frame

    raw = f"{widget_name}|{location}|{label_text}|{_get_reset_token()}"
    digest = hashlib.sha1(raw.encode("utf-8")).hexdigest()[:12]
    return f"auto_{widget_name}_{digest}"


def _install_resettable_widget_wrappers() -> None:
    widget_names = (
        "number_input",
        "text_input",
        "selectbox",
        "radio",
        "checkbox",
        "slider",
        "file_uploader",
    )

    def _wrap_widget(widget_name: str) -> None:
        original = getattr(st, widget_name)
        if getattr(original, "_ddc_reset_wrapped", False):
            return

        @wraps(original)
        def wrapped(*args, **kwargs):
            if kwargs.get("key") is not None:
                kwargs["key"] = _key_with_reset_token(str(kwargs["key"]))
            else:
                kwargs["key"] = _build_auto_widget_key(widget_name, args, kwargs)
            return original(*args, **kwargs)

        wrapped._ddc_reset_wrapped = True
        setattr(st, widget_name, wrapped)

    for name in widget_names:
        _wrap_widget(name)


if "_reset_token" not in st.session_state:
    st.session_state["_reset_token"] = 0
_install_resettable_widget_wrappers()

def _state_options() -> list[str]:
    detailed_states = list(STATE_TAX_CONFIG_2026["detailed"].keys())
    fallback_states = list(STATE_TAX_CONFIG_2026["fallback_effective_rates"].keys())
    return sorted(set(detailed_states + fallback_states))


def _selected_scenarios(include_scenario_b: bool, include_scenario_d: bool) -> list[str]:
    selected = ["A", "C"]
    if include_scenario_b:
        selected.insert(1, "B")
    if include_scenario_d:
        selected.append("D")
    return selected


def _init_inputs() -> AppInputs:
    if "inputs_data" not in st.session_state:
        loaded = load_last_scenario()
        base = loaded if loaded is not None else AppInputs()
        st.session_state["inputs_data"] = base.to_dict()
    return AppInputs.from_dict(st.session_state["inputs_data"])


def _update_session_inputs(inputs: AppInputs) -> None:
    st.session_state["inputs_data"] = inputs.to_dict()
    persist_last_scenario(inputs)


def _render_spouse_inputs(spouse, label: str, key_prefix: str) -> None:
    st.subheader(label)
    spouse.name = st.text_input(
        "Display name",
        value=spouse.name,
        key=f"{key_prefix}_name",
        help="Name shown in tables and summaries.",
    )
    spouse.gross_annual_salary = st.number_input(
        "Gross salary (Annual)",
        min_value=0.0,
        value=float(spouse.gross_annual_salary),
        step=1000.0,
        key=f"{key_prefix}_salary",
        help="Base salary before taxes and payroll deductions.",
    )
    spouse.bonus_variable_comp = st.number_input(
        "Bonus / variable comp (Annual)",
        min_value=0.0,
        value=float(spouse.bonus_variable_comp),
        step=500.0,
        key=f"{key_prefix}_bonus",
        help="Expected annual bonus/variable compensation.",
    )
    spouse.self_employment_income = st.number_input(
        "Self-employment income (Annual)",
        min_value=0.0,
        value=float(spouse.self_employment_income),
        step=500.0,
        key=f"{key_prefix}_self_emp",
        help="Annual net self-employment income for this spouse.",
    )
    spouse.annual_raise_assumption = st.number_input(
        "Annual raise assumption (%)",
        min_value=0.0,
        max_value=25.0,
        value=float(spouse.annual_raise_assumption * 100.0),
        step=0.1,
        format="%.2f",
        key=f"{key_prefix}_raise_pct_ui",
        help="Expected yearly salary growth rate.",
    ) / 100.0
    spouse.retirement_contribution_pct = st.number_input(
        "Retirement contribution (%)",
        min_value=0.0,
        max_value=50.0,
        value=float(spouse.retirement_contribution_pct * 100.0),
        step=0.1,
        format="%.2f",
        key=f"{key_prefix}_retirement_pct_ui",
        help="Pretax retirement contribution rate.",
    ) / 100.0
    spouse.health_insurance_payroll_deduction = st.number_input(
        "Health insurance payroll deduction (Annual)",
        min_value=0.0,
        value=float(spouse.health_insurance_payroll_deduction),
        step=100.0,
        key=f"{key_prefix}_health_payroll",
        help="Annual payroll deduction for health insurance premiums.",
    )
    spouse.hsa_fsa_contributions = st.number_input(
        "HSA/FSA contributions (Annual)",
        min_value=0.0,
        value=float(spouse.hsa_fsa_contributions),
        step=100.0,
        key=f"{key_prefix}_hsa_fsa",
        help="Annual pretax HSA/FSA contributions (excluding dependent-care FSA).",
    )
    spouse.dependent_care_fsa_contribution = st.number_input(
        "Dependent-care FSA contribution (Annual)",
        min_value=0.0,
        value=float(spouse.dependent_care_fsa_contribution),
        step=100.0,
        key=f"{key_prefix}_dcfsa",
        help="Annual contribution requested for dependent-care FSA.",
    )
    spouse.employer_retirement_match_pct = st.number_input(
        "Employer retirement match multiplier (%)",
        min_value=0.0,
        max_value=200.0,
        value=float(spouse.employer_retirement_match_pct * 100.0),
        step=1.0,
        format="%.1f",
        key=f"{key_prefix}_match_pct_ui",
        help="Example: 50 means 50% match on eligible employee contributions.",
    ) / 100.0
    spouse.employer_match_cap = st.number_input(
        "Employer match cap (% of salary)",
        min_value=0.0,
        max_value=50.0,
        value=float(spouse.employer_match_cap * 100.0),
        step=0.1,
        format="%.2f",
        key=f"{key_prefix}_match_cap_pct_ui",
        help="Maximum contribution share eligible for match.",
    ) / 100.0
    spouse.annual_employer_benefit_value_override = st.number_input(
        "Employer benefit value override (Annual)",
        min_value=0.0,
        value=float(spouse.annual_employer_benefit_value_override),
        step=100.0,
        key=f"{key_prefix}_benefit_override",
        help="Optional annual value override for spouse-specific employer benefits.",
    )
    spouse.is_self_employed = st.checkbox(
        "Self-employed indicator",
        value=bool(spouse.is_self_employed),
        key=f"{key_prefix}_is_self_employed",
        help="Used as context for payroll-tax treatment; income still controlled by fields above.",
    )

    enable_override = st.checkbox(
        "Manual earned-income override for dependent-care limits",
        value=spouse.earned_income_override is not None,
        key=f"{key_prefix}_override_enable",
        help="Useful when spouse is a student/disabled; overrides earned-income cap used in dependent-care calculations.",
    )
    if enable_override:
        default_override = 0.0 if spouse.earned_income_override is None else float(spouse.earned_income_override)
        spouse.earned_income_override = st.number_input(
            "Manual earned-income override (Annual)",
            min_value=0.0,
            value=default_override,
            step=100.0,
            key=f"{key_prefix}_override_value",
        )
    else:
        spouse.earned_income_override = None


def _render_work_cost_inputs(costs, label: str, key_prefix: str, reference_year: int) -> None:
    st.subheader(label)
    costs.commute_miles_per_week = st.number_input(
        "Commute miles per week",
        min_value=0.0,
        value=float(costs.commute_miles_per_week),
        step=5.0,
        key=f"{key_prefix}_miles",
        help="Weekly commuting mileage to estimate transportation burden.",
    )
    costs.commute_cost_per_mile = st.number_input(
        "Basic commute cost per mile ($/mile)",
        min_value=0.0,
        value=float(costs.commute_cost_per_mile),
        step=0.01,
        format="%.2f",
        key=f"{key_prefix}_cost_per_mile",
        help="Simple mode: one all-in driving cost per mile (fuel, wear/tear, insurance, depreciation combined).",
    )
    costs.use_advanced_commute_costs = st.checkbox(
        "Use advanced auto-cost inputs",
        value=bool(costs.use_advanced_commute_costs),
        key=f"{key_prefix}_advanced_commute",
        help="Turn on for a vehicle-based estimate with auto-calculated depreciation, maintenance, and other auto costs.",
    )
    if costs.use_advanced_commute_costs:
        st.caption(
            "Advanced mode uses your vehicle details and can auto-estimate depreciation, maintenance, and other auto costs."
        )
        adv_col_1, adv_col_2, adv_col_3 = st.columns(3)
        with adv_col_1:
            costs.fuel_cost_per_gallon = st.number_input(
                "Fuel cost ($/gallon)",
                min_value=0.0,
                value=float(costs.fuel_cost_per_gallon),
                step=0.05,
                format="%.2f",
                key=f"{key_prefix}_fuel_per_gallon",
                help="Average fuel price you expect to pay.",
            )
            costs.vehicle_mpg = st.number_input(
                "Vehicle MPG",
                min_value=1.0,
                value=float(max(1.0, costs.vehicle_mpg)),
                step=1.0,
                format="%.1f",
                key=f"{key_prefix}_vehicle_mpg",
                help="Estimated miles per gallon for commuting.",
            )
        with adv_col_2:
            costs.insurance_cost_monthly = st.number_input(
                "Insurance cost per month ($/month)",
                min_value=0.0,
                value=float(costs.insurance_cost_monthly),
                step=10.0,
                format="%.2f",
                key=f"{key_prefix}_insurance_monthly",
                help="Monthly insurance premium attributable to this vehicle.",
            )
            costs.vehicle_year = int(
                st.number_input(
                    "Vehicle model year",
                    min_value=1980,
                    max_value=reference_year + 1,
                    value=int(min(reference_year + 1, max(1980, costs.vehicle_year))),
                    step=1,
                    key=f"{key_prefix}_vehicle_year",
                    help="Used to estimate vehicle age for depreciation and maintenance assumptions.",
                )
            )
        with adv_col_3:
            costs.vehicle_value = st.number_input(
                "Current vehicle value ($)",
                min_value=0.0,
                value=float(costs.vehicle_value),
                step=500.0,
                format="%.2f",
                key=f"{key_prefix}_vehicle_value",
                help="Estimated current market value of the vehicle.",
            )

        override_col_1, override_col_2, override_col_3 = st.columns(3)
        with override_col_1:
            dep_override = st.checkbox(
                "Override auto depreciation",
                value=not bool(costs.auto_depreciation_estimate),
                key=f"{key_prefix}_depr_override",
            )
            costs.auto_depreciation_estimate = not dep_override
            if dep_override:
                costs.depreciation_cost_per_mile = st.number_input(
                    "Depreciation override ($/mile)",
                    min_value=0.0,
                    value=float(costs.depreciation_cost_per_mile),
                    step=0.01,
                    format="%.3f",
                    key=f"{key_prefix}_depr_per_mile",
                )
        with override_col_2:
            maint_override = st.checkbox(
                "Override auto maintenance",
                value=not bool(costs.auto_maintenance_estimate),
                key=f"{key_prefix}_maint_override",
            )
            costs.auto_maintenance_estimate = not maint_override
            if maint_override:
                costs.maintenance_cost_per_mile = st.number_input(
                    "Maintenance override ($/mile)",
                    min_value=0.0,
                    value=float(costs.maintenance_cost_per_mile),
                    step=0.01,
                    format="%.3f",
                    key=f"{key_prefix}_maint_per_mile",
                )
        with override_col_3:
            other_override = st.checkbox(
                "Override auto oil/tires/other",
                value=not bool(costs.auto_other_auto_estimate),
                key=f"{key_prefix}_other_override",
            )
            costs.auto_other_auto_estimate = not other_override
            if other_override:
                costs.other_auto_cost_per_mile = st.number_input(
                    "Other auto override ($/mile)",
                    min_value=0.0,
                    value=float(costs.other_auto_cost_per_mile),
                    step=0.01,
                    format="%.3f",
                    key=f"{key_prefix}_other_per_mile",
                )
    costs.commute_time_hours_per_week = st.number_input(
        "Commute time hours per week",
        min_value=0.0,
        value=float(costs.commute_time_hours_per_week),
        step=0.5,
        key=f"{key_prefix}_time",
        help=f"Weekly commute time valued as an opportunity cost at ${COMMUTE_TIME_VALUE_PER_HOUR:.0f}/hour.",
    )
    costs.parking_tolls_transit = st.number_input(
        "Parking / tolls / transit (Annual)",
        min_value=0.0,
        value=float(costs.parking_tolls_transit),
        step=100.0,
        key=f"{key_prefix}_parking",
        help="Annual direct commuting costs beyond mileage.",
    )
    costs.work_wardrobe = st.number_input(
        "Work wardrobe (Annual)",
        min_value=0.0,
        value=float(costs.work_wardrobe),
        step=50.0,
        key=f"{key_prefix}_wardrobe",
        help="Annual clothing and related job presentation costs.",
    )
    costs.lunches_meals = st.number_input(
        "Lunches / meals (Annual)",
        min_value=0.0,
        value=float(costs.lunches_meals),
        step=50.0,
        key=f"{key_prefix}_lunches",
        help="Additional meals spending attributable to working away from home.",
    )
    costs.licenses_dues = st.number_input(
        "Licenses / dues (Annual)",
        min_value=0.0,
        value=float(costs.licenses_dues),
        step=50.0,
        key=f"{key_prefix}_dues",
        help="Professional dues and licensing costs.",
    )
    costs.extra_convenience_spending = st.number_input(
        "Extra convenience spending (Annual)",
        min_value=0.0,
        value=float(costs.extra_convenience_spending),
        step=100.0,
        key=f"{key_prefix}_convenience",
        help="Additional convenience spending due to both parents working.",
    )
    costs.extra_outsourced_household_services = st.number_input(
        "Extra outsourced household services (Annual)",
        min_value=0.0,
        value=float(costs.extra_outsourced_household_services),
        step=100.0,
        key=f"{key_prefix}_outsourced",
        help="Annual outsourced services attributable to limited household time.",
    )

    commute = estimate_commute_breakdown(costs, reference_year=reference_year)

    st.metric("Estimated annual commute cost", format_currency(commute["annual_commute_cost"]))
    if costs.use_advanced_commute_costs:
        dep_mode = "Auto" if costs.auto_depreciation_estimate else "Override"
        maint_mode = "Auto" if costs.auto_maintenance_estimate else "Override"
        other_mode = "Auto" if costs.auto_other_auto_estimate else "Override"
        st.caption(
            f"Fuel component is derived as ${costs.fuel_cost_per_gallon:,.2f}/gallon ÷ {max(1.0, costs.vehicle_mpg):,.1f} MPG = "
            f"${commute['fuel_component_per_mile']:,.3f}/mile."
        )
        st.caption(
            f"Vehicle age used for auto assumptions: {int(commute['vehicle_age_years'])} years."
        )
        st.caption(
            f"Depreciation used: ${commute['selected_depreciation_per_mile']:,.3f}/mile ({dep_mode}; auto=${commute['auto_depreciation_per_mile']:,.3f}/mile)."
        )
        st.caption(
            f"Maintenance used: ${commute['selected_maintenance_per_mile']:,.3f}/mile ({maint_mode}; auto=${commute['auto_maintenance_per_mile']:,.3f}/mile)."
        )
        st.caption(
            f"Oil/tires/other used: ${commute['selected_other_per_mile']:,.3f}/mile ({other_mode}; auto=${commute['auto_other_per_mile']:,.3f}/mile)."
        )
        st.caption(
            f"Annual insurance included: {format_currency(commute['annual_insurance_cost'])}."
        )
        st.caption(
            "Calculated as: (commute miles/week x 52 x [fuel/MPG + depreciation + maintenance + other]) + insurance/month x 12 + "
            f"(commute hours/week x 52 x ${COMMUTE_TIME_VALUE_PER_HOUR:.0f}/hour) + parking/tolls/transit."
        )
    else:
        st.caption(
            "Calculated as: (commute miles/week x 52 x basic $/mile) + "
            f"(commute hours/week x 52 x ${COMMUTE_TIME_VALUE_PER_HOUR:.0f}/hour) + parking/tolls/transit."
        )


def _render_non_financial_inputs(inputs: AppInputs, scenarios_to_show: list[str]) -> None:
    st.subheader("Non-Financial Scorecard (Optional)")
    st.caption("Scores remain separate from financial results unless you explicitly opt in to blending.")
    st.caption("Scoring guide: 1 = worse fit, 10 = better fit. For parental stress, 10 means lower stress and 1 means higher stress.")

    for scenario in scenarios_to_show:
        rating = inputs.non_financial.ratings[scenario]
        with st.expander(f"{SCENARIO_NAMES[scenario]}", expanded=False):
            rating.schedule_flexibility = st.slider(
                "Schedule flexibility",
                min_value=1,
                max_value=10,
                value=int(rating.schedule_flexibility),
                key=f"nf_{scenario}_flex",
            )
            rating.parental_stress = st.slider(
                "Parental stress (10 = low stress)",
                min_value=1,
                max_value=10,
                value=int(rating.parental_stress),
                key=f"nf_{scenario}_stress",
                help="Use higher scores when daily stress is lower/more manageable.",
            )
            rating.career_satisfaction = st.slider(
                "Career satisfaction",
                min_value=1,
                max_value=10,
                value=int(rating.career_satisfaction),
                key=f"nf_{scenario}_career",
            )
            rating.care_reliability = st.slider(
                "Care reliability",
                min_value=1,
                max_value=10,
                value=int(rating.care_reliability),
                key=f"nf_{scenario}_reliability",
            )
            rating.child_development_preference = st.slider(
                "Child development preference",
                min_value=1,
                max_value=10,
                value=int(rating.child_development_preference),
                key=f"nf_{scenario}_child_dev",
            )
            rating.family_preference = st.slider(
                "Family preference",
                min_value=1,
                max_value=10,
                value=int(rating.family_preference),
                key=f"nf_{scenario}_family",
            )

    inputs.non_financial.enable_blended_score = st.checkbox(
        "Opt in to blended financial + non-financial score",
        value=bool(inputs.non_financial.enable_blended_score),
        help="By default scores stay separate. Enable this only if you want a transparent weighted blend.",
    )
    if inputs.non_financial.enable_blended_score:
        inputs.non_financial.financial_weight = st.slider(
            "Financial weight",
            min_value=0.0,
            max_value=1.0,
            value=float(inputs.non_financial.financial_weight),
            step=0.05,
            help="Higher values place more weight on financial outcomes.",
        )


def _scenario_summary_table(outputs) -> pd.DataFrame:
    rows = []
    for key, result in outputs.scenario_results.items():
        projection = outputs.scenario_projections[key]
        rows.append(
            {
                "Scenario": key,
                "Name": result.scenario_name,
                "Annual After-Tax Cash Flow": result.annual_after_tax_household_cash_flow,
                "Monthly After-Tax Cash Flow": result.monthly_after_tax_household_cash_flow,
                "Taxes Paid": result.taxes_paid,
                "Payroll Taxes": result.payroll_taxes_paid,
                "Daycare Tax Savings": result.daycare_tax_savings,
                "Childcare Cost": result.childcare_cost,
                "Work-Related Costs": result.work_related_cost_burden,
                "Retained Employer Benefits": result.retained_employer_benefits,
                "Lost Employer Benefits": result.lost_employer_benefits,
                "Household Outsourcing Savings": result.household_outsourcing_savings,
                "Total Lost Wages": result.total_lost_wages,
                "Year-1 Career Penalty": result.long_term_career_penalty,
                "Cumulative Cash Flow (Total Horizon)": projection.cumulative_total,
            }
        )
    return pd.DataFrame(rows).sort_values("Cumulative Cash Flow (Total Horizon)", ascending=False)


def _projection_dataframe(outputs) -> pd.DataFrame:
    rows = []
    for scenario_key, projection in outputs.scenario_projections.items():
        for year_row in projection.yearly:
            rows.append(
                {
                    "Scenario": scenario_key,
                    "Year": year_row.year,
                    "Annual Cash Flow": year_row.annual_cash_flow,
                    "Cumulative Cash Flow": year_row.cumulative_cash_flow,
                    "Childcare Cost": year_row.childcare_cost,
                    "Gross Income": year_row.gross_income,
                    "Taxes Paid": year_row.taxes_paid,
                    "Career Penalty": year_row.career_penalty,
                }
            )
    return pd.DataFrame(rows)


def _project_spouse_b_career_impacts(inputs: AppInputs) -> tuple[float, float, float]:
    spouse_b = inputs.spouse_b
    wage_income = max(0.0, spouse_b.gross_annual_salary + spouse_b.bonus_variable_comp)
    self_employment_income = max(0.0, spouse_b.self_employment_income)
    total_annual_income = wage_income + self_employment_income

    employee_retirement = total_annual_income * max(0.0, spouse_b.retirement_contribution_pct)
    eligible_for_match = min(employee_retirement, total_annual_income * max(0.0, spouse_b.employer_match_cap))
    employer_match = eligible_for_match * max(0.0, spouse_b.employer_retirement_match_pct)
    projected_retirement_impact = max(0.0, employee_retirement + employer_match)

    ss_employee_rate = PAYROLL_TAX_CONFIG_2026["social_security_employee_rate"]
    ss_employer_rate = PAYROLL_TAX_CONFIG_2026["social_security_employer_rate"]
    ss_wage_base = PAYROLL_TAX_CONFIG_2026["social_security_wage_base"]
    se_factor = PAYROLL_TAX_CONFIG_2026["self_employment_net_earnings_factor"]

    ss_from_wages = min(wage_income, ss_wage_base) * ss_employee_rate
    remaining_base = max(0.0, ss_wage_base - min(wage_income, ss_wage_base))
    ss_self_emp_base = min(self_employment_income * se_factor, remaining_base)
    ss_from_self_employment = ss_self_emp_base * (ss_employee_rate + ss_employer_rate)
    projected_ss_proxy = max(0.0, ss_from_wages + ss_from_self_employment)

    return total_annual_income, projected_retirement_impact, projected_ss_proxy


st.markdown(
    """
    <style>
    /* Keep result metrics readable in both light and dark themes. */
    [data-testid="stMetricValue"],
    [data-testid="stMetricLabel"],
    [data-testid="stMetricDelta"] {
        color: inherit !important;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

st.title("Daycare Decision Calculator")
st.caption("Local-first financial decision support for daycare vs stay-home vs hybrid household work scenarios.")

inputs = _init_inputs()

with st.sidebar:
    st.header("Assumptions")
    inputs.household.filing_status = st.selectbox(
        "Filing status",
        options=[
            "married_filing_jointly",
            "married_filing_separately",
            "single",
            "head_of_household",
        ],
        index=["married_filing_jointly", "married_filing_separately", "single", "head_of_household"].index(
            inputs.household.filing_status
        ),
        help="Used by detailed tax mode for federal and state estimate logic.",
    )
    state_options = _state_options()
    inputs.household.state = st.selectbox(
        "State",
        options=state_options,
        index=state_options.index(inputs.household.state) if inputs.household.state in state_options else 0,
        help="Detailed tax logic is available for CA, NY, IL, and TX. Other states use configurable profile rates.",
    )
    inputs.household.tax_mode = st.radio(
        "Tax mode",
        options=["detailed", "simple"],
        index=0 if inputs.household.tax_mode == "detailed" else 1,
        help="Simple mode applies manual effective rates. Detailed mode uses bracket-based estimates.",
    )
    years_choice = st.selectbox(
        "Years to model",
        options=[1, 3, 5, "Custom"],
        index=1 if inputs.household.years_to_model == 3 else 0,
        help="Projection horizon used for cumulative cash-flow comparison.",
    )
    if years_choice == "Custom":
        inputs.household.years_to_model = int(
            st.number_input(
                "Custom years (Years)",
                min_value=1,
                max_value=30,
                value=int(inputs.household.years_to_model),
                step=1,
            )
        )
    else:
        inputs.household.years_to_model = int(years_choice)

    inputs.household.inflation_rate = st.number_input(
        "Inflation rate (%)",
        min_value=0.0,
        max_value=25.0,
        value=float(inputs.household.inflation_rate * 100.0),
        step=0.1,
        format="%.2f",
        help="General annual inflation used for costs and household values.",
    ) / 100.0

    if inputs.household.tax_mode == "simple":
        inputs.tax_settings.simple_federal_rate = st.number_input(
            "Simple federal effective rate (%)",
            min_value=0.0,
            max_value=60.0,
            value=float(inputs.tax_settings.simple_federal_rate * 100.0),
            step=0.1,
            format="%.2f",
            help="Manual federal effective tax rate for simple mode.",
        ) / 100.0
        inputs.tax_settings.simple_state_rate = st.number_input(
            "Simple state effective rate (%)",
            min_value=0.0,
            max_value=25.0,
            value=float(inputs.tax_settings.simple_state_rate * 100.0),
            step=0.1,
            format="%.2f",
            help="Manual state effective tax rate for simple mode.",
        ) / 100.0
        inputs.tax_settings.simple_payroll_rate = st.number_input(
            "Simple payroll effective rate (%)",
            min_value=0.0,
            max_value=30.0,
            value=float(inputs.tax_settings.simple_payroll_rate * 100.0),
            step=0.1,
            format="%.2f",
            help="Manual payroll tax rate for simple mode.",
        ) / 100.0
    else:
        inputs.tax_settings.taxable_income_adjustment = st.number_input(
            "Detailed mode taxable-income override (Annual)",
            value=float(inputs.tax_settings.taxable_income_adjustment),
            step=500.0,
            help="Optional adjustment to taxable income for itemization/other manual corrections.",
        )

    st.divider()
    st.subheader("Scenarios To Include")
    include_scenario_b = st.checkbox(
        "Include Scenario B (Spouse A Stays Home)",
        value=False,
        key="include_scenario_b",
        help="Optional. By default the app compares Scenario A vs Scenario C (whether Spouse B should stay home).",
    )
    include_scenario_d = st.checkbox(
        "Include Scenario D (Part-Time / Hybrid)",
        value=False,
        key="include_scenario_d",
        help="Turn on to include Scenario D and show its custom inputs.",
    )

    st.divider()
    st.subheader("Reset")
    st.warning("Start over will delete all current inputs and restore default values.")
    confirm_start_over = st.checkbox(
        "I understand this will delete my current inputs",
        value=False,
        key="confirm_start_over_raw",
        help="This reset affects the current app inputs and the auto-saved last scenario. It does not delete manually saved JSON files.",
    )
    if st.button("Start over", use_container_width=True, disabled=not confirm_start_over):
        default_inputs = AppInputs()
        next_reset_token = _get_reset_token() + 1
        st.session_state.clear()
        st.session_state["_reset_token"] = next_reset_token
        st.session_state["inputs_data"] = default_inputs.to_dict()
        persist_last_scenario(default_inputs)
        st.rerun()

    st.caption(DISCLAIMER_TEXT)

selected_scenarios = _selected_scenarios(include_scenario_b, include_scenario_d)


tab_inputs, tab_results, tab_assumptions, tab_notes = st.tabs(
    ["Inputs", "Results", "Assumptions", "Notes / Limitations"]
)

with tab_inputs:
    st.header("Household Inputs")
    inputs.household.number_of_children = int(
        st.number_input(
            "Number of children (Count)",
            min_value=0,
            max_value=10,
            value=int(inputs.household.number_of_children),
            step=1,
            help="Total children needing care in the modeled period.",
        )
    )

    st.divider()
    st.header("Income Inputs")
    spouse_col_a, spouse_col_b = st.columns(2)
    with spouse_col_a:
        _render_spouse_inputs(inputs.spouse_a, "Spouse A", "spouse_a")
    with spouse_col_b:
        _render_spouse_inputs(inputs.spouse_b, "Spouse B", "spouse_b")

    st.divider()
    st.header("Childcare Inputs (all children)")
    childcare_options = ["daycare center", "home daycare", "nanny", "nanny share", "family care", "custom"]
    inputs.childcare.care_type = st.selectbox(
        "Care type",
        options=childcare_options,
        index=childcare_options.index(inputs.childcare.care_type),
        help="Select the primary care arrangement for cost framing.",
    )
    child_col_1, child_col_2, child_col_3 = st.columns(3)
    with child_col_1:
        inputs.childcare.daycare_tuition_per_child = st.number_input(
            "Total monthly daycare tuition",
            min_value=0.0,
            value=float(inputs.childcare.daycare_tuition_per_child / 12.0),
            step=500.0,
            help="Enter one combined monthly tuition amount. Converted to annual internally.",
        ) * 12.0
        inputs.childcare.registration_fees = st.number_input(
            "Monthly registration fee equivalent",
            min_value=0.0,
            value=float(inputs.childcare.registration_fees / 12.0),
            step=50.0,
            help="Monthly equivalent of registration costs; converted to annual internally.",
        ) * 12.0
        inputs.childcare.annual_supply_fees = st.number_input(
            "Monthly supply fee equivalent",
            min_value=0.0,
            value=float(inputs.childcare.annual_supply_fees / 12.0),
            step=50.0,
            help="Monthly equivalent of supply costs; converted to annual internally.",
        ) * 12.0
    with child_col_2:
        inputs.childcare.meal_fees = st.number_input(
            "Monthly meal fees",
            min_value=0.0,
            value=float(inputs.childcare.meal_fees / 12.0),
            step=50.0,
            help="Monthly meal costs; converted to annual internally.",
        ) * 12.0
        inputs.childcare.transportation_cost = st.number_input(
            "Monthly transportation cost",
            min_value=0.0,
            value=float(inputs.childcare.transportation_cost / 12.0),
            step=50.0,
            help="Monthly transportation costs; converted to annual internally.",
        ) * 12.0
        inputs.childcare.late_fee_estimate = st.number_input(
            "Monthly late fee estimate",
            min_value=0.0,
            value=float(inputs.childcare.late_fee_estimate / 12.0),
            step=25.0,
            help="Monthly late-fee estimate; converted to annual internally.",
        ) * 12.0
    with child_col_3:
        inputs.childcare.backup_care_babysitter_cost = st.number_input(
            "Monthly backup care / babysitter cost",
            min_value=0.0,
            value=float(inputs.childcare.backup_care_babysitter_cost / 12.0),
            step=50.0,
            help="Monthly backup-care costs; converted to annual internally.",
        ) * 12.0
        inputs.childcare.school_break_summer_care_cost = st.number_input(
            "Monthly school-break / summer care equivalent",
            min_value=0.0,
            value=float(inputs.childcare.school_break_summer_care_cost / 12.0),
            step=50.0,
            help="Monthly equivalent for school-break/summer care; converted to annual internally.",
        ) * 12.0
        inputs.childcare.daycare_months_per_year = st.number_input(
            "Daycare months per year",
            min_value=0.0,
            max_value=12.0,
            value=float(inputs.childcare.daycare_months_per_year),
            step=1.0,
            help="Supports partial-year daycare modeling.",
        )
    inputs.childcare.expected_childcare_inflation = st.number_input(
        "Expected childcare inflation (%)",
        min_value=0.0,
        max_value=30.0,
        value=float(inputs.childcare.expected_childcare_inflation * 100.0),
        step=0.1,
        format="%.2f",
        help="Annual growth rate applied to childcare costs in multi-year projections.",
    ) / 100.0

    st.divider()
    st.header("Work-Related Costs")
    work_col_a, work_col_b = st.columns(2)
    with work_col_a:
        _render_work_cost_inputs(inputs.work_costs_a, "Spouse A Work Costs", "work_a", inputs.household.tax_year)
    with work_col_b:
        _render_work_cost_inputs(inputs.work_costs_b, "Spouse B Work Costs", "work_b", inputs.household.tax_year)

    st.divider()
    st.header("Benefits and Lost Benefits")
    benefit_col_1, benefit_col_2, benefit_col_3 = st.columns(3)
    with benefit_col_1:
        inputs.benefits.family_health_insurance_cost_difference_if_leave = st.number_input(
            "Family health-insurance cost difference if one spouse leaves (Annual)",
            min_value=0.0,
            value=float(inputs.benefits.family_health_insurance_cost_difference_if_leave),
            step=100.0,
            help="Annual added household cost if one spouse exits workforce and coverage changes.",
        )
        inputs.benefits.pension_accrual_value = st.number_input(
            "Pension accrual value (Annual)",
            min_value=0.0,
            value=float(inputs.benefits.pension_accrual_value),
            step=100.0,
        )
        inputs.benefits.stock_comp_bonus_value = st.number_input(
            "Stock compensation / bonus value (Annual)",
            min_value=0.0,
            value=float(inputs.benefits.stock_comp_bonus_value),
            step=100.0,
        )
    with benefit_col_2:
        inputs.benefits.life_disability_insurance_value = st.number_input(
            "Life/disability insurance value (Annual)",
            min_value=0.0,
            value=float(inputs.benefits.life_disability_insurance_value),
            step=50.0,
        )
        inputs.benefits.pto_value = st.number_input(
            "PTO value (Annual)",
            min_value=0.0,
            value=float(inputs.benefits.pto_value),
            step=50.0,
        )
        inputs.benefits.paid_parental_leave_value = st.number_input(
            "Paid parental leave value (Annual)",
            min_value=0.0,
            value=float(inputs.benefits.paid_parental_leave_value),
            step=50.0,
        )
    with benefit_col_3:
        inputs.benefits.other_employer_benefits = st.number_input(
            "Other employer benefits (Annual)",
            min_value=0.0,
            value=float(inputs.benefits.other_employer_benefits),
            step=50.0,
        )
        inputs.benefits.dependent_care_fsa_availability = st.checkbox(
            "Check here if a Dependent-Care FSA is available through an employer",
            value=bool(inputs.benefits.dependent_care_fsa_availability),
            help="Checked = available. Unchecked = not available. If unchecked, dependent-care FSA contributions are ignored.",
        )
        st.caption(
            f"Dependent-Care FSA status: {'Available' if inputs.benefits.dependent_care_fsa_availability else 'Not available'}"
        )

    st.divider()
    st.header("Stay-at-Home / Household Production Values")
    stay_col_1, stay_col_2, stay_col_3 = st.columns(3)
    with stay_col_1:
        inputs.stay_home_values.childcare_personally_provided_value = st.number_input(
            "Monthly value of childcare personally provided",
            min_value=0.0,
            value=float(inputs.stay_home_values.childcare_personally_provided_value / 12.0),
            step=100.0,
            help="Monthly value of care provided at home; converted to annual internally.",
        ) * 12.0
        inputs.stay_home_values.extra_household_labor_value = st.number_input(
            "Monthly value of extra household labor",
            min_value=0.0,
            value=float(inputs.stay_home_values.extra_household_labor_value / 12.0),
            step=100.0,
            help="Monthly value of additional home labor; converted to annual internally.",
        ) * 12.0
    with stay_col_2:
        inputs.stay_home_values.reduction_outsourced_cleaning = st.number_input(
            "Monthly reduction in outsourced cleaning",
            min_value=0.0,
            value=float(inputs.stay_home_values.reduction_outsourced_cleaning / 12.0),
            step=50.0,
            help="Monthly savings from less outsourced cleaning; converted to annual internally.",
        ) * 12.0
        inputs.stay_home_values.reduction_food_delivery_takeout = st.number_input(
            "Monthly reduction in food delivery/takeout",
            min_value=0.0,
            value=float(inputs.stay_home_values.reduction_food_delivery_takeout / 12.0),
            step=50.0,
            help="Monthly savings from reduced delivery/takeout; converted to annual internally.",
        ) * 12.0
    with stay_col_3:
        inputs.stay_home_values.flexibility_emergency_coverage_value = st.number_input(
            "Monthly flexibility / emergency coverage value",
            min_value=0.0,
            value=float(inputs.stay_home_values.flexibility_emergency_coverage_value / 12.0),
            step=50.0,
            help="Monthly value of flexibility/emergency coverage; converted to annual internally.",
        ) * 12.0
        inputs.stay_home_values.custom_monthly_household_savings_if_stay_home = st.number_input(
            "Additional custom monthly household savings if spouse stays home",
            min_value=0.0,
            value=float(inputs.stay_home_values.custom_monthly_household_savings_if_stay_home),
            step=25.0,
            help="Extra monthly savings added directly on top of the fields above.",
        )

    st.divider()
    st.header("Long-Term Career Effects (Optional)")
    st.caption(
        "Keep this section simple. If unsure, leave values at 0. These are planning estimates, not exact forecasts."
    )

    # Advanced percentage penalty inputs are intentionally disabled in the UI
    # to keep the section accessible for everyday use.
    inputs.career_effects.expected_reentry_wage_penalty_pct = 0.0
    inputs.career_effects.probability_adjusted_promotion_loss = 0.0
    inputs.career_effects.skill_depreciation_penalty = 0.0

    spouse_b_income, projected_retirement_impact, projected_ss_proxy = _project_spouse_b_career_impacts(inputs)
    auto_project_career_impacts = st.checkbox(
        "Auto-calculate retirement + Social Security projections from Spouse B income",
        value=st.session_state.get("career_auto_projection", True),
        key="career_auto_projection",
        help="Uses Spouse B annual income entered above (salary + bonus + self-employment). Turn off to manually enter values.",
    )
    st.caption(
        f"Spouse B annual income used for projection: {format_currency(spouse_b_income)} (salary + bonus + self-employment)."
    )

    career_col_1, career_col_2 = st.columns(2)
    with career_col_1:
        inputs.career_effects.years_out_of_workforce = int(
            st.number_input(
                "Years reduced/away from full-time work (Years)",
                min_value=0,
                max_value=30,
                value=int(inputs.career_effects.years_out_of_workforce),
                step=1,
                help="How many years this work-pattern change is expected to affect career trajectory.",
            )
        )
        inputs.career_effects.custom_career_penalty_annual_amount = st.number_input(
            "Estimated annual career income impact (Annual)",
            min_value=0.0,
            value=float(inputs.career_effects.custom_career_penalty_annual_amount),
            step=100.0,
            help="Optional estimate for reduced long-term earnings growth or slower advancement.",
        )
    with career_col_2:
        if auto_project_career_impacts:
            inputs.career_effects.retirement_contribution_loss = projected_retirement_impact
            inputs.career_effects.social_security_lifetime_earnings_impact_proxy = projected_ss_proxy
            st.metric(
                "Projected annual retirement savings impact (Annual)",
                format_currency(projected_retirement_impact),
            )
            st.caption(
                "Auto-projection: employee retirement contribution plus estimated employer match from Spouse B income settings."
            )
            st.metric(
                "Projected annual Social Security impact proxy (Annual)",
                format_currency(projected_ss_proxy),
            )
            st.caption("Auto-projection using Social Security wage-base logic from Spouse B annual income.")
        else:
            inputs.career_effects.retirement_contribution_loss = st.number_input(
                "Estimated annual retirement savings impact (Annual)",
                min_value=0.0,
                value=float(inputs.career_effects.retirement_contribution_loss),
                step=100.0,
                key="career_retirement_loss_manual",
                help="Manual override. Estimate how much lower annual retirement savings could be.",
            )
            inputs.career_effects.social_security_lifetime_earnings_impact_proxy = st.number_input(
                "Estimated annual Social Security impact proxy (Annual)",
                min_value=0.0,
                value=float(inputs.career_effects.social_security_lifetime_earnings_impact_proxy),
                step=100.0,
                key="career_ss_proxy_manual",
                help="Manual override. Estimate a yearly proxy amount for long-run Social Security impact.",
            )

    if include_scenario_d:
        st.divider()
        st.header("Scenario D: Part-Time / Hybrid")
        hybrid_col_1, hybrid_col_2 = st.columns(2)
        with hybrid_col_1:
            inputs.hybrid.spouse_a_work_fraction = st.slider(
                "Spouse A work fraction",
                min_value=0.0,
                max_value=1.0,
                value=float(inputs.hybrid.spouse_a_work_fraction),
                step=0.05,
                help="0 = not working, 1 = full-time equivalent.",
            )
            inputs.hybrid.spouse_b_work_fraction = st.slider(
                "Spouse B work fraction",
                min_value=0.0,
                max_value=1.0,
                value=float(inputs.hybrid.spouse_b_work_fraction),
                step=0.05,
            )
        with hybrid_col_2:
            inputs.hybrid.childcare_paid_fraction = st.slider(
                "Paid childcare fraction",
                min_value=0.0,
                max_value=1.0,
                value=float(inputs.hybrid.childcare_paid_fraction),
                step=0.05,
                help="Fraction of baseline paid-care pattern used in Scenario D.",
            )
            inputs.hybrid.daycare_months = st.slider(
                "Daycare months (Scenario D)",
                min_value=0.0,
                max_value=12.0,
                value=float(inputs.hybrid.daycare_months),
                step=1.0,
            )

        d_override_a = st.checkbox(
            "Scenario D manual earned-income override for Spouse A",
            value=inputs.hybrid.spouse_a_earned_income_override is not None,
            help="Applies only to Scenario D dependent-care earned-income limitations.",
        )
        if d_override_a:
            default_a = 0.0 if inputs.hybrid.spouse_a_earned_income_override is None else float(inputs.hybrid.spouse_a_earned_income_override)
            inputs.hybrid.spouse_a_earned_income_override = st.number_input(
                "Scenario D Spouse A earned-income override (Annual)",
                min_value=0.0,
                value=default_a,
                step=100.0,
                key="hybrid_override_a",
            )
        else:
            inputs.hybrid.spouse_a_earned_income_override = None

        d_override_b = st.checkbox(
            "Scenario D manual earned-income override for Spouse B",
            value=inputs.hybrid.spouse_b_earned_income_override is not None,
            help="Applies only to Scenario D dependent-care earned-income limitations.",
        )
        if d_override_b:
            default_b = 0.0 if inputs.hybrid.spouse_b_earned_income_override is None else float(inputs.hybrid.spouse_b_earned_income_override)
            inputs.hybrid.spouse_b_earned_income_override = st.number_input(
                "Scenario D Spouse B earned-income override (Annual)",
                min_value=0.0,
                value=default_b,
                step=100.0,
                key="hybrid_override_b",
            )
        else:
            inputs.hybrid.spouse_b_earned_income_override = None
    else:
        inputs.hybrid.spouse_a_earned_income_override = None
        inputs.hybrid.spouse_b_earned_income_override = None

    st.divider()
    _render_non_financial_inputs(inputs, selected_scenarios)

validation_issues = validate_inputs(inputs)
_update_session_inputs(inputs)

outputs = run_calculations(inputs)
comparison_df = _scenario_summary_table(outputs)
comparison_df = comparison_df[comparison_df["Scenario"].isin(selected_scenarios)].copy()
projection_df = _projection_dataframe(outputs)
projection_df = projection_df[projection_df["Scenario"].isin(selected_scenarios)].copy()

with tab_results:
    st.header("Results")
    if validation_issues:
        st.error("Please review input issues before relying on results:")
        for issue in validation_issues:
            st.write(f"- {issue}")

    sorted_cumulative = comparison_df.sort_values("Cumulative Cash Flow (Total Horizon)", ascending=False)
    winner = sorted_cumulative.iloc[0]
    runner_up = sorted_cumulative.iloc[1] if len(sorted_cumulative) > 1 else sorted_cumulative.iloc[0]
    winner_name_short = str(winner["Name"]).split(": ", 1)[-1]
    annual_advantage = winner["Annual After-Tax Cash Flow"] - runner_up["Annual After-Tax Cash Flow"]
    monthly_advantage = annual_advantage / 12.0

    metric_cols = st.columns(4)
    metric_cols[0].metric("Top scenario", str(winner["Scenario"]))
    metric_cols[1].metric("Annual advantage", format_currency(annual_advantage))
    metric_cols[2].metric("Monthly advantage", format_currency(monthly_advantage))
    metric_cols[3].metric(
        "Winner cumulative cash flow",
        format_currency(winner["Cumulative Cash Flow (Total Horizon)"]),
    )
    st.caption(f"Winner: {winner['Scenario']} - {winner_name_short}")

    secondary_metrics = st.columns(3)
    secondary_metrics[0].metric("Break-even daycare cost", format_currency(outputs.break_even.break_even_daycare_cost))
    secondary_metrics[1].metric(
        "Break-even second-earner salary",
        format_currency(outputs.break_even.break_even_second_earner_salary),
    )
    secondary_metrics[2].metric(
        "Break-even hourly wage",
        f"${outputs.break_even.break_even_hourly_wage:,.2f}",
    )

    top_driver_labels = [
        row["variable"].replace("_", " ").title() for row in outputs.sensitivity_table[:3]
    ]
    annual_adv_display = format_currency(annual_advantage).replace("$", r"\$")
    monthly_adv_display = format_currency(monthly_advantage).replace("$", r"\$")
    st.subheader("Decision Snapshot")
    st.markdown(
        f"- **Winner:** {winner['Scenario']} - {winner_name_short}\n"
        f"- **Lead:** {annual_adv_display} annually ({monthly_adv_display} monthly)\n"
        f"- **Top drivers:** {', '.join(top_driver_labels) if top_driver_labels else 'N/A'}"
    )
    with st.expander("Show detailed narrative", expanded=False):
        runner_up_name_short = str(runner_up["Name"]).split(": ", 1)[-1]
        st.write(
            f"Across selected scenarios ({', '.join(selected_scenarios)}), "
            f"{winner_name_short} leads {runner_up_name_short} by {format_currency(annual_advantage)} per year "
            f"({format_currency(monthly_advantage)} per month)."
        )
        st.caption(DISCLAIMER_TEXT)

    st.subheader("Scenario Comparison Table")
    view_mode = st.radio("View", options=["Annual", "Monthly"], horizontal=True)
    display_df = comparison_df.copy()
    money_cols_to_scale = [
        "Annual After-Tax Cash Flow",
        "Taxes Paid",
        "Payroll Taxes",
        "Daycare Tax Savings",
        "Childcare Cost",
        "Work-Related Costs",
        "Retained Employer Benefits",
        "Lost Employer Benefits",
        "Household Outsourcing Savings",
        "Total Lost Wages",
    ]
    if view_mode == "Monthly":
        display_df[money_cols_to_scale] = display_df[money_cols_to_scale] / 12.0
        unit_suffix = "(Monthly)"
    else:
        unit_suffix = "(Annual)"
    display_df["After-Tax Cash Flow"] = display_df["Annual After-Tax Cash Flow"]
    comparison_display = display_df[
        [
            "Scenario",
            "Name",
            "After-Tax Cash Flow",
            "Taxes Paid",
            "Payroll Taxes",
            "Daycare Tax Savings",
            "Childcare Cost",
            "Work-Related Costs",
            "Retained Employer Benefits",
            "Lost Employer Benefits",
            "Household Outsourcing Savings",
            "Total Lost Wages",
            "Cumulative Cash Flow (Total Horizon)",
        ]
    ].rename(
        columns={
            "After-Tax Cash Flow": f"After-Tax Cash Flow {unit_suffix}",
            "Taxes Paid": f"Taxes Paid {unit_suffix}",
            "Payroll Taxes": f"Payroll Taxes {unit_suffix}",
            "Daycare Tax Savings": f"Daycare Tax Savings {unit_suffix}",
            "Childcare Cost": f"Childcare Cost {unit_suffix}",
            "Work-Related Costs": f"Work-Related Costs {unit_suffix}",
            "Retained Employer Benefits": f"Retained Employer Benefits {unit_suffix}",
            "Lost Employer Benefits": f"Lost Employer Benefits {unit_suffix}",
            "Household Outsourcing Savings": f"Household Outsourcing Savings {unit_suffix}",
            "Total Lost Wages": f"Total Lost Wages {unit_suffix}",
        }
    )
    comparison_numeric_cols = [col for col in comparison_display.columns if col not in {"Scenario", "Name"}]
    st.dataframe(
        comparison_display.style.format({col: "{:,.2f}" for col in comparison_numeric_cols}),
        use_container_width=True,
    )

    st.subheader("Charts")
    annual_fig = px.bar(
        comparison_df,
        x="Scenario",
        y="Annual After-Tax Cash Flow",
        color="Scenario",
        title="Annual After-Tax Household Cash Flow by Scenario",
        text_auto=".2s",
    )
    annual_fig.update_layout(showlegend=False)
    st.plotly_chart(annual_fig, use_container_width=True)

    cumulative_fig = px.line(
        projection_df,
        x="Year",
        y="Cumulative Cash Flow",
        color="Scenario",
        markers=True,
        title="Cumulative Cash Flow by Year",
    )
    st.plotly_chart(cumulative_fig, use_container_width=True)

    st.subheader("Projection Detail")
    projection_numeric_cols = [col for col in projection_df.columns if col != "Scenario"]
    st.dataframe(
        projection_df.style.format({col: "{:,.2f}" for col in projection_numeric_cols}),
        use_container_width=True,
    )

    st.subheader("Non-Financial Scorecard")
    non_fin_df = pd.DataFrame(outputs.non_financial_summary)
    non_fin_df = non_fin_df[non_fin_df["scenario"].isin(selected_scenarios)].copy()
    non_fin_numeric_cols = [col for col in non_fin_df.columns if col != "scenario"]
    non_fin_formatters = {
        col: (lambda x: "-" if pd.isna(x) else f"{x:,.2f}") for col in non_fin_numeric_cols
    }
    st.dataframe(non_fin_df.style.format(non_fin_formatters), use_container_width=True)

with tab_assumptions:
    st.header("Assumptions and Tax Configuration")
    st.write(
        "Detailed mode includes 2026-style federal brackets, payroll tax logic, and detailed state logic for CA, NY, IL, TX."
    )

    std_deduction_df = pd.DataFrame(
        [{"Filing Status": k, "Standard Deduction": v} for k, v in STANDARD_DEDUCTION_2026.items()]
    )
    st.subheader("Federal Standard Deduction")
    st.dataframe(std_deduction_df.style.format({"Standard Deduction": "{:,.0f}"}), use_container_width=True)

    st.subheader("Federal Brackets (Detailed Mode)")
    for filing_status, brackets in FEDERAL_BRACKETS_2026.items():
        bracket_df = pd.DataFrame(brackets, columns=["Upper Income", "Rate"])
        bracket_df["Upper Income"] = bracket_df["Upper Income"].apply(
            lambda value: "Infinity" if np.isinf(value) else f"{value:,.0f}"
        )
        bracket_df["Rate"] = bracket_df["Rate"].apply(lambda value: f"{value * 100:.2f}%")
        st.write(filing_status)
        st.dataframe(bracket_df, use_container_width=True)

    st.subheader("State Tax Handling")
    st.write("Detailed brackets: CA, NY. Flat tax: IL. No income tax: TX. All others use fallback profile rates.")
    st.json(STATE_TAX_CONFIG_2026["fallback_effective_rates"])

with tab_notes:
    st.header("Notes / Limitations")
    st.warning(DISCLAIMER_TEXT)
    st.info(DEPENDENT_CARE_NOTE)
    st.markdown(
        """
- This app provides estimates and not exact tax returns.
- State and local rules may materially differ from these approximations.
- Payroll/self-employment tax handling is modeled for planning and may not match final filings.
- Non-financial ratings are intentionally separate from financial outputs unless you opt in to blending.
- Use a tax professional for filing decisions and legal advice.
"""
    )
