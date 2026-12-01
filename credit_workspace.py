"""Research workspace backed by verified inputs and one shared scenario calculation."""
from pathlib import Path
from datetime import date
import csv
import math
import re

import altair as alt
import pandas as pd
import streamlit as st

from bank_risk_workspace import render_bank_risk
from home_depot_credit import render_home_depot
from credit_search import render_search, render_credit_record, verified_snapshot
from credit_reverse_ui import render_reverse
from credit_operating import fixed_cost_projection, incremental_working_capital, revised_capex
from credit_education import guide, headline
from credit.kroger_fy2025.audit import build_schedule, read_table
from credit.kroger_fy2025.liquidity_bridge import load_inputs, project
from report_pdf import build_research_pdf

DATE = "2026-01-31"
UNP_SOURCE = "https://www.sec.gov/Archives/edgar/data/100885/000010088526000037/unp-20251231.htm"
METRICS = {
    "atlas_ebitda": "ATLAS EBITDA",
    "cfo": "Operating cash flow",
    "cash_after_ppe": "Operating cash flow less cash PP&E",
    "atlas_gross_funded_debt": "Gross funded debt",
    "eligible_unrestricted_cash": "Eligible borrower cash",
    "atlas_gross_leverage": "ATLAS gross leverage",
    "atlas_net_leverage": "ATLAS net leverage",
    "net_interest_ebit_coverage": "EBIT / net accrual interest",
    "longterm_cash_interest_coverage_proxy": "Gross long-term cash interest coverage",
    "dscr": "Definitive DSCR",
    "indicated_undrawn_revolver": "Indicated undrawn revolver",
    "debt_principal_2026": "FY2026 nonlease principal",
    "investor_adjusted_ebitda_rebuilt": "Issuer-adjusted EBITDA",
    "investor_leverage_rebuilt": "Issuer-adjusted net leverage",
    "reported_contract_ratio": "Issuer-reported covenant leverage",
    "covenant_limit": "Contractual limit",
    "reported_covenant_headroom": "Ratio headroom",
    "independent_contract_ratio": "Independent covenant leverage",
}
GUIDE = """**Earnings and cash.** EBITDA adds depreciation and amortization to operating earnings. It helps compare operating earning power. Operating cash flow reflects collections, working capital, taxes and cash interest under US GAAP. Subtracting cash PP&E gives a simple free cash flow measure. CFADS estimates cash after operating needs and before servicing debt. Maintenance investment and one-time cash effects matter.

**Debt and coverage.** Gross leverage divides funded debt by EBITDA. Net leverage deducts eligible cash first. EBIT divided by accrual interest measures earnings coverage. Cash interest coverage compares pre-interest cash flow with cash interest. DSCR compares aligned CFADS with scheduled interest and mandatory principal. Coverage proxies inherit timing and scope limitations.

**Working capital and liquidity.** Receivables and inventory can consume cash while longer supplier terms can temporarily free cash. Revolver capacity is commitment less usage and applicable deductions. A draw adds cash, reduces capacity and incurs interest. Committed funding is subject to draw conditions. Discretionary refinancing depends on market access.

**Maturity and covenant risk.** Amortization repays principal periodically. A bullet concentrates repayment at maturity. Refinancing replaces debt and may raise interest or incur fees. Covenant headroom is the distance to a contractual ratio threshold. Liquidity headroom is cash above the analyst buffer, with eligible facilities assessed separately. Stress testing changes assumptions to see when funding pressure emerges."""

INPUTS = (
    ("revenue_change", "Revenue change (%)", 100, -100),
    ("margin_change_pp", "EBITDA margin change (pp)", 1, -100),
    ("wc_use", "Incremental working-capital use ($m)", 1, -100000),
    ("capex", "Cash PP&E ($m)", 1, 0),
    ("dividends", "Distributions and discretionary uses ($m)", 1, 0),
    ("usable_cash", "Opening usable cash ($m)", 1, 0),
    ("accessible_revolver", "Accessible revolver ($m)", 1, 0),
    ("minimum_cash", "Minimum cash buffer ($m)", 1, 0),
    ("refinance", "Discretionary refinancing proceeds ($m)", 1, 0),
    ("refinance_cost", "Upfront refinancing costs ($m)", 1, 0),
    ("refinance_coupon", "Refinancing interest rate (%)", 100, 0),
    ("draw_coupon", "Revolver interest rate (%)", 100, 0),
    ("additional_cash_interest", "Incremental annual cash interest ($m)", 1, 0),
)


def summarize(rows):
    if not rows:
        return None
    service = sum(row["scheduled_service_including_draw_interest"] for row in rows)
    low = min(rows, key=lambda row: row["closing_cash"])
    cfads = sum(row["cfads_proxy"] for row in rows)
    return {"Coverage proxy": cfads / service if service > 0 else None,
            "Cash available for debt service proxy": cfads, "Scheduled debt service": service,
            "Pre-interest operating cash": sum(row["pre_interest_cfo"] for row in rows),
            "Lowest period-end cash": max(0, low["closing_cash"]), "Lowest cash date": low["period_end"],
            "Ending capacity": rows[-1]["remaining_accessible_commitment"],
            "Ending cash": max(0, rows[-1]["closing_cash"]),
            "Ending revolver used": rows[-1]["revolver_used"],
            "Funding shortfall": max(row["funding_shortfall"] for row in rows),
            "First shortfall": next((row["period_end"] for row in rows if row["funding_shortfall"] > 0), "None in model")}


