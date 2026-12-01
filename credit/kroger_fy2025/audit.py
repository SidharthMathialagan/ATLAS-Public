"""Regenerate the frozen Kroger credit audit ledger without a data connection."""
import csv
import sys
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def read_table(name):
    with (ROOT / name).open(newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


def leverage(numerator, denominator):
    if numerator is None or denominator is None or denominator <= 0:
        return None
    return numerator / denominator


def build_schedule():
    facts = read_table("facts.csv")
    values = {row["id"]: Decimal(row["value"]) for row in facts}
    rows = [
        (row["id"], row["value"], row["unit"], "Reported", f'{row["source"]} {row["locator"]}')
        for row in facts
    ]

    def add(key, value, detail, unit="USDm", status="Calculated"):
        shown = "" if value is None else format(value, ".6f").rstrip("0").rstrip(".")
        rows.append((key, shown, unit, status, detail))
        return value

    def total(keys):
        return sum(values[key] for key in keys.split())

    v = values
    ebitda = add("atlas_ebitda", total("ebit da"), "ebit + da; no discretionary addbacks")
    cfo_bridge = total(
        "earnings_cf da fulfillment asset_impairment lease_amortization lifo stock_comp "
        "deferred_tax gain_assets invest_loss other_adjustment deposits_cf receivables_cf "
        "inventory_cf prepaids_cf payables_cf accrued_cf tax_balances_cf rent_liabilities_cf "
        "other_operating_cf"
    )
    add("cfo_bridge", cfo_bridge, "K cash flow statement signed earnings + all nonzero adjustments and operating balance movements")
    add("cfo_residual", cfo_bridge - v["cfo"], "cfo_bridge - cfo")
    for suffix in ("", "_fy24", "_fy23"):
        add("cash_after_ppe" + suffix, v["cfo" + suffix] - v["ppe_payments" + suffix],
            "cfo - ppe_payments for the matching fiscal year; inclusive of lease buyouts")
    ttm_cfo = add("aug_ttm_cfo", v["cfo"] + v["aug_cfo_ytd"] - v["prior_aug_cfo_ytd"],
                  "FY2025 CFO + current two quarters - comparable prior two quarters")
    ttm_ppe = add("aug_ttm_ppe", v["ppe_payments"] + v["aug_ppe_ytd"] - v["prior_aug_ppe_ytd"],
                  "FY2025 PP&E cash payments + current two quarters - comparable prior two quarters")
    add("aug_ttm_cash_after_ppe", ttm_cfo - ttm_ppe, "August TTM CFO less August TTM PP&E cash payments")
    add("cash_after_ppe_and_distributions", v["cfo"] - total("ppe_payments dividends repurchases"),
        "CFO less PP&E cash payments, cash dividends and treasury stock purchases; before other flows")
    ppe_ex_buyouts = add("ppe_cash_ex_buyouts", v["ppe_payments"] - v["lease_buyouts"],
                         "ppe_payments - lease_buyouts")
    add("capex_investment_residual", ppe_ex_buyouts + v["construction_payables_adjustment"] - v["issuer_capital_investment"],
        "ppe_cash_ex_buyouts + construction_payables_adjustment - issuer_capital_investment")
    working_capital = add("working_capital", v["receivables"] + v["fifo_inventory"] - v["lifo_reserve"] - v["accounts_payable"],
                          "Consolidated receivables + LIFO carrying inventory - accounts payable")
    prior_working_capital = add("prior_working_capital",
        v["prior_receivables"] + v["prior_fifo_inventory"] - v["prior_lifo_reserve"] - v["prior_accounts_payable"],
        "Prior-year receivables + LIFO carrying inventory - accounts payable")
    wc_cash = add("working_capital_cash_flow", total("receivables_cf inventory_cf payables_cf"),
                  "Signed cash flow statement movements for these three lines")
    add("balance_implied_wc_release", prior_working_capital - working_capital, "prior_working_capital - working_capital")
    add("working_capital_reconciliation_gap", prior_working_capital - working_capital - wc_cash,
        "Balance-sheet implied release less cash-flow movements; residual unallocated")
    add("net_interest_ebit_coverage", leverage(v["ebit"], v["net_interest"]), "ebit / net_interest", "x")
    add("net_interest_ebitda_coverage", leverage(ebitda, v["net_interest"]), "atlas_ebitda / net_interest", "x")
    add("interest_cash_arithmetic_residual", v["gross_cash_longterm_interest"] - v["net_cash_interest"] - v["interest_income"],
        "Cash interest difference less approximately reported accrual interest income; does not establish cash receipts")
    pre_interest_proxy = add("pre_interest_cfo_proxy", total("cfo net_cash_interest"),
                             "cfo + reported cash paid for net interest; treats supplemental net amount as embedded in CFO",
                             status="Calculated proxy")
    add("longterm_cash_interest_coverage_proxy", leverage(pre_interest_proxy, v["gross_cash_longterm_interest"]),
        "pre_interest_cfo_proxy / gross_cash_longterm_interest; historical long-term borrowing and finance leases only",
        "x", "Calculated proxy")
    debt = add("atlas_gross_funded_debt", total("current_debt longterm_debt commercial_paper"),
               "Audited current and noncurrent debt inclusive of finance leases + separately disclosed commercial paper")
    add("funded_debt_residual", debt - total("nonlease_debt finance_leases commercial_paper"),
        "atlas_gross_funded_debt - nonlease_debt - finance_leases - commercial_paper")
    add("atlas_gross_leverage", leverage(debt, ebitda), "atlas_gross_funded_debt / atlas_ebitda", "x")
    add("audited_vs_release_current", v["current_debt"] - v["release_current_debt"], "current_debt - release_current_debt")
    add("audited_vs_release_noncurrent", v["longterm_debt"] - v["release_longterm_debt"], "longterm_debt - release_longterm_debt")
    add("audited_vs_release_total_debt", debt - v["release_gross_debt"],
        "atlas_gross_funded_debt - release_gross_debt; retain both source values")
    add("cash_line_minus_release_investments", v["cash"] - v["release_temp_investments"],
        "Consolidated cash and temporary investments minus Table 5 temporary investments; no eligibility inference")
    for prefix, cp, loc in (("", "commercial_paper", "revolver_loc"), ("aug_", "aug_cp", "aug_loc")):
        draw = "revolver_draws" if not prefix else "aug_draws"
        add(prefix + "indicated_undrawn_revolver", v[prefix + "revolver"] - v[draw] - v[cp] - v[loc],
            "Commitment less drawn balance, backed commercial paper and capacity-reducing letters of credit")
    issuer_debt = add("investor_net_debt_rebuilt", v["release_gross_debt"] - v["release_temp_investments"],
                      "release_gross_debt - release_temp_investments")
    issuer_ebitda = add("investor_adjusted_ebitda_rebuilt",
        total("release_earnings lifo da net_interest release_tax invest_loss release_labor release_closures "
              "release_exec_comp release_litigation release_opioid release_intangibles release_severance fulfillment release_other"),
        "Sum of nonzero FY2025 earnings release Table 5 rows, retaining signed adjustments")
    add("investor_leverage_rebuilt", leverage(issuer_debt, issuer_ebitda), "Table 5 net debt / Table 5 adjusted EBITDA", "x")
    add("reported_covenant_headroom", v["covenant_limit"] - v["reported_contract_ratio"],
        "Applicable 3.50 maximum less 10-K reported 1.54; historical ratio headroom on issuer disclosure", "x")
    implied = add("implied_contract_net_debt", v["reported_contract_ratio"] * issuer_ebitda,
        "Assumes Table 5 EBITDA equals the lender-test denominator and treats 1.54 as unrounded",
        status="Calculated diagnostic")
    add("implied_contract_net_debt_lower", (v["reported_contract_ratio"] - Decimal(".005")) * issuer_ebitda,
        "Same EBITDA proxy; lower edge if ratio rounded to nearest hundredth", status="Calculated diagnostic")
    add("implied_contract_net_debt_upper", (v["reported_contract_ratio"] + Decimal(".005")) * issuer_ebitda,
        "Same EBITDA proxy; exclusive upper edge if ratio rounded to nearest hundredth", status="Calculated diagnostic")
    add("implied_net_debt_gap", issuer_debt - implied,
        "Table 5 net debt less conditionally implied covenant net debt; unexplained rather than attributed",
        status="Calculated diagnostic")
    maturities = read_table("maturities.csv")
    for row in maturities:
        for key in ("debt_principal", "debt_interest", "finance_lease_gross", "operating_lease_gross"):
            locator = "K MD&A contractual obligations" if key == "debt_interest" else "K MD&A contractual obligations and Notes 5 or 9"
            add(f'{key}_{row["fiscal_bucket"]}', Decimal(row[key]), locator, status="Reported")
        add(f'funded_cash_payments_{row["fiscal_bucket"]}',
            sum(Decimal(row[key]) for key in ("debt_principal", "debt_interest", "finance_lease_gross")),
            "Debt principal + disclosed debt interest + gross finance lease payments")
    totals = {key: sum(Decimal(row[key]) for row in maturities) for key in maturities[0] if key != "fiscal_bucket"}
    add("maturity_principal_residual", totals["debt_principal"] - v["nonlease_debt"],
        "Disclosed fiscal-year principal total - Note 5 nonlease debt")
    for lease in ("finance_lease", "operating_lease"):
        liability = "finance_leases" if lease == "finance_lease" else "operating_leases"
        add(lease + "_schedule_residual", totals[lease + "_gross"] - v[lease + "_imputed_interest"] - v[liability],
            "Gross payments less disclosed imputed interest less carrying liability")
    for key, unit, reason in (
        ("eligible_unrestricted_cash", "USDm", "Available unrestricted cash by obligor and location was not substantiated"),
        ("atlas_net_leverage", "x", "Eligible cash is missing"),
        ("gross_accrual_interest", "USDm", "Net interest and interest income do not provide a verified gross borrowing-only expense"),
        ("maintenance_capex", "USDm", "No verified maintenance and growth split"),
        ("independent_contract_net_debt", "USDm", "Lender debt and investment adjustments plus eligible per-site Ocado exclusion absent"),
        ("independent_contract_ebitda", "USDm", "Issuer bridge available; lender adjustments including Ocado interest and pro forma effects unavailable"),
        ("independent_contract_ratio", "x", "Contractual numerator and denominator not independently verified"),
        ("dscr", "x", "Cash available before debt service and matched scheduled debt service need a dated bridge"),
        ("forward_liquidity_gap", "USDm", "Missing usable cash and aligned monthly sources and uses"),
        ("rolling_12m_principal", "USDm", "Fiscal buckets do not establish precise rolling dates for every obligation"),
        ("rolling_24m_principal", "USDm", "Fiscal buckets do not establish precise rolling dates for every obligation"),
    ):
        add(key, None, reason, unit, "Missing")
    return rows


def main():
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(("id", "value", "unit", "evidence", "source_or_formula"))
    writer.writerows(build_schedule())


if __name__ == "__main__":
    main()
