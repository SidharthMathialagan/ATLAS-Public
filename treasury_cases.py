"""Reviewed annual Treasury evidence and shared conditional funding inputs."""
import math

from borrower_scenarios import compare_operating_models, integrated_refinancing
from credit_reverse import scan

NVIDIA_NOTES = (
    (2026, 3.20, .6, 1000),
    (2028, 1.55, 2.4, 1250),
    (2030, 2.85, 4.2, 1500),
    (2031, 2.00, 5.4, 1250),
    (2040, 3.50, 14.2, 1000),
    (2050, 3.50, 24.2, 2000),
    (2060, 3.70, 34.2, 500),
)


def nvidia_note_buckets():
    explicit = tuple(sum(face for maturity, _, _, face in NVIDIA_NOTES if maturity == year)
                     for year in range(2026, 2031))
    return (*explicit, sum(face for maturity, _, _, face in NVIDIA_NOTES if maturity > 2030))


def nvidia_note_summary():
    principal = sum(face for _, _, _, face in NVIDIA_NOTES)
    return {"Principal (USDm)": principal,
            "Annual face-coupon run rate (USDm)": sum(face * coupon / 100 for _, coupon, _, face in NVIDIA_NOTES),
            "Weighted reported remaining term (years)": sum(face * term for _, _, term, face in NVIDIA_NOTES) / principal}


