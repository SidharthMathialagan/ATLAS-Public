"""Optional fixed-cost operating scenario calibrated to the reported base year."""
import math


def fixed_cost_projection(facts, scenario):
    sales = facts["sales"]
    historical_ebitda = facts["ebit"] + facts["da"]
    historical_cost = sales - historical_ebitda
    fixed_share = scenario["fixed_operating_cost_share"]
    realization = scenario.get("ebitda_cash_realization", 1)
    shock = scenario["margin_change_pp"] / 100
    growth = scenario["revenue_change"]
    if (not all(math.isfinite(x) for x in (sales, historical_cost, fixed_share, realization, shock, growth))
            or sales <= 0 or historical_cost < 0 or not 0 <= fixed_share <= 1
            or not 0 <= realization <= 1 or growth < -1):
        raise ValueError("The fixed-cost scenario needs nonnegative costs, sales and valid analyst assumptions.")
    projected_sales = sales * (1 + growth)
    fixed = historical_cost * fixed_share
    variable_rate = historical_cost * (1 - fixed_share) / sales - shock
    if variable_rate < 0:
        raise ValueError("The separate input-cost improvement implies negative variable operating costs.")
    contribution_rate = 1 - variable_rate
    variable = projected_sales * variable_rate
    ebitda = projected_sales - variable - fixed
    cash_adjustment = scenario.get("incremental_cash_adjustment", 0)
    if not math.isfinite(cash_adjustment):
        raise ValueError("Enter a finite incremental cash adjustment.")
    return {
        "sales": projected_sales, "fixed_cost": fixed, "variable_cost": variable,
        "ebitda": ebitda, "margin": ebitda / projected_sales if projected_sales > 0 else None,
        "pre_interest_cfo": (facts["cfo"] + facts["net_cash_interest"]
                             + (ebitda - historical_ebitda) * realization + cash_adjustment),
        "ebitda_break_even": fixed / contribution_rate if contribution_rate > 0 else None,
        "ebit_break_even": (fixed + facts["da"]) / contribution_rate if contribution_rate > 0 else None,
        "operating_leverage": projected_sales * contribution_rate / ebitda if ebitda > 0 else None,
    }


def incremental_working_capital(sales, cash_cost_base, days, changes):
    """Incremental uses at unchanged turnover bases, in USDm."""
    if days <= 0 or sales < 0 or cash_cost_base < 0 or not all(
            math.isfinite(x) for x in (sales, cash_cost_base, days, *changes)):
        raise ValueError("Working-capital timing needs finite, nonnegative bases and a positive fiscal day count.")
    dso, dio, dpo = changes
    return {"Receivables": sales * dso / days, "Inventory": cash_cost_base * dio / days,
            "Payables": -cash_cost_base * dpo / days}


def revised_capex(baseline, incremental, identified_discretionary, deferred):
    if (not all(math.isfinite(x) and x >= 0 for x in (baseline, incremental, identified_discretionary, deferred))
            or identified_discretionary > baseline or deferred > identified_discretionary):
        raise ValueError("Deferral must stay within the analyst-identified discretionary portion of baseline cash PP&E.")
    return baseline + incremental - deferred
