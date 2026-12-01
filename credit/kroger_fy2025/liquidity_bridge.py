"""Conditional Kroger cash scenarios using the frozen January audit."""
import csv
from pathlib import Path
import sys

if __package__:
    from .audit import read_table
else:
    from audit import read_table

HERE = Path(__file__).resolve().parent
PERIOD_ENDS = ("2026-04-30", "2026-07-31", "2026-10-31", "2027-01-30")


def project(scenario, facts, schedule):
    """USD millions. Financing draws occur at quarter end."""
    cash = scenario["usable_cash"]
    if cash is None or scenario["accessible_revolver"] is None:
        return []
    revolver_drawn = 0
    outstanding_gap = 0
    cumulative_new_gap = 0
    rows = []
    sales = facts["sales"]
    ebitda = (facts["ebit"] + facts["da"]) * (1 + scenario["revenue_change"])
    ebitda += sales * (1 + scenario["revenue_change"]) * scenario["margin_change_pp"] / 100
    base_ebitda = facts["ebit"] + facts["da"]
    # The CFO baseline already embeds cash taxes, ordinary working capital,
    # ordinary operating leases and net cash interest. Remove only net interest.
    pre_interest_cfo = facts["cfo"] + facts["net_cash_interest"] + ebitda - base_ebitda
    if "fixed_operating_cost_share" in scenario:
        from credit_operating import fixed_cost_projection
        operating = fixed_cost_projection(facts, scenario)
        ebitda, pre_interest_cfo = operating["ebitda"], operating["pre_interest_cfo"]
    dates = schedule.get("period_ends", PERIOD_ENDS)
    weights = schedule.get("principal_weights", (.05, .05, .85, .05))
    equal = (0.25,) * 4
    cfo_weights = scenario.get("cfo_weights", equal)
    capex_weights = scenario.get("capex_weights", equal)
    for allocation in (weights, cfo_weights, capex_weights):
        if len(allocation) != len(dates) or any(v < 0 for v in allocation) or abs(sum(allocation) - 1) > 1e-8:
            raise ValueError("Timing weights must be nonnegative and sum to 100%.")
    refinance_period = scenario.get("refinance_period", 2)
    principal_period = scenario.get("replacement_principal_period")
    replacement_outstanding = 0
    for index, date in enumerate(dates):
        # Quarterly timing assumptions, except identified October concentration.
        debt_principal = schedule["debt_principal"] * weights[index]
        lease_gross = schedule["finance_lease_gross"] / 4
        interest = (schedule["debt_interest"] + scenario.get("additional_cash_interest", 0)) / 4 + revolver_drawn * scenario["draw_coupon"] / 4
        interest += replacement_outstanding * scenario["refinance_coupon"] / 4
        replacement_principal = replacement_outstanding if index == principal_period else 0
        replacement_outstanding -= replacement_principal
        capex = scenario["capex"] * capex_weights[index]
        working_capital = scenario["wc_use"] / 4
        distributions = scenario["dividends"] / 4
        cfads_proxy = pre_interest_cfo * cfo_weights[index] - working_capital - capex
        service = debt_principal + interest + lease_gross + replacement_principal
        pre_finance_cash = cash - outstanding_gap + cfads_proxy - service - distributions
        refinance = scenario["refinance"] if index == refinance_period else 0
        replacement_outstanding += refinance
        fee = scenario.get("refinance_cost", 0) if refinance else 0
        available = scenario["accessible_revolver"] - revolver_drawn
        before_refi_shortfall = max(0, -pre_finance_cash - available)
        draw = min(available, max(0, scenario["minimum_cash"] - pre_finance_cash - refinance + fee))
        revolver_drawn += draw
        cash_before_repayment = pre_finance_cash + refinance - fee + draw
        repayment = min(revolver_drawn, max(0, cash_before_repayment - scenario["minimum_cash"])) if scenario.get("repay_surplus") else 0
        revolver_drawn -= repayment
        remaining = scenario["accessible_revolver"] - revolver_drawn
        closing_cash = cash_before_repayment - repayment
        new_gap = max(0, -closing_cash - outstanding_gap)
        cumulative_new_gap += new_gap
        rows.append({
            "case": scenario["case"], "period_end": date, "opening_cash": cash - outstanding_gap,
            "opening_unmet_funding": outstanding_gap,
            "annual_assumed_sales": sales * (1 + scenario["revenue_change"]), "annual_assumed_ebitda": ebitda,
            "pre_interest_cfo": pre_interest_cfo * cfo_weights[index], "additional_wc_use": working_capital,
            "cash_capex": capex, "cfads_proxy": cfads_proxy, "nonlease_principal": debt_principal,
            "cash_interest_ex_finance_leases": interest, "gross_finance_lease_payments": lease_gross,
            "operating_lease_reference_embedded": schedule["operating_lease_gross"] / 4,
            "scheduled_service_including_draw_interest": service, "distributions": distributions,
            "pre_financing_cash": pre_finance_cash, "accessible_commitment_before_draw": available,
            "shortfall_before_refinancing_after_capacity": before_refi_shortfall,
            "assumed_refinancing_cash": refinance, "refinancing_cost": fee, "draw": draw,
            "revolver_repayment": repayment, "revolver_used": revolver_drawn, "closing_cash": closing_cash,
            "remaining_accessible_commitment": remaining,
            "closing_cash_plus_remaining_capacity": closing_cash + remaining,
            "funding_shortfall": max(0, -closing_cash),
            "new_unmet_funding": new_gap, "cumulative_new_unmet_funding": cumulative_new_gap,
            "cash_available_after_funding": max(0, closing_cash),
            "coverage_proxy": cfads_proxy / service if service > 0 else None,
            "replacement_principal": replacement_principal, "replacement_debt_outstanding": replacement_outstanding,
            "buffer_deficit": max(0, scenario["minimum_cash"] - closing_cash),
        })
        cash = max(0, closing_cash)
        outstanding_gap = max(0, -closing_cash)
    return rows


def load_inputs():
    facts = {r["id"]: float(r["value"]) for r in read_table("facts.csv")}
    schedule = {k: float(v) for k, v in read_table("maturities.csv")[0].items() if k != "fiscal_bucket"}
    with (HERE / "scenarios.csv").open(newline="") as f:
        scenarios = [{k: v if k == "case" else float(v) if v else None for k, v in row.items()}
                     for row in csv.DictReader(f)]
    return facts, schedule, scenarios


def main():
    facts, schedule, scenarios = load_inputs()
    rows = [row for scenario in scenarios for row in project(scenario, facts, schedule)]
    writer = csv.DictWriter(sys.stdout, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows({k: round(v, 4) if isinstance(v, float) else v for k, v in row.items()} for row in rows)


if __name__ == "__main__":
    main()
