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


def refinancing_terms(*, maturing, proceeds, old_rate_pct, new_rate_pct, fee_pct):
    """Compare annual run rates after a maturity is repaid and partially or fully replaced."""
    values = (maturing, proceeds, old_rate_pct, new_rate_pct, fee_pct)
    if not all(math.isfinite(value) and value >= 0 for value in values):
        raise ValueError("Use finite nonnegative financing inputs.")
    if proceeds > maturing or fee_pct > 100:
        raise ValueError("Replacement principal cannot exceed maturities and fees cannot exceed proceeds.")
    old_interest = maturing * old_rate_pct / 100
    new_interest = proceeds * new_rate_pct / 100
    fee = proceeds * fee_pct / 100
    return {"Old annual interest run rate (USDm)": old_interest,
            "New annual interest run rate (USDm)": new_interest,
            "Annual interest change (USDm)": new_interest - old_interest,
            "One-time financing fee (USDm)": fee,
            "Net proceeds at issuance (USDm)": proceeds - fee,
            "Maturity cash required after net proceeds (USDm)": maturing - proceeds + fee}


def integrated_refinancing(*, opening, cfads, contractual_service, other_uses, capacity,
                           minimum_cash, maturing, proceeds, old_rate_pct, new_rate_pct,
                           fee_pct, replacement_year_fraction, term_years, equal_principal):
    """Annual bridge with fees netted at issuance and post-transition principal scheduled separately."""
    if (not all(math.isfinite(value) for value in
                (opening, cfads, contractual_service, other_uses, capacity, minimum_cash, replacement_year_fraction))
            or min(opening, other_uses, capacity, minimum_cash) < 0
            or contractual_service < maturing or not 0 <= replacement_year_fraction <= 1
            or not isinstance(term_years, int) or not 1 <= term_years <= 40):
        raise ValueError("Check funding inputs, transition timing and replacement term.")
    terms = refinancing_terms(maturing=maturing, proceeds=proceeds, old_rate_pct=old_rate_pct,
                              new_rate_pct=new_rate_pct, fee_pct=fee_pct)
    transition_interest = terms["New annual interest run rate (USDm)"] * replacement_year_fraction
    service = contractual_service + transition_interest
    net_proceeds = terms["Net proceeds at issuance (USDm)"]
    bridge = funding_bridge(opening, cfads, service, other_uses, capacity, net_proceeds, minimum_cash)
    repayments = tuple(proceeds / term_years if equal_principal else
                       proceeds if year == term_years else 0.
                       for year in range(1, term_years + 1))
    return {**terms, "Opening usable cash (USDm)": opening, "Cash available for debt service (USDm)": cfads,
            "Existing principal due within selected service (USDm)": maturing,
            "Replacement principal (USDm)": proceeds, "Replacement interest in transition (USDm)": transition_interest,
            "Selected existing debt service (USDm)": contractual_service,
            "Total transition debt service (USDm)": service,
            "Other cash uses (USDm)": other_uses,
            **bridge, "Remaining accessible capacity (USDm)": capacity - bridge["Draw (USDm)"]}, repayments