CASES = {
    "Verizon": {
        "reporting_date": "2025-12-31", "first_year": 2026, "fiscal_label": "FY2025",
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
        "reporting_date": "2025-12-31", "first_year": 2026, "fiscal_label": "FY2025",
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
    "Walmart": {
        "reporting_date": "2026-01-31", "first_year": 2027, "fiscal_label": "FY2026",
        "url": "https://www.sec.gov/Archives/edgar/data/104169/000010416926000055/wmt-20260131.htm",
        "note": "Notes 4–5 · Borrowings; Item 7 · Liquidity; Item 7A · Market Risk",
        "carrying": 38166, "bridge": (("Current long-term debt", 3542), ("Noncurrent long-term debt", 34624)),
        "maturities": (3542, 3237, 3389, 2143, 2600, 23255),
        "scope": "Issuer annual long-term debt schedule ties to carrying value. Short-term borrowings and leases are separate.",
        "sales": 706413, "ebit": 29825, "da": 14203, "cfo": 41565, "investment": 26642,
        "revolver": 15000, "rate_shock": 100,
        "comment": "The $15bn undrawn U.S. lines support commercial paper. Reported short-term borrowings were $6.6bn. "
                   "Item 7A reports 27% variable exposure after commercial paper and swaps, with about $100m annual "
                   "interest sensitivity at 100 bp. The figure is an issuer estimate. The operating illustration "
                   "uses cash-flow-statement D&A in its EBITDA proxy.",
    },
    "NVIDIA": {
        "reporting_date": "2026-01-25", "first_year": 2026, "fiscal_label": "FY2026",
        "url": "https://www.sec.gov/Archives/edgar/data/1045810/000104581026000021/nvda-20260125.htm",
        "note": "Note 11 · Debt; Item 7 · Outstanding Indebtedness",
        "carrying": 8468, "bridge": (("Senior note face principal", 8500),
                                      ("Unamortized discount and issuance costs", -32)),
        "maturities": nvidia_note_buckets(),
        "scope": "Calendar-year senior-note principal grouped from Note 11 tranches. Lease obligations are separate.",
        "sales": 215938, "ebit": 130387, "da": 2843, "cfo": 102718, "investment": 6042,
        "revolver": None, "rate_shock": None,
        "comment": "The $25bn commercial-paper program is a market funding program. No commercial paper was "
                   "outstanding at the statement date. Investment includes cash paid for property, equipment "
                   "and intangible assets. The note covenants are described as nonfinancial.",
    },
}


def maturity_buckets(first_year):
    return (*map(str, range(first_year, first_year + 5)), "Thereafter")


def evidence_rows(name):
    case = CASES[name]
    return [{"Period": bucket, "Reported maturity (USDm)": amount, "Reporting date": case["reporting_date"],
             "Source section": case["note"], "Source": case["url"], "Evidence": "Grouped from reviewed Note 11" if name == "NVIDIA" else "Reviewed filing"}
            for bucket, amount in zip(maturity_buckets(case["first_year"]), case["maturities"], strict=True)]


COMPARISON_INCLUDES_CASH_INPUTS = True


def comparison(names=("Verizon", "Union Pacific")):
    return [{"Borrower": name, "Reporting date": case["reporting_date"], "Debt carrying value (USDm)": case["carrying"],
             "Reported maturity total (USDm)": sum(case["maturities"]),
             "First-year maturities (USDm)": case["maturities"][0],
             "First-year share (%)": 100 * case["maturities"][0] / sum(case["maturities"]),
             "Operating cash flow (USDm)": case["cfo"], "Cash investment (USDm)": case["investment"],
             "Operating cash less cash investment (USDm)": case["cfo"] - case["investment"],
             "Reported undrawn revolver (USDm)": case["revolver"],
             "Reported annual interest increase at +100 bp (USDm)": case["rate_shock"],
             "Maturity scope": case["scope"], "Source": case["url"]}
            for name in names for case in (CASES[name],)]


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
        cases.append({"Replacement assumption": label, "Pre-interest operating cash (USDm)": operating_cash,
                      "Operating cash reduction (USDm)": operating_reduction,
                      "Incremental working-capital use (USDm)": incremental_wc,
                      "Cash investment (USDm)": investment, **row, **{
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

def annual_funding_waterfall(scenario):
    """Signed cash movements from the displayed scenario, before the nonnegative cash display floor."""
    flows = (
        ("Opening usable cash", scenario["Opening usable cash (USDm)"]),
        ("Pre-interest operating cash", scenario["Pre-interest operating cash (USDm)"]),
        ("Operating cash reduction", -scenario["Operating cash reduction (USDm)"]),
        ("Additional working capital", -scenario["Incremental working-capital use (USDm)"]),
        ("Cash investment", -scenario["Cash investment (USDm)"]),
        ("Existing principal within scope", -scenario["Existing principal due within selected service (USDm)"]),
        ("Existing interest within scope", scenario["Existing principal due within selected service (USDm)"]
         - scenario["Selected existing debt service (USDm)"]),
        ("Other cash uses", -scenario["Other cash uses (USDm)"]),
        ("Gross replacement proceeds", scenario["Replacement principal (USDm)"]),
        ("Upfront financing fee", -scenario["One-time financing fee (USDm)"]),
        ("Transition-year replacement interest", -scenario["Replacement interest in transition (USDm)"]),
        ("Accessible financing drawn", scenario["Draw (USDm)"]),
    )
    rows = []
    running = 0
    for item, amount in flows:
        running += amount
        rows.append({"Cash movement": item, "Change (USDm)": amount, "Running balance (USDm)": running})
    return rows


# Note 5 carrying balances in USDm, not raw local-currency face amounts.
WALMART_FOREIGN_DEBT_USDM = (("EUR", 1955), ("GBP", 3677), ("JPY", 388))
WALMART_CURRENCY_SWAP_NOTIONAL_USDM = 6020
WALMART_CURRENCY_SWAP_FAIR_VALUE_USDM = -920


def translate_walmart_debt_proxy(shocks_pct):
    """Apply isolated exchange changes to disclosed USD carrying amounts before hedging."""
    rows = []
    for currency, carrying in WALMART_FOREIGN_DEBT_USDM:
        shock = shocks_pct[currency]
        translated = translate_issued_principal(carrying, 1., shock)
        rows.append({"Debt denomination": currency, "Reported carrying value (USDm)": carrying,
                     "Currency appreciation vs USD (%)": shock,
                     "Conditional carrying-value proxy (USDm)": translated["Shocked principal (USDm)"],
                     "Gross change before hedging (USDm)": translated["Gross change (USDm)"]})
    return rows


EXXON_PREDECESSOR_FILING = "https://www.sec.gov/Archives/edgar/data/34088/000003408826000045/xom-20251231.htm"
EXXON_TRANSITION_FILING = "https://www.sec.gov/Archives/edgar/data/34088/000003408826000093/xom-20260630.htm"
EXXON_PREDECESSOR_NONCURRENT_FOREIGN_USDM = 7800


def exxon_predecessor_debt():
    """December 2025 predecessor only, with rounded debt-note currency splits."""
    return {"Notes and loans payable (USDm)": 9296, "Long-term debt (USDm)": 34241,
            "Reported carrying debt (USDm)": 9296 + 34241,
            "Current maturities included in notes and loans payable (rounded USDm)": 6200,
            "USD noncurrent debt (rounded USDm)": 26400,
            "Foreign noncurrent debt (rounded USDm)": EXXON_PREDECESSOR_NONCURRENT_FOREIGN_USDM,
            "Precise noncurrent carry less rounded currency split (USDm)":
                34241 - 26400 - EXXON_PREDECESSOR_NONCURRENT_FOREIGN_USDM}
