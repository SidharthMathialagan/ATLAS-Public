"""Conditional borrower operating model. Contractual payments require separate evidence."""
import math

from credit_operating import fixed_cost_projection


def compare_operating_models(*, sales, ebit, da, cfo, cash_interest, growth, margin_pp, fixed_share,
                             realization, additional_wc, cash_investment):
    amounts = (sales, ebit, da, cfo, cash_interest, growth, margin_pp, fixed_share,
               realization, additional_wc, cash_investment)
    if not all(math.isfinite(x) for x in amounts) or min(da, cash_interest, cash_investment) < 0:
        raise ValueError("Use finite, period-aligned assumptions and nonnegative interest, depreciation and investment.")
    inputs = {"sales": sales, "ebit": ebit, "da": da, "cfo": cfo, "net_cash_interest": cash_interest}
    case = {"revenue_change": growth, "margin_change_pp": margin_pp, "fixed_operating_cost_share": fixed_share,
            "ebitda_cash_realization": realization}
    fixed = fixed_cost_projection(inputs, case)
    ebitda = ebit + da
    margin = ebitda * (1 + growth) + fixed["sales"] * margin_pp / 100
    original_cash = cfo + cash_interest + (margin - ebitda) * realization
    rows = []
    for name, earnings, cash in (("Percentage-margin model", margin, original_cash),
                                 ("Fixed-cost model", fixed["ebitda"], fixed["pre_interest_cfo"])):
        rows.append({"Method": name, "Revenue (USDm)": fixed["sales"], "EBITDA (USDm)": earnings,
                     "EBITDA margin (%)": earnings / fixed["sales"] * 100 if fixed["sales"] else None,
                     "Pre-interest cash (USDm)": cash, "Incremental working-capital use (USDm)": additional_wc,
                     "Cash investment (USDm)": cash_investment,
                     "Conditional cash before debt service (USDm)": cash - additional_wc - cash_investment})
    return rows, fixed


def carrying_reconciliation(reported, instruments, tolerance=.01):
    """Reconcile one carrying-value perimeter, keeping principal separate."""
    if reported is None or not instruments:
        return None
    values = [row["Carrying value (USDm)"] for row in instruments]
    if any(value is None for value in values):
        return None
    total = sum(values)
    return {"Recorded carrying value (USDm)": total, "Reported carrying value (USDm)": reported,
            "Unexplained difference (USDm)": reported - total,
            "Within reconciliation tolerance": abs(reported - total) <= tolerance}


def funding_bridge(opening, cfads, service, other_uses, capacity, net_refinancing, minimum_cash):
    """Conditional single-period funding bridge shared by independently reviewed borrowers."""
    before = opening + cfads - service - other_uses + net_refinancing
    draw = min(capacity, max(0, minimum_cash - before))
    cash = before + draw
    return {"Coverage proxy (×)": cfads / service if service > 0 else None,
            "Draw (USDm)": draw, "Closing cash (USDm)": max(0, cash),
            "Unmet funding (USDm)": max(0, -cash), "Buffer deficit (USDm)": max(0, minimum_cash - cash)}