def interpretation(summary, rows, scenario):
    largest = max(rows, key=lambda row: row["nonlease_principal"])
    pressure = (f"The model first shows an unmet funding requirement on {summary['First shortfall']}. "
                if summary["Funding shortfall"] else "Modeled cash and financing cover scheduled uses at each period end. ")
    actions = ("The scenario assumes no discretionary refinancing. Removing new interest can improve the coverage proxy while reducing cash inflows. "
               if not scenario["refinance"] else f"Refinancing adds ${scenario['refinance']:,.0f}m of proceeds, with ${scenario.get('refinance_cost', 0):,.0f}m of assumed upfront fees and a {scenario['refinance_coupon']:.1%} coupon. ")
    coverage = largest["coverage_proxy"]
    timing = (f" Annual coverage is {summary['Coverage proxy']:.2f}×. The principal-heavy period covers {coverage:.2f}× "
              f"of scheduled service with ${largest['cfads_proxy']:,.0f}m of CFADS against ${largest['scheduled_service_including_draw_interest']:,.0f}m due. "
              "A period below 1.0× must draw on earlier cash or permitted financing. " if coverage is not None else " ")
    return (pressure + f"The largest modeled principal bucket ends {largest['period_end']}. " + timing
            + actions + "Cash available for debt service reflects capital spending and incremental working capital after the earnings shock. "
            "A revolver draw helps fund obligations, reduces unused capacity and adds interest. Covenant ratio headroom measures distance to the limit at the test date.")


def records():
    rows = {key: (value, unit, status, trail) for key, value, unit, status, trail in build_schedule()}
    return pd.DataFrame([
        {"Metric": title, "Value": f"{float(rows[key][0]):,.2f} {rows[key][1]}" if rows[key][0] else "Unavailable",
         "Evidence": "Proxy" if "proxy" in rows[key][2].lower() else rows[key][2], "Source or formula": re.sub(r"[a-z]+(?:_[a-z]+)+", lambda match: match[0].replace("_", " "), rows[key][3])}
        for key, title in METRICS.items()
    ])


def union_pacific():
    with (Path(__file__).parent / "credit" / "union_pacific.csv").open() as handle:
        facts = {row["item"]: int(row["value"]) for row in csv.DictReader(handle)}
    assert facts["principal_schedule"] - facts["unamortized_discount_and_costs"] == facts["funded_debt"]
    ebitda = facts["operating_income"] + facts["depreciation"]
    return {**facts, "atlas_ebitda": ebitda, "atlas_gross_leverage": facts["funded_debt"] / ebitda,
            "cash_after_capital_investment": facts["operating_cash_flow"] - facts["cash_capital_investment"]}


def scenarios():
    facts, schedule, presets = load_inputs()
    combined = {**presets[1], "case": "Moderate downside + no refinancing", "refinance": 0}
    return facts, schedule, [*presets, combined]


def table_md(frame):
    columns = list(frame.columns)
    lines = ["| " + " | ".join(columns) + " |", "| " + " | ".join(["---"] * len(columns)) + " |"]
    for row in frame.itertuples(index=False, name=None):
        lines.append("| " + " | ".join(f"{v:,.2f}" if isinstance(v, float) and math.isfinite(v)
                                        else "Unavailable" if pd.isna(v) else str(v).replace("|", "/")
                                        for v in row) + " |")
    return "\n".join(lines)


def build_reports(scenario, result, comparison, metrics, ledger, maturities, commentary):
    sources = "\n".join(f"- [{row['document']} · filed {row['filed_date']}]({row['url']})" for row in read_table("sources.csv"))
    sources += "\n" + "\n".join(f"- [Kroger cumulative cash-flow filing · period ended {r['end']}]({r['source']})" for r in read_table("seasonality.csv"))
    assumptions = pd.DataFrame([(label, scenario.get(key, 0) * scale) for key, label, scale, _ in INPUTS],
                               columns=["Analyst assumption", "Value"])
    brief = "\n\n".join((
        "# ATLAS | Executive Credit Brief", "## Financial Interpretation", commentary,
        f"Retrospective model · balances {DATE}, FY2025 Form 10-K filed 31 March 2026. Projections to 30 January 2027. Scenario · {scenario['case']} · {scenario.get("cash_timing", "Equal assumed weights")}.",
        "## Scenario comparison (USD millions; coverage in ×)", table_md(comparison),
        "## Selected historical measures", table_md(metrics.iloc[[0, 2, 3, 5, 10, 11, 14, 16]][["Metric", "Value", "Evidence"]]),
        "## Annual and payment-period coverage (×)",
        "The full-year ratio aggregates cash generation and debt service. The payment-period bars reflect assumed timing.",
        "## Key assumptions and limitations",
        "Usable cash, revolver access and intra-year timing are scenario inputs. Definitive DSCR, borrower net leverage and independent covenant leverage are unavailable.",
        f"Opening usable cash assumed at ${scenario['usable_cash']:,.0f}m. Accessible revolver assumed at ${scenario['accessible_revolver']:,.0f}m.",
        "## Filing sources", sources,
    ))
    core_sources = "\n".join(
        f"- [{row['document']} · filed {row['filed_date']}]({row['url']})"
        for row in read_table("sources.csv") if row["id"] in ("K", "E", "A", "O"))
    brief = brief.replace(sources, core_sources)
    detail = "\n\n".join((
        "# ATLAS | Detailed Credit Research Report",
        f"Scenario · {scenario['case']} · {scenario.get('cash_timing', 'Equal assumed weights')}.",
        "## Financial Interpretation", commentary,
        "## Audit metrics and covenant reconciliation", table_md(metrics),
        "## Contractual maturity buckets (USD millions)", table_md(maturities),
        "## Liquidity trail (USD millions)", table_md(ledger[["Period", "Cash before financing", "Closing cash", "Unused facility", "Unmet funding"]]),
        "## Cash generation and debt service (USD millions)",
        table_md(ledger[["Period", "Pre-interest CFO", "Incremental WC", "Cash PP&E", "CFADS proxy", "Debt service", "Period coverage proxy"]]),
        "## Financing actions (USD millions)",
        table_md(ledger[["Period", "Refinancing proceeds", "Refinancing costs", "Draw", "Repayment", "Interest excluding finance leases"]]),
        "## Scenario comparison (USD millions; coverage in ×)", table_md(comparison),
        "## Analyst assumptions", table_md(assumptions), f"Repay draws from cash above buffer · {bool(scenario.get('repay_surplus'))}. "
        f"Cash generation weights {scenario.get('cfo_weights', (.25,) * 4)}. Cash PP&E weights {scenario.get('capex_weights', (.25,) * 4)}. "
        f"Refinancing funding bucket {scenario.get('refinance_period', 2) + 1}. In-window replacement-principal bucket "
        f"{scenario['replacement_principal_period'] + 1 if scenario.get('replacement_principal_period') is not None else 'none assumed'}.",
        "## Methodology and missing data",
        "The bridge adds back the FY2025 net cash interest embedded in CFO before deducting modeled nonlease interest and gross finance-lease payments. Operating rent remains embedded. Quarter-end points can miss intra-period shortages. Issuer and covenant EBITDA follow their own definitions. The independently calculated covenant ratio is unavailable.",
        "## Understand the Metrics", GUIDE,
        "## Filing sources", sources,
    ))
    return brief, detail


