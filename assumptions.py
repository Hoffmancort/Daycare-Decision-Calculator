from __future__ import annotations

from typing import Dict, List, Tuple

TAX_YEAR_DEFAULT = 2026

FEDERAL_BRACKETS_2026: Dict[str, List[Tuple[float, float]]] = {
    "single": [
        (11925.0, 0.10),
        (48475.0, 0.12),
        (103350.0, 0.22),
        (197300.0, 0.24),
        (250525.0, 0.32),
        (626350.0, 0.35),
        (float("inf"), 0.37),
    ],
    "married_filing_jointly": [
        (23850.0, 0.10),
        (96950.0, 0.12),
        (206700.0, 0.22),
        (394600.0, 0.24),
        (501050.0, 0.32),
        (751600.0, 0.35),
        (float("inf"), 0.37),
    ],
    "married_filing_separately": [
        (11925.0, 0.10),
        (48475.0, 0.12),
        (103350.0, 0.22),
        (197300.0, 0.24),
        (250525.0, 0.32),
        (375800.0, 0.35),
        (float("inf"), 0.37),
    ],
    "head_of_household": [
        (17000.0, 0.10),
        (64850.0, 0.12),
        (103350.0, 0.22),
        (197300.0, 0.24),
        (250500.0, 0.32),
        (626350.0, 0.35),
        (float("inf"), 0.37),
    ],
}

STANDARD_DEDUCTION_2026: Dict[str, float] = {
    "single": 15100.0,
    "married_filing_jointly": 30200.0,
    "married_filing_separately": 15100.0,
    "head_of_household": 22700.0,
}

PAYROLL_TAX_CONFIG_2026 = {
    "social_security_employee_rate": 0.062,
    "social_security_employer_rate": 0.062,
    "medicare_employee_rate": 0.0145,
    "medicare_employer_rate": 0.0145,
    "social_security_wage_base": 180000.0,
    "additional_medicare_rate": 0.009,
    "additional_medicare_thresholds": {
        "single": 200000.0,
        "married_filing_jointly": 250000.0,
        "married_filing_separately": 125000.0,
        "head_of_household": 200000.0,
    },
    "self_employment_net_earnings_factor": 0.9235,
}

DEPENDENT_CARE_CONFIG_2026 = {
    "fsa_limit": {
        "single": 5000.0,
        "married_filing_jointly": 5000.0,
        "married_filing_separately": 2500.0,
        "head_of_household": 5000.0,
    },
    "credit_expense_cap_one_child": 3000.0,
    "credit_expense_cap_two_or_more": 6000.0,
    "credit_rate_min": 0.20,
    "credit_rate_max": 0.35,
    "credit_phaseout_start": 15000.0,
    "credit_phaseout_step_income": 2000.0,
    "credit_phaseout_step_rate": 0.01,
}

