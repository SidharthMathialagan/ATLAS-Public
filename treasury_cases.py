"""Reviewed annual Treasury evidence and shared conditional funding inputs."""
import math

from borrower_scenarios import compare_operating_models, integrated_refinancing
from credit_reverse import scan

CASES = {
    "Verizon": {
        "url": "https://www.sec.gov/Archives/edgar/data/732712/000073271226000007/vz-20251231.htm",
        "note": "Note 7 · Debt; Item 7A · Market Risk; Item 7 · Liquidity",
        "carrying": 158150, "bridge": (("Maturity table total", 155817), ("Finance leases", 2511),
                                        ("Unamortized issuance costs", -619), ("Short-term vendor financing", 441)),
        "maturities": (17267, 9569, 13032, 8115, 11081, 96753),
        "scope": "Reported secured and unsecured long-term maturities; excludes finance leases and issuance costs.",
        "sales": 138191, "ebit": 29259, "da": 18349, "cfo": 37137, "investment": 17011, "revolver": 12000, "rate_shock": 340,
        "comment": "Verizon reports approximately 79% fixed debt after designated swaps. "
                   "Its 2025 position predates the January 2026 Frontier closing. "
                   "Investment includes capitalized software. The portfolio-wide effective rate is not a tranche coupon.",
    },
    "Union Pacific": {
        "url": "https://www.sec.gov/Archives/edgar/data/100885/000010088526000037/unp-20251231.htm",
        "note": "Note 14 · Debt; Item 7 · Liquidity",
        "carrying": 31814, "bridge": (("Contractual principal", 33492),
                                       ("Unamortized discounts and issuance costs", -1678)),
        "maturities": (1521, 1291, 1239, 1276, 753, 27412),
        "scope": "Reported aggregate principal; includes finance leases and equipment obligations.",
        "sales": 24510, "ebit": 9846, "da": 2465, "cfo": 9290, "investment": 3791, "revolver": 2000, "rate_shock": None,
        "comment": "The revolver also supports commercial paper. The separate receivables facility "
                   "had up to $600m undrawn subject to restrictions. Cash investment includes $311m of lease buyouts. "
                   "This historical case does not incorporate the proposed Norfolk Southern acquisition.",
    },
}
BUCKETS = ("2026", "2027", "2028", "2029", "2030", "Thereafter")


def evidence_rows(name):
    case = CASES[name]
    return [{"Period": bucket, "Reported maturity (USDm)": amount, "Reporting date": "2025-12-31",
             "Source section": case["note"], "Source": case["url"], "Evidence": "Reviewed filing"}
            for bucket, amount in zip(BUCKETS, case["maturities"], strict=True)]


def comparison():
    return [{"Borrower": name, "Debt carrying value (USDm)": case["carrying"],
             "Reported maturity total (USDm)": sum(case["maturities"]),
             "First-year maturities (USDm)": case["maturities"][0],
             "First-year share (%)": 100 * case["maturities"][0] / sum(case["maturities"]),
             "Operating cash less cash investment (USDm)": case["cfo"] - case["investment"],
             "Reported undrawn revolver (USDm)": case["revolver"],
             "Reported annual interest increase at +100 bp (USDm)": case["rate_shock"],
             "Maturity scope": case["scope"], "Source": case["url"]}
            for name, case in CASES.items()]


def funding_scenarios(name, *, opening, operating_cash, operating_reduction, incremental_wc, investment,
                      existing_interest, other, capacity, coupon, fee, fraction, term, amortize):
    """Funding uses analyst-provided pre-interest cash and scope-matched existing interest."""
    due = CASES[name]["maturities"][0]
    cfads = operating_cash - operating_reduction - incremental_wc - investment
    cases = []
    for label, proceeds in (("Full", due), ("Half", due / 2), ("None", 0)):
        row, repayments = integrated_refinancing(
            opening=opening, cfads=cfads, contractual_service=due + existing_interest,
            other_uses=other, capacity=capacity, minimum_cash=0,
            maturing=due, proceeds=proceeds, old_rate_pct=0, new_rate_pct=coupon,
            fee_pct=fee, replacement_year_fraction=fraction, term_years=term, equal_principal=amortize)
        # The old coupon for an aggregate maturity bucket is unsupported.
        for key in ("Old annual interest run rate (USDm)", "Annual interest change (USDm)"):
            del row[key]
        cases.append({"Replacement assumption": label, **row, **{
            f"Replacement principal due in year {year} after transition (USDm)": principal
            for year, principal in enumerate(repayments, 1)
        }})
    return cases