def debt_chart(rows, domain):
    labels = {"cfads_proxy": "Cash available for debt service",
              "scheduled_service_including_draw_interest": "Scheduled debt service"}
    frame = pd.DataFrame(rows)[["period_end", *labels]].rename(columns=labels)
    frame = frame.melt("period_end", var_name="Measure", value_name="Amount")
    frame["Label"] = frame["Amount"].map(lambda value: f"{value:,.0f}")
    chart = alt.Chart(frame).encode(
        x=alt.X("period_end:N", title="Model period ending", axis=alt.Axis(labelAngle=0)),
        xOffset=alt.XOffset("Measure:N", sort=list(labels.values())),
        y=alt.Y("Amount:Q", title="USD millions", scale=alt.Scale(domain=domain) if domain else alt.Scale(zero=True)),
        color=alt.Color("Measure:N", sort=list(labels.values()),
                        scale=alt.Scale(range=["#43D9CB", "#7AABFF"]), legend=alt.Legend(title=None)),
        tooltip=[alt.Tooltip("period_end:N", title="Period ending"), "Measure:N",
                 alt.Tooltip("Amount:Q", title="USD millions", format=",.2f")],
    )
    positive = chart.transform_filter(alt.datum.Amount >= 0).mark_text(dy=-7, baseline="bottom")
    negative = chart.transform_filter(alt.datum.Amount < 0).mark_text(dy=7, baseline="top")
    return (chart.mark_bar() + positive.encode(text="Label:N", color=alt.value("#E7EEF7"))
            + negative.encode(text="Label:N", color=alt.value("#E7EEF7"))).properties(height=300)


def timing_comparison(scenario, facts, schedule, weights, period):
    """Run the same assumptions with only CFO and cash PP&E timing changed."""
    equal = project({**scenario, "cfo_weights": (.25,) * 4, "capex_weights": (.25,) * 4}, facts, schedule)
    historical = project({**scenario, "cfo_weights": tuple(weights["cfo_ytd"]),
                          "capex_weights": tuple(weights["capex_ytd"])}, facts, schedule)
    def values(rows):
        period_row = next(row for row in rows if row["period_end"] == period)
        annual = summarize(rows)["Coverage proxy"]
        coverage = period_row["coverage_proxy"]
        return [
            f"{annual:.2f}×" if annual is not None else "Unavailable",
            f"{coverage:.2f}×" if coverage is not None else "Unavailable",
            *[f"{period_row[key]:,.2f}" for key in ("cfads_proxy", "nonlease_principal", "scheduled_service_including_draw_interest")],
        ]
    return pd.DataFrame({
        "Measure": ["Annual coverage proxy", f"{period} coverage proxy",
                    f"{period} cash available for debt service (USDm)",
                    f"{period} scheduled nonlease principal (USDm)", f"{period} scheduled debt service (USDm)"],
        "Equal allocation": values(equal), "FY2025 cash-flow pattern": values(historical),
    }), equal + historical


