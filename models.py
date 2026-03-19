from __future__ import annotations

from dataclasses import asdict, dataclass, field, fields
from typing import Any, Dict, List, Literal, Optional, Type

FilingStatus = Literal[
    "married_filing_jointly",
    "married_filing_separately",
    "single",
    "head_of_household",
]
TaxMode = Literal["detailed", "simple"]
CareType = Literal[
    "daycare center",
    "home daycare",
    "nanny",
    "nanny share",
    "family care",
    "custom",
]
ScenarioKey = Literal["A", "B", "C", "D"]


@dataclass
class HouseholdInput:
    filing_status: FilingStatus = "married_filing_jointly"
    state: str = "IL"
    number_of_children: int = 1
    child_ages: List[int] = field(default_factory=lambda: [2])
    years_to_model: int = 3
    inflation_rate: float = 0.03
    tax_mode: TaxMode = "detailed"
    tax_year: int = 2026


@dataclass
class TaxSettings:
    simple_federal_rate: float = 0.12
    simple_state_rate: float = 0.05
    simple_payroll_rate: float = 0.0765
    taxable_income_adjustment: float = 0.0


@dataclass
class SpouseIncomeInput:
    name: str = "Spouse"
    gross_annual_salary: float = 70000.0
    bonus_variable_comp: float = 5000.0
    self_employment_income: float = 0.0
    annual_raise_assumption: float = 0.03
    expected_promotion_bump_assumption: float = 0.08
    promotion_year: int = 2
    retirement_contribution_pct: float = 0.08
    health_insurance_payroll_deduction: float = 3000.0
    hsa_fsa_contributions: float = 2000.0
    dependent_care_fsa_contribution: float = 2500.0
    employer_retirement_match_pct: float = 0.5
    employer_match_cap: float = 0.06
    annual_employer_benefit_value_override: float = 0.0
    is_self_employed: bool = False
    earned_income_override: Optional[float] = None


@dataclass
class ChildcareInput:
    daycare_tuition_per_child: float = 0.0
    registration_fees: float = 0.0
    annual_supply_fees: float = 0.0
    meal_fees: float = 0.0
    transportation_cost: float = 0.0
    late_fee_estimate: float = 0.0
    backup_care_babysitter_cost: float = 0.0
    school_break_summer_care_cost: float = 0.0
    expected_childcare_inflation: float = 0.0
    care_type: CareType = "daycare center"
    daycare_months_per_year: float = 0.0


@dataclass
class WorkRelatedCostInput:
    commute_miles_per_week: float = 0.0
    commute_cost_per_mile: float = 0.67
    use_advanced_commute_costs: bool = False
    fuel_cost_per_gallon: float = 0.0
    vehicle_mpg: float = 25.0
    vehicle_year: int = 2020
    vehicle_value: float = 25000.0
    insurance_cost_monthly: float = 0.0
    auto_depreciation_estimate: bool = True
    auto_maintenance_estimate: bool = True
    auto_other_auto_estimate: bool = True
    maintenance_cost_per_mile: float = 0.0
    depreciation_cost_per_mile: float = 0.0
    other_auto_cost_per_mile: float = 0.0
    commute_time_hours_per_week: float = 0.0
    parking_tolls_transit: float = 0.0
    work_wardrobe: float = 0.0
    lunches_meals: float = 0.0
    licenses_dues: float = 0.0
    extra_convenience_spending: float = 0.0
    extra_outsourced_household_services: float = 0.0


@dataclass
class BenefitsInput:
    family_health_insurance_cost_difference_if_leave: float = 0.0
    pension_accrual_value: float = 0.0
    stock_comp_bonus_value: float = 0.0
    life_disability_insurance_value: float = 0.0
    pto_value: float = 0.0
    paid_parental_leave_value: float = 0.0
    dependent_care_fsa_availability: bool = False
    other_employer_benefits: float = 0.0


@dataclass
class StayAtHomeValueInput:
    childcare_personally_provided_value: float = 0.0
    extra_household_labor_value: float = 0.0
    reduction_outsourced_cleaning: float = 0.0
    reduction_food_delivery_takeout: float = 0.0
    flexibility_emergency_coverage_value: float = 0.0
    custom_monthly_household_savings_if_stay_home: float = 0.0


@dataclass
class CareerEffectsInput:
    expected_reentry_wage_penalty_pct: float = 0.0
    years_out_of_workforce: int = 0
    probability_adjusted_promotion_loss: float = 0.0
    skill_depreciation_penalty: float = 0.0
    retirement_contribution_loss: float = 0.0
    social_security_lifetime_earnings_impact_proxy: float = 0.0
    custom_career_penalty_annual_amount: float = 0.0


@dataclass
class HybridScenarioInput:
    spouse_a_work_fraction: float = 0.6
    spouse_b_work_fraction: float = 0.9
    childcare_paid_fraction: float = 0.7
    daycare_months: float = 10.0
    spouse_a_earned_income_override: Optional[float] = None
    spouse_b_earned_income_override: Optional[float] = None


@dataclass
class NonFinancialRating:
    schedule_flexibility: int = 5
    parental_stress: int = 5
    career_satisfaction: int = 5
    care_reliability: int = 5
    child_development_preference: int = 5
    family_preference: int = 5

    def average(self) -> float:
        values = [
            self.schedule_flexibility,
            self.parental_stress,
            self.career_satisfaction,
            self.care_reliability,
            self.child_development_preference,
            self.family_preference,
        ]
        return float(sum(values)) / float(len(values))