def operating_funding_scenarios(name, *, historical_interest, revenue_change, margin_pp, fixed_share,
                                realization, incremental_wc, investment, funding):
    """Feed projected pre-interest operating cash into the existing annual funding model."""
    case = CASES[name]
    projections, _ = compare_operating_models(
        sales=case["sales"], ebit=case["ebit"], da=case["da"], cfo=case["cfo"],
        cash_interest=historical_interest, growth=revenue_change, margin_pp=margin_pp,
        fixed_share=fixed_share, realization=realization, additional_wc=incremental_wc,
        cash_investment=investment,
    )
    return [
        {"Operating method": projection["Method"], "Projected EBITDA (USDm)": projection["EBITDA (USDm)"], **row}
        for projection in projections
        for row in funding_scenarios(
            name, operating_cash=projection["Pre-interest cash (USDm)"], operating_reduction=0,
            incremental_wc=incremental_wc, investment=investment, **funding,
        )
    ]


VERIZON_FX_ISSUANCES = (
    ("3.250% senior notes due 2032", "EUR", 1000),
    ("5.742% junior subordinated notes due 2056", "GBP", 1000),
)


def translate_issued_principal(principal, usd_per_unit, foreign_currency_change_pct):
    """Translate gross issued face amount at hypothetical USD per foreign unit."""
    if (not all(math.isfinite(x) for x in (principal, usd_per_unit, foreign_currency_change_pct))
            or principal <= 0 or usd_per_unit <= 0 or foreign_currency_change_pct <= -100):
        raise ValueError("Use a positive principal and FX rate and a shock above -100%.")
    starting = principal * usd_per_unit
    change = starting * foreign_currency_change_pct / 100
    return {"Reference principal (USDm)": starting, "Shocked principal (USDm)": starting + change,
            "Gross change (USDm)": change}


def covenant_debt_capacity(reported_ceiling, reported_debt, ebitda_change_pct, debt_change):
    """Scenario relative to issuer-disclosed debt capacity under an unchanged linear leverage limit."""
    if (not all(math.isfinite(x) for x in (reported_ceiling, reported_debt, ebitda_change_pct, debt_change))
            or reported_ceiling <= 0 or reported_debt < 0 or ebitda_change_pct <= -100
            or reported_debt + debt_change < 0):
        raise ValueError("Use positive capacity, nonnegative debt and a change above -100%.")
    ceiling = reported_ceiling * (1 + ebitda_change_pct / 100)
    debt = reported_debt + debt_change
    return {"Conditional debt capacity (USDm)": ceiling, "Conditional defined debt (USDm)": debt,
            "Capacity less defined debt (USDm)": ceiling - debt}

def reverse_borrower_funding(name, scenario_row, *, capacity, coupon, fee, fraction, term,
                             amortize, coverage_target, coupon_upper):
    """Re-run the displayed scenario on each tested change using the same annual bridge."""
    due = CASES[name]["maturities"][0]
    proceeds = scenario_row["Replacement principal (USDm)"]
    opening = scenario_row["Opening usable cash (USDm)"]
    settings = dict(opening=opening, cfads=scenario_row["Cash available for debt service (USDm)"],
                    contractual_service=scenario_row["Selected existing debt service (USDm)"],
                    other_uses=scenario_row["Other cash uses (USDm)"], capacity=capacity, minimum_cash=0,
                    maturing=due, proceeds=proceeds, old_rate_pct=0, new_rate_pct=coupon, fee_pct=fee,
                    replacement_year_fraction=fraction, term_years=term, equal_principal=amortize)

    def result(**changes):
        return integrated_refinancing(**(settings | changes))[0]

    def coverage(increase):
        return result(new_rate_pct=coupon + increase)["Coverage proxy (×)"] - coverage_target

    def funding(**changes):
        return -result(**changes)["Unmet funding (USDm)"]

    searches = (
        ("Coupon before coverage breach (%)", coupon, 1, coupon_upper - coupon, coverage),
        ("Coupon before funding shortfall (%)", coupon, 1, coupon_upper - coupon,
         lambda change: funding(new_rate_pct=coupon + change)),
        ("Upfront fee before funding shortfall (%)", fee, 1, 100 - fee,
         lambda change: funding(fee_pct=fee + change)),
        ("Minimum gross proceeds (USDm)", proceeds, -1, proceeds,
         lambda change: funding(proceeds=proceeds - change)),
        ("Minimum opening cash (USDm)", opening, -1, opening,
         lambda change: funding(opening=opening - change)),
        ("Minimum accessible financing (USDm)", capacity, -1, capacity,
         lambda change: funding(capacity=capacity - change)),
    )
    findings = []
    for label, start, direction, upper, check in searches:
        outcome = scan(check, upper)
        passing = outcome["low"]
        if outcome["status"] == "Outside tested range" and check(upper) >= 0:
            passing = upper
        findings.append({"Constraint": label, "Starting assumption": start, "Search distance": upper,
                         "Passing boundary or endpoint": None if passing is None else start + direction * passing,
                         **outcome})
    return findings