def render_offline_cases(choice):
    verified_on = date(2026, 11, 29)
    choices = {"Walmart · Historical filing": "WMT", "Verizon · Historical filing": "VZ"}
    if choice in choices:
        ticker = choices[choice]
        result = verified_snapshot(ticker, verified_on, None)
        render_credit_record(ticker, result, "reviewed historical extract",
                             "Verified historical filing extract", table_md=table_md, allow_scenario=False)
        return
    comparisons = []
    for case, ticker in choices.items():
        extracted, label, metrics, _ = verified_snapshot(ticker, verified_on, None)
        values = metrics.set_index("Metric")["Value"]
        period = extracted["periods"][label]
        ppe = values["Capital expenditure"]
        broader = values["Cash investment including other items"]
        investment = ppe if pd.notna(ppe) else broader
        cfo, sales = values["Operating cash flow"], values["Revenue"]
        residual = cfo - investment
        comparisons.append({"Borrower": case.split(" ·")[0], "Fiscal year start": period["start"], "Fiscal year end": period["end"],
                            "Revenue (USDm)": sales, "Operating cash flow (USDm)": cfo,
                            "Investment scope": "Cash PP&E" if pd.notna(ppe) else "Capex including capitalized software",
                            "Disclosed investment (USDm)": investment, "Cash after disclosed investment (USDm)": residual,
                            "Operating cash / revenue (%)": cfo / sales * 100,
                            "Investment / revenue (%)": investment / sales * 100,
                            "Investment / operating cash (%)": investment / cfo * 100 if cfo > 0 else None,
                            "Cash after investment / revenue (%)": residual / sales * 100,
                            "Filing": extracted["sources"]["Filing URL"].iat[0]})
    frame = pd.DataFrame(comparisons)
    st.subheader("Cash generation and reinvestment")
    st.dataframe(frame.round(2), hide_index=True, column_config={"Filing": st.column_config.LinkColumn("Form 10-K")})
    st.write("Walmart and Verizon generated similar operating cash in the selected fiscal years. "
             "Walmart used a larger amount on the investment measure shown. Different fiscal dates and "
             "investment definitions limit direct comparison of the residual cash. Neither residual includes scheduled debt principal.")
    st.download_button("Download historical comparison (CSV)", frame.to_csv(index=False),
                       "ATLAS_WMT_VZ_comparison.csv", "text/csv")
    with st.expander("Understand the Metrics · Investment burden"):
        st.write("Investment divided by operating cash measures how much internally generated cash is reinvested. "
                 "For example, $30m spent from $50m operating cash is 60%. "
                 "Confirm whether investment includes software, lease-related equipment or spectrum. The resulting residual excludes scheduled principal.")
    guide("overview", "debt")