STATE_TAX_CONFIG_2026 = {
    "detailed": {
        "CA": {
            "type": "progressive",
            "brackets": {
                "single": [
                    (10756.0, 0.01),
                    (25499.0, 0.02),
                    (40245.0, 0.04),
                    (55866.0, 0.06),
                    (70606.0, 0.08),
                    (360659.0, 0.093),
                    (432787.0, 0.103),
                    (721314.0, 0.113),
                    (float("inf"), 0.123),
                ],
                "married_filing_jointly": [
                    (21512.0, 0.01),
                    (50998.0, 0.02),
                    (80490.0, 0.04),
                    (111732.0, 0.06),
                    (141212.0, 0.08),
                    (721318.0, 0.093),
                    (865574.0, 0.103),
                    (1442628.0, 0.113),
                    (float("inf"), 0.123),
                ],
                "married_filing_separately": [
                    (10756.0, 0.01),
                    (25499.0, 0.02),
                    (40245.0, 0.04),
                    (55866.0, 0.06),
                    (70606.0, 0.08),
                    (360659.0, 0.093),
                    (432787.0, 0.103),
                    (721314.0, 0.113),
                    (float("inf"), 0.123),
                ],
                "head_of_household": [
                    (21527.0, 0.01),
                    (51000.0, 0.02),
                    (65765.0, 0.04),
                    (81386.0, 0.06),
                    (96127.0, 0.08),
                    (490493.0, 0.093),
                    (588593.0, 0.103),
                    (980987.0, 0.113),
                    (float("inf"), 0.123),
                ],
            },
        },
        "NY": {
            "type": "progressive",
            "brackets": {
                "single": [
                    (8500.0, 0.04),
                    (11700.0, 0.045),
                    (13900.0, 0.0525),
                    (21400.0, 0.055),
                    (80650.0, 0.0585),
                    (215400.0, 0.0625),
                    (1077550.0, 0.0685),
                    (5000000.0, 0.0965),
                    (25000000.0, 0.1030),
                    (float("inf"), 0.1090),
                ],
                "married_filing_jointly": [
                    (17150.0, 0.04),
                    (23600.0, 0.045),
                    (27900.0, 0.0525),
                    (43000.0, 0.055),
                    (161550.0, 0.0585),
                    (323200.0, 0.0625),
                    (2155350.0, 0.0685),
                    (5000000.0, 0.0965),
                    (25000000.0, 0.1030),
                    (float("inf"), 0.1090),
                ],
                "married_filing_separately": [
                    (8500.0, 0.04),
                    (11700.0, 0.045),
                    (13900.0, 0.0525),
                    (21400.0, 0.055),
                    (80650.0, 0.0585),
                    (161550.0, 0.0625),
                    (1077550.0, 0.0685),
                    (5000000.0, 0.0965),
                    (25000000.0, 0.1030),
                    (float("inf"), 0.1090),
                ],
                "head_of_household": [
                    (12800.0, 0.04),
                    (17650.0, 0.045),
                    (20900.0, 0.0525),
                    (32200.0, 0.055),
                    (107650.0, 0.0585),
                    (269300.0, 0.0625),
                    (1616450.0, 0.0685),
                    (5000000.0, 0.0965),
                    (25000000.0, 0.1030),
                    (float("inf"), 0.1090),
                ],
            },
        },
        "IL": {
            "type": "flat",
            "rate": 0.0495,
        },
        "TX": {
            "type": "none",
            "rate": 0.0,
        },
    },
    "fallback_effective_rates": {
        "AL": 0.04,
        "AK": 0.0,
        "AZ": 0.025,
        "AR": 0.04,
        "CO": 0.044,
        "CT": 0.05,
        "DC": 0.06,
        "DE": 0.05,
        "FL": 0.0,
        "GA": 0.052,
        "HI": 0.07,
        "IA": 0.045,
        "ID": 0.055,
        "IN": 0.0315,
        "KS": 0.045,
        "KY": 0.045,
        "LA": 0.03,
        "MA": 0.05,
        "MD": 0.05,
        "ME": 0.06,
        "MI": 0.0425,
        "MN": 0.062,
        "MO": 0.045,
        "MS": 0.04,
        "MT": 0.055,
        "NC": 0.0475,
        "ND": 0.02,
        "NE": 0.05,
        "NH": 0.0,
        "NJ": 0.06,
        "NM": 0.045,
        "NV": 0.0,
        "OH": 0.035,
        "OK": 0.04,
        "OR": 0.07,
        "PA": 0.0307,
        "RI": 0.05,
        "SC": 0.05,
        "SD": 0.0,
        "TN": 0.0,
        "UT": 0.0485,
        "VA": 0.05,
        "VT": 0.06,
        "WA": 0.0,
        "WI": 0.05,
        "WV": 0.05,
        "WY": 0.0,
    },
}

SCENARIO_NAMES = {
    "A": "Scenario A: Both Spouses Work + Daycare",
    "B": "Scenario B: Spouse A Stays Home",
    "C": "Scenario C: Spouse B Stays Home",
    "D": "Scenario D: Custom Part-Time / Hybrid",
}

COMMUTE_MILE_RATE = 0.67
COMMUTE_TIME_VALUE_PER_HOUR = 22.0
FULL_TIME_HOURS_PER_YEAR = 2080.0

# Typical annualized vehicle-cost assumptions by vehicle age (years).
# Curves are tuples of (max_age_inclusive, annual_rate_of_vehicle_value).
VEHICLE_DEPRECIATION_CURVE = [
    (1, 0.20),
    (3, 0.15),
    (7, 0.10),
    (12, 0.07),
    (100, 0.05),
]
VEHICLE_MAINTENANCE_CURVE = [
    (3, 0.015),
    (7, 0.025),
    (12, 0.040),
    (100, 0.055),
]
VEHICLE_OTHER_AUTO_CURVE = [
    (3, 0.008),
    (7, 0.012),
    (12, 0.018),
    (100, 0.025),
]
VEHICLE_MAINTENANCE_BASE_ANNUAL = 150.0
VEHICLE_OTHER_AUTO_BASE_ANNUAL = 200.0

SENSITIVITY_DEFAULT_SWINGS = {
    "daycare_cost": 0.20,
    "second_earner_income": 0.20,
    "marginal_tax_rate": 0.20,
    "health_insurance_differential": 0.20,
    "employer_match_value": 0.20,
    "commute_cost": 0.20,
    "career_penalty": 0.20,
    "childcare_inflation": 0.20,
    "annual_raise": 0.20,
    "number_of_children": 0.20,
}

DISCLAIMER_TEXT = (
    "This calculator provides financial estimates only and does not constitute tax, legal, "
    "or investment advice. Tax outcomes are approximate, and state-specific rules may differ."
)

DEPENDENT_CARE_NOTE = (
    "Dependent-care estimates include employer dependent-care FSA and federal child/dependent-care "
    "credit coordination. Expenses used for FSA are excluded from credit calculations."
)