def _default_non_financial_ratings() -> Dict[str, NonFinancialRating]:
    return {
        "A": NonFinancialRating(),
        "B": NonFinancialRating(schedule_flexibility=7, parental_stress=6),
        "C": NonFinancialRating(schedule_flexibility=7, parental_stress=6),
        "D": NonFinancialRating(schedule_flexibility=6, parental_stress=6),
    }


@dataclass
class NonFinancialInput:
    ratings: Dict[str, NonFinancialRating] = field(default_factory=_default_non_financial_ratings)
    enable_blended_score: bool = False
    financial_weight: float = 0.7


@dataclass
class AppInputs:
    household: HouseholdInput = field(default_factory=HouseholdInput)
    tax_settings: TaxSettings = field(default_factory=TaxSettings)
    spouse_a: SpouseIncomeInput = field(default_factory=lambda: SpouseIncomeInput(name="Spouse A"))
    spouse_b: SpouseIncomeInput = field(default_factory=lambda: SpouseIncomeInput(name="Spouse B"))
    childcare: ChildcareInput = field(default_factory=ChildcareInput)
    work_costs_a: WorkRelatedCostInput = field(default_factory=WorkRelatedCostInput)
    work_costs_b: WorkRelatedCostInput = field(default_factory=WorkRelatedCostInput)
    benefits: BenefitsInput = field(default_factory=BenefitsInput)
    stay_home_values: StayAtHomeValueInput = field(default_factory=StayAtHomeValueInput)
    career_effects: CareerEffectsInput = field(default_factory=CareerEffectsInput)
    hybrid: HybridScenarioInput = field(default_factory=HybridScenarioInput)
    non_financial: NonFinancialInput = field(default_factory=NonFinancialInput)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, raw: Dict[str, Any]) -> "AppInputs":
        def _filtered_kwargs(data_cls: Type[Any], values: Dict[str, Any]) -> Dict[str, Any]:
            valid = {item.name for item in fields(data_cls)}
            return {k: v for k, v in values.items() if k in valid}

        non_financial_raw = raw.get("non_financial", {})
        ratings_raw = non_financial_raw.get("ratings", {})
        ratings: Dict[str, NonFinancialRating] = {}
        for key in ("A", "B", "C", "D"):
            ratings[key] = NonFinancialRating(**_filtered_kwargs(NonFinancialRating, ratings_raw.get(key, {})))

        return cls(
            household=HouseholdInput(**_filtered_kwargs(HouseholdInput, raw.get("household", {}))),
            tax_settings=TaxSettings(**_filtered_kwargs(TaxSettings, raw.get("tax_settings", {}))),
            spouse_a=SpouseIncomeInput(**_filtered_kwargs(SpouseIncomeInput, raw.get("spouse_a", {}))),
            spouse_b=SpouseIncomeInput(**_filtered_kwargs(SpouseIncomeInput, raw.get("spouse_b", {}))),
            childcare=ChildcareInput(**_filtered_kwargs(ChildcareInput, raw.get("childcare", {}))),
            work_costs_a=WorkRelatedCostInput(**_filtered_kwargs(WorkRelatedCostInput, raw.get("work_costs_a", {}))),
            work_costs_b=WorkRelatedCostInput(**_filtered_kwargs(WorkRelatedCostInput, raw.get("work_costs_b", {}))),
            benefits=BenefitsInput(**_filtered_kwargs(BenefitsInput, raw.get("benefits", {}))),
            stay_home_values=StayAtHomeValueInput(**_filtered_kwargs(StayAtHomeValueInput, raw.get("stay_home_values", {}))),
            career_effects=CareerEffectsInput(**_filtered_kwargs(CareerEffectsInput, raw.get("career_effects", {}))),
            hybrid=HybridScenarioInput(**_filtered_kwargs(HybridScenarioInput, raw.get("hybrid", {}))),
            non_financial=NonFinancialInput(
                ratings=ratings,
                enable_blended_score=non_financial_raw.get("enable_blended_score", False),
                financial_weight=non_financial_raw.get("financial_weight", 0.7),
            ),
        )


@dataclass
class TaxBreakdown:
    federal_income_tax: float
    state_income_tax: float
    payroll_tax: float
    social_security_tax: float
    medicare_tax: float
    additional_medicare_tax: float
    dependent_care_fsa_tax_savings: float
    dependent_care_credit: float
    total_taxes: float


@dataclass
class ScenarioResult:
    scenario_key: str
    scenario_name: str
    annual_after_tax_household_cash_flow: float
    monthly_after_tax_household_cash_flow: float
    annual_gross_income: float
    taxes_paid: float
    payroll_taxes_paid: float
    daycare_tax_savings: float
    lost_employer_benefits: float
    retained_employer_benefits: float
    work_related_cost_burden: float
    household_outsourcing_savings: float
    childcare_cost: float
    total_lost_wages: float
    long_term_career_penalty: float
    tax_breakdown: TaxBreakdown


@dataclass
class ProjectionYearResult:
    year: int
    annual_cash_flow: float
    cumulative_cash_flow: float
    childcare_cost: float
    gross_income: float
    taxes_paid: float
    career_penalty: float


@dataclass
class ScenarioProjection:
    scenario_key: str
    yearly: List[ProjectionYearResult]
    cumulative_total: float
    career_penalty_total: float


@dataclass
class BreakEvenResult:
    break_even_daycare_cost: float
    break_even_second_earner_salary: float
    break_even_hourly_wage: float


@dataclass
class CalculationOutputs:
    scenario_results: Dict[str, ScenarioResult]
    scenario_projections: Dict[str, ScenarioProjection]
    break_even: BreakEvenResult
    winner_scenario: str
    winner_metric: str
    sensitivity_table: List[Dict[str, Any]]
    decision_summary: str
    non_financial_summary: List[Dict[str, Any]]