def render_credit(*, preview=False):
    st.title("Credit Intelligence")
    st.caption("Source-reconciled corporate credit research · USD millions unless shown otherwise")
    if preview:
        st.info("Public Preview · Reviewed filing facts and hypothetical Kroger scenarios. Live data retrieval is disabled.")
        choice = st.selectbox("Public credit case", ["KR · Kroger", "Walmart · Historical filing",
                                                    "Verizon · Historical filing", "Walmart and Verizon · Cash comparison",
                                                    "HD · Debt structure", "JPM · Bank Risk Intelligence"])
        if choice == "HD · Debt structure":
            render_home_depot(table_md, preview=True)
            return
        if choice == "JPM · Bank Risk Intelligence":
            render_bank_risk(table_md, preview=True)
            return
        if choice != "KR · Kroger":
            render_offline_cases(choice)
            return
    else:
        choice = st.selectbox("Borrower", ["KR · Kroger", "UNP · Union Pacific", "Search SEC by ticker", "JPM · Bank Risk Intelligence", "HD · Debt structure"])
    if choice == "HD · Debt structure":
        render_home_depot(table_md)
        return
    if choice == "JPM · Bank Risk Intelligence":
        render_bank_risk(table_md)
        return
    if choice == "Search SEC by ticker":
        render_search(table_md)
        return
    if choice.startswith("UNP"):
        st.subheader("Extended credit analysis")
        st.caption("Union Pacific Corporation · year ended 31 December 2025")
        result = union_pacific()
        st.dataframe(pd.DataFrame([{"Metric": k.replace("_", " "), "Value": round(v, 2),
                                    "Evidence": "Calculated" if k.startswith(("atlas_", "cash_after")) else "Reported"}
                                   for k, v in result.items()]), hide_index=True)
        st.write("Rail infrastructure and equipment investment make replacement capital spending and secured equipment liabilities important. The maturity reconciliation uses face principal less unamortized discount and issuance costs.")
        guide("overview", "liquidity", "debt", "covenants")
        st.info("Borrower-usable cash and a fully timed debt service and funding schedule are unavailable. Coverage stops at the historical financing analysis.")
        st.markdown(f"[Union Pacific FY2025 Form 10-K · Statements and Note 14]({UNP_SOURCE})")
        return
    st.caption("Kroger · Detailed documented case · 31 January 2026 opening position · scenario buckets through 30 January 2027")
    st.caption("Retrospective model using the FY2025 Form 10-K filed 31 March 2026. The model uses information available by that filing date. October financing is a separate subsequent disclosure. Cash generation and cash PP&E start with equal assumed period weights.")
    facts, schedule, presets = scenarios()
    by_name = {scenario["case"]: scenario for scenario in presets}
    name = st.selectbox("Credit scenario", list(by_name) if preview else [*by_name, "Custom"])
    scenario = {**by_name.get(name, presets[0]), "case": name}
    ytd = pd.DataFrame(read_table("seasonality.csv")).set_index("end")
    amounts = ytd[["cfo_ytd", "capex_ytd"]].astype(float)
    standalone = amounts.diff()
    standalone.iloc[0] = amounts.iloc[0]
    weights = standalone.div(amounts.iloc[-1])
    allocation = "Equal assumed weights"
    if name == "Custom":
        with st.expander("Edit analyst assumptions", expanded=True):
            columns = st.columns(2)
            for index, (key, label, scale, minimum) in enumerate(INPUTS):
                with columns[index % 2]:
                    maximum = 2747.0 if key == "accessible_revolver" else 3334.0 if key == "usable_cash" else None
                    scenario[key] = st.number_input(label, min_value=float(minimum), max_value=maximum,
                                                   value=float(scenario.get(key, 0) * scale)) / scale
            scenario["refinance_period"] = st.selectbox("Refinancing funding period", [0, 1, 2, 3], index=2, format_func=lambda i: f"Period {i+1}")
            maturity = st.selectbox("Replacement principal repayment period", [None, *range(scenario["refinance_period"] + 1, 4)], format_func=lambda i: "Beyond projection" if i is None else f"Period {i+1}")
            scenario["replacement_principal_period"] = maturity
            allocation = st.selectbox("Cash timing", ["Equal assumed weights", "FY2025 cash-flow pattern", "Custom weights"])
            if allocation == "FY2025 cash-flow pattern":
                scenario["cfo_weights"] = tuple(weights["cfo_ytd"])
                scenario["capex_weights"] = tuple(weights["capex_ytd"])
            for key, title in (() if allocation != "Custom weights" else (("cfo_weights", "Operating cash allocation"), ("capex_weights", "Cash PP&E allocation"))):
                text = st.text_input(f"{title} (four percentages)", "25,25,25,25")
                try:
                    scenario[key] = tuple(float(x.strip()) / 100 for x in text.split(","))
                    if len(scenario[key]) != 4 or any(not math.isfinite(x) or x < 0 for x in scenario[key]) or abs(sum(scenario[key])-1) > 1e-8:
                        raise ValueError
                except ValueError:
                    st.error("Enter four nonnegative weights totaling 100%.")
                    return
            scenario["repay_surplus"] = st.checkbox("Repay outstanding draws from cash above the buffer")
    else:
        allocation = st.selectbox("Cash timing", ["Equal assumed weights", "FY2025 cash-flow pattern"],
                                  key="credit_preset_timing")
        if allocation == "FY2025 cash-flow pattern":
            scenario["cfo_weights"] = tuple(weights["cfo_ytd"])
            scenario["capex_weights"] = tuple(weights["capex_ytd"])
        with st.expander("View analyst assumptions"):
            st.dataframe(pd.DataFrame([{"Assumption": label, "Value": scenario.get(key, 0) * scale}
                                       for key, label, scale, _ in INPUTS]), hide_index=True)
    if scenario.get("refinance_cost", 0) > scenario["refinance"]:
        st.error("Refinancing costs must be at most the modeled proceeds.")
        return
    scenario["cash_timing"] = allocation
    rows = project(scenario, facts, schedule)
    result = summarize(rows)
    comparison_timing = ({key: scenario[key] for key in ("cfo_weights", "capex_weights")}
                         if name != "Custom" and allocation == "FY2025 cash-flow pattern" else {})
    summary_rows = [{**summarize(project({**preset, **comparison_timing}, facts, schedule)),
                     "Scenario": preset["case"]} for preset in presets]
    if name == "Custom":
        summary_rows.append({**result, "Scenario": name})
    comparison = pd.DataFrame(summary_rows)[["Scenario", "Coverage proxy", "Lowest period-end cash", "Ending capacity", "Funding shortfall"]]
    ledger = pd.DataFrame(rows).rename(columns={
        "period_end": "Period", "pre_financing_cash": "Cash before financing",
        "remaining_accessible_commitment": "Unused facility", "funding_shortfall": "Unmet funding",
        "pre_interest_cfo": "Pre-interest CFO", "additional_wc_use": "Incremental WC", "cash_capex": "Cash PP&E",
        "cfads_proxy": "CFADS proxy", "scheduled_service_including_draw_interest": "Debt service",
        "assumed_refinancing_cash": "Refinancing proceeds", "refinancing_cost": "Refinancing costs",
        "draw": "Draw", "revolver_repayment": "Repayment",
        "cash_interest_ex_finance_leases": "Interest excluding finance leases",
        "opening_cash": "Opening cash before funding gap", "buffer_deficit": "Minimum buffer deficit",
        "coverage_proxy": "Period coverage proxy", "cumulative_new_unmet_funding": "Cumulative newly unmet funding",
        "nonlease_principal": "Nonlease principal", "gross_finance_lease_payments": "Gross finance leases",
    })
    ledger["Closing cash"] = ledger.pop("closing_cash").clip(lower=0)
    ledger["Opening cash"] = ledger.pop("Opening cash before funding gap").clip(lower=0)
    ledger["Cash plus unused facility"] = ledger["Closing cash"] + ledger["Unused facility"]
    maturities = pd.DataFrame(read_table("maturities.csv")).rename(columns={
        "fiscal_bucket": "Fiscal bucket", "debt_principal": "Nonlease principal", "debt_interest": "Nonlease interest",
        "finance_lease_gross": "Finance leases", "operating_lease_gross": "Operating leases",
    })
    for column in maturities.columns[1:]:
        maturities[column] = pd.to_numeric(maturities[column])
    metrics = records()
    commentary = interpretation(result, rows, scenario)
    overview, liquidity, debt, covenants, stress, exports = st.tabs(
        ["Credit Overview", "Liquidity and Funding", "Debt Service and Maturities",
         "Leverage and Covenants", "Credit Stress Testing", "Research Reports"])
    with overview:
        st.subheader("Key Financial Metrics")
        columns = st.columns(3)
        annual = result["Coverage proxy"]
        heaviest = max(rows, key=lambda row: row["nonlease_principal"])
        headline(columns[0], "Annual coverage proxy", f"{annual:.2f}×",
                 f"The model generates ${annual:.2f} available for every $1 of annual scheduled debt service.")
        headline(columns[1], f"Coverage through {heaviest['period_end']}", f"{heaviest['coverage_proxy']:.2f}×",
                 "Cash generated per dollar of debt service in the modeled principal-heavy period.")
        gross = metrics.loc[metrics["Metric"] == "ATLAS gross leverage", "Value"].iat[0]
        headline(columns[2], "ATLAS gross leverage", gross.replace(" x", "×"),
                 "Funded debt per dollar of annual EBITDA. Actual repayment depends on cash flow and maturities.")
        st.subheader("Financial Interpretation")
        st.write(commentary)
        st.dataframe(metrics.iloc[:12], hide_index=True, width="stretch")
        st.info("Cash eligibility and draw conditions remain unresolved. Shortfalls show modeled unmet funding. Quarter-end allocations can miss intra-quarter needs.")
        guide("overview")
    context = f"The Kroger Co. (KR) · {name} scenario · {allocation}"
    with liquidity:
        st.caption(context)
        columns = st.columns(3)
        headline(columns[0], "Ending cash", f"${result['Ending cash']:,.0f}m", "Cash left after modeled payments and financing.")
        headline(columns[1], "Ending unused facility", f"${result['Ending capacity']:,.0f}m", "Undrawn capacity under the selected access assumption.")
        headline(columns[2], "Peak unmet funding", f"${result['Funding shortfall']:,.0f}m", "Largest unresolved shortage after modeled financing.")
        chart = ledger.set_index("Period")[["Closing cash", "Unused facility", "Cash plus unused facility", "Unmet funding"]]
        chart["Minimum cash buffer"] = scenario["minimum_cash"]
        st.line_chart(chart, y_label="USD millions")
        st.dataframe(ledger[["Period", "Opening cash", "Pre-interest CFO", "Incremental WC",
                            "Cash PP&E", "Cash before financing", "Debt service", "Refinancing proceeds",
                            "Refinancing costs", "Draw", "Repayment", "Closing cash", "Unused facility",
                            "Minimum buffer deficit", "Unmet funding", "Cumulative newly unmet funding"]].round(2), hide_index=True, width="stretch")
        guide("liquidity")
    with debt:
        st.subheader("Cash available for debt service vs. scheduled payments")
        st.caption(context)
        cards = st.columns(2)
        annual = result["Coverage proxy"]
        period_coverage = heaviest["coverage_proxy"]
        headline(cards[0], "Annual debt-service coverage proxy",
                 f"{annual:.2f}×" if annual is not None else "Unavailable",
                 "Full-year cash available per dollar of modeled debt service.")
        headline(cards[1], f"Coverage through {heaviest['period_end']}",
                 f"{period_coverage:.2f}×" if period_coverage is not None else "Unavailable",
                 "The modeled period with the largest scheduled nonlease principal payment.")
        period = heaviest["period_end"]
        timing_table, timing_rows = timing_comparison(scenario, facts, schedule, weights, period)
        fixed_axis = st.checkbox("Use the same vertical scale for both timing cases", value=True,
                                 key="credit_debt_shared_axis")
        amounts = [row[key] for row in timing_rows + rows
                   for key in ("cfads_proxy", "scheduled_service_including_draw_interest")]
        unit = 500
        high = max(unit, math.ceil(max(amounts) / unit) * unit)
        low = min(0, math.floor(min(amounts) / unit) * unit)
        # Leave space for labels and include both comparison cases on the same axis.
        domain = [low - unit if low < 0 else 0, high + unit] if fixed_axis else None
        st.altair_chart(debt_chart(rows, domain), width="stretch")
        st.subheader("Timing comparison")
        st.caption("Same operating and financing assumptions. Only the allocation of operating cash and cash capital expenditure changes.")
        st.dataframe(timing_table, hide_index=True, width="stretch")
        st.subheader("Debt obligations by model period")
        payment_table = ledger[["Period", "Nonlease principal", "Interest excluding finance leases",
                                "Gross finance leases", "CFADS proxy", "Debt service", "Period coverage proxy"]].rename(columns={
            "Period": "Period ending", "Nonlease principal": "Scheduled nonlease principal",
            "Gross finance leases": "Finance lease payments", "CFADS proxy": "Cash available for debt service (proxy)",
            "Debt service": "Scheduled debt service", "Period coverage proxy": "Debt-service coverage proxy",
        })
        configs = {column: st.column_config.NumberColumn(format="accounting") for column in payment_table.columns[1:-1]}
        configs["Debt-service coverage proxy"] = st.column_config.NumberColumn(format="%.2f×")
        st.caption("Amounts in USD millions. Coverage is a multiple.")
        st.dataframe(payment_table.round(2), column_config=configs, hide_index=True, width="stretch")
        st.subheader("Contractual debt and finance lease payments by fiscal year")
        st.caption(context + " · Reported obligations schedule")
        st.bar_chart(maturities.iloc[:-1].set_index("Fiscal bucket")[["Nonlease principal", "Nonlease interest", "Finance leases"]], y_label="USD millions")
        st.dataframe(maturities, hide_index=True, width="stretch")
        st.caption("Quarterly allocations are assumptions. Gross finance-lease payments already include lease interest.")
        st.markdown("**October 2026 subsequent financing.** Kroger reported issuance on October 5 of $650m at 5.80% due February 2032 and $850m at 6.20% due November 2036. The prospectus estimated $1.49bn in net proceeds. Old debt retirement, realized proceeds and post-settlement cash remain unverified.")
        for row in read_table("sources.csv"):
            if row["id"] in ("P", "O"):
                st.markdown(f"[{row['document']} · {row['filed_date']}]({row['url']})")
        guide("debt")
    with covenants:
        st.dataframe(metrics.iloc[[0, 3, 4, 5, 6, 12, 13, 14, 15, 16, 17]], hide_index=True, width="stretch")
        st.markdown("The executed facility uses contractual net debt and rolling four-quarter EBITDA. Its debt deductions and EBITDA adjustments differ from the analytical and issuer presentations. January ratio headroom measures distance to the contract limit.")
        st.info("Independent covenant leverage and stressed covenant headroom require lender adjustments and verified permitted deductions.")
        for row in read_table("sources.csv"):
            if row["id"] in ("A", "M"):
                st.markdown(f"[{row['document']} · {row['filed_date']}]({row['url']})")
        guide("covenants")
    with stress:
        with st.expander("Historical cash timing · FY2025 filings"):
            st.caption("Standalone quarters are differences between successive cumulative filings. Q1 is 16 weeks and the later FY2025 quarters are 12 weeks each. These weights are a single-year proxy including case-specific cash effects.")
            st.dataframe(standalone.rename(columns={"cfo_ytd": "Standalone CFO (USDm)", "capex_ytd": "Standalone cash PP&E (USDm)"}))
            for end, row in ytd.iterrows():
                st.markdown(f"[Kroger financial statements ended {end}]({row['source']})")
        with st.expander("Compare scenario assumptions"):
            assumption_rows = [{ "Assumption": label, **{case["case"]:case.get(key, 0) * scale for case in presets + ([scenario] if name == "Custom" else [])}}
                               for key, label, scale, _ in INPUTS]
            st.dataframe(pd.DataFrame(assumption_rows), hide_index=True, width="stretch")
        shocks = (("EBITDA margin −1 pp", "margin_change_pp", scenario["margin_change_pp"] - 1),
                  ("Working capital uses +$250m", "wc_use", scenario["wc_use"] + 250),
                  ("Revolver access reduced by half", "accessible_revolver", scenario["accessible_revolver"] / 2),
                  ("No discretionary refinancing", "refinance", 0),
                  ("Cash interest +$100m", "additional_cash_interest", scenario.get("additional_cash_interest", 0) + 100))
        with st.expander("One-at-a-time funding sensitivities"):
            outcomes = []
            for title, key, amount in shocks:
                outcome = summarize(project({**scenario, key: amount}, facts, schedule))
                outcomes.append({"Shock": title, "Peak unmet funding (USDm)": outcome["Funding shortfall"],
                                 "Ending cash (USDm)": outcome["Ending cash"]})
            st.dataframe(pd.DataFrame(outcomes).round(2), hide_index=True)
        st.dataframe(comparison.round(2), hide_index=True, width="stretch")
        st.metric("Active coverage proxy", f"{result['Coverage proxy']:.2f}×")
        st.write(f"Active CFADS proxy of ${result['Cash available for debt service proxy']:,.0f}m against ${result['Scheduled debt service']:,.0f}m in modeled debt service.")
        st.caption("The severe preset already excludes discretionary refinancing. The combined case applies moderate downside with the same refinancing exclusion.")
        guide("stress")
        advanced = None
        if st.checkbox("Compare an analyst-defined fixed-cost model", key="credit_fixed_cost"):
            st.caption("The conventional scenario above retains its original margin-based model. "
                       "The alternative is calibrated to reported historical revenue and EBITDA. The cost split is an analyst assumption.")
            fixed_share = st.slider("Fixed share of historical cash operating costs (%)", 0, 100, 30)
            realization = st.slider("EBITDA change carried into pre-interest cash (%)", 0, 100, 100)
            cash_adjustment = st.number_input("Other incremental cash adjustment (USDm)", min_value=-150000.0, max_value=150000.0, value=0.0)
            candidate = {**scenario, "fixed_operating_cost_share": fixed_share / 100,
                         "ebitda_cash_realization": realization / 100, "incremental_cash_adjustment": cash_adjustment}
            with st.expander("Optional cash timing and capex adjustments"):
                st.caption("Leave zero to retain the scenario assumptions. Enter an independent inventory and supplier purchase base if using timing sensitivities.")
                purchase_base = st.number_input("Analyst inventory and supplier cost base (USDm)", min_value=0.0, max_value=300000.0, value=0.0)
                changes = tuple(st.number_input(label, min_value=-365.0, max_value=365.0, value=0.0) for label in
                                ("Additional receivable days", "Additional inventory days", "Additional payable days"))
                more_capex = st.number_input("Additional maintenance or committed PP&E (USDm)", min_value=0.0, max_value=12000.0, value=0.0)
                discretionary = st.number_input("Identified discretionary baseline PP&E (USDm)", min_value=0.0,
                                                max_value=float(scenario["capex"]), value=0.0)
                deferred = st.number_input("Discretionary PP&E deferred (USDm)", min_value=0.0,
                                           max_value=discretionary, value=0.0)
            timing_bridge = {}
            try:
                operating = fixed_cost_projection(facts, candidate)
                if not purchase_base and any(changes[1:]):
                    raise ValueError("Enter the analyst inventory and supplier cost base to change inventory or payable days.")
                timing_bridge = incremental_working_capital(operating["sales"], purchase_base, 364, changes)
                candidate["wc_use"] += sum(timing_bridge.values())
                candidate["capex"] = revised_capex(scenario["capex"], more_capex, discretionary, deferred)
            except ValueError as exc:
                st.warning(str(exc))
            else:
                advanced = candidate
                advanced_rows = project(advanced, facts, schedule)
                alt_summary = summarize(advanced_rows)
                comparison_metrics = ("Coverage proxy", "Cash available for debt service proxy", "Pre-interest operating cash",
                           "Lowest period-end cash", "Ending revolver used", "Funding shortfall")
                display = pd.DataFrame(
                    {"Metric": ["Revenue (USDm)", "EBITDA (USDm)", *comparison_metrics],
                     "Original margin model": [rows[0]["annual_assumed_sales"], rows[0]["annual_assumed_ebitda"],
                                               *(result[k] for k in comparison_metrics)],
                     "Fixed-cost model": [operating["sales"], operating["ebitda"], *(alt_summary[k] for k in comparison_metrics)]})
                st.dataframe(display.round(2), hide_index=True)
                guide_rows = {
                    "Fixed operating costs (USDm)": operating["fixed_cost"],
                    "Variable operating costs (USDm)": operating["variable_cost"],
                    "EBITDA margin (%)": 100 * operating["margin"] if operating["margin"] is not None else None,
                    "EBITDA break-even sales (USDm)": operating["ebitda_break_even"],
                    "EBIT break-even sales (USDm)": operating["ebit_break_even"],
                    "Degree of operating leverage (×)": operating["operating_leverage"],
                }
                details = pd.DataFrame(guide_rows.items(), columns=["Metric", "Value"])
                st.dataframe(details.round(2), hide_index=True)
                if any(changes) or more_capex or deferred:
                    st.caption("Additional cash uses from day changes (USDm) · " + " · ".join(
                        f"{name} {amount:+,.2f}" for name, amount in timing_bridge.items()))
                    st.caption(f"Revised working-capital use {candidate['wc_use']:,.2f} USDm · "
                               f"Revised cash PP&E {candidate['capex']:,.2f} USDm. "
                               "Calculated dollar adjustments stay fixed in the subsequent reverse search.")
                st.write("Fixed costs stay in place as sales fall. A separate margin shock changes the variable input-cost rate. "
                         "The cash adjustment can represent incremental cash taxes or other operating items. Enter working capital separately "
                         "to avoid counting the same use of cash twice.")
                with st.expander("Understand the Metrics · Operating leverage"):
                    st.write("If sales are 100 and variable costs are 60, each extra dollar of sales contributes 0.40 before fixed costs. "
                             "With fixed costs of 20, EBITDA breaks even at sales of 50. EBIT break-even also covers depreciation. "
                             "Neither threshold accounts for debt repayments.")
                compare_report = "# ATLAS Kroger operating model comparison\n\n" + table_md(display.round(2)) + "\n\n" + table_md(details.round(2))
                st.download_button("Download operating-model comparison (Markdown)", compare_report,
                                   "ATLAS_KR_operating_models.md", mime="text/markdown")
        if st.checkbox("Open reverse stress testing", key="credit_reverse_open"):
            reverse_case = scenario
            if advanced is not None and st.checkbox("Use fixed-cost model in reverse stress testing"):
                reverse_case = {**advanced, "case": scenario["case"] + " · fixed-cost model"}
            render_reverse(reverse_case, facts, schedule, project(reverse_case, facts, schedule), weights, table_md)
    with exports:
        brief, detail = build_reports(scenario, result, comparison, metrics, ledger, maturities, commentary)
        charts = {"Annual and payment-period coverage (×)": ("Coverage proxy", "×",
                    [("Annual", result["Coverage proxy"]), *zip(ledger["Period"], ledger["Period coverage proxy"])]),
                  "Liquidity trail (USD millions)": ("Closing cash", "USDm", list(zip(ledger["Period"], ledger["Closing cash"]))),
                  "Contractual maturity buckets (USD millions)": ("Nonlease principal", "USDm",
                                                                   list(zip(maturities["Fiscal bucket"][:-1], maturities["Nonlease principal"][:-1])))}
        for label, body, is_brief in (("Executive Credit Brief", brief, True), ("Detailed Credit Research Report", detail, False)):
            try:
                data = build_research_pdf(body, company="The Kroger Co.", ticker="KR", source="SEC filings and analyst scenarios",
                                          latest_session=DATE, charts=charts, brief=is_brief, report_title=label)
                st.download_button(f"Download {label} (PDF)", data, f"ATLAS_KR_{label.replace(' ', '_')}.pdf", "application/pdf")
            except ImportError:
                st.info("Install the PDF reporting dependency to enable PDF exports.")
        st.download_button("Download detailed credit analysis (Markdown)", detail, "ATLAS_KR_credit.md", "text/markdown")
        st.download_button("Download active liquidity schedule (CSV)", ledger.to_csv(index=False), "ATLAS_KR_liquidity.csv", "text/csv")
        st.download_button("Download source audit (CSV)", pd.DataFrame(build_schedule(), columns=["Metric ID", "Value", "Unit", "Evidence", "Source or formula"]).to_csv(index=False), "ATLAS_KR_source_audit.csv", "text/csv")
