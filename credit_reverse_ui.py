"""Reverse stress dashboard and downloads."""
import altair as alt
import pandas as pd
import streamlit as st

from credit_reverse import CASH_TOL, GRID_STEPS, REFINEMENTS, THRESHOLDS, VARIABLES
from credit_reverse import calculate, limit, matrix, study, without_refinancing
from report_pdf import build_research_pdf

OUTCOMES = {"annual": "Annual coverage proxy (×)", "cash": "Minimum cash (USDm)",
            "capacity": "Ending unused revolver (USDm)", "funding": "Peak unmet funding (USDm)"}
GUIDE = {
    "Conventional and reverse stress": "A conventional test asks what a 5 pp revenue shock does to liquidity. "
    "A reverse test asks how large that shock must be to cross a chosen financial threshold.",
    "Coverage and operating leverage": "Cash available divided by scheduled service gives the coverage proxy. "
    "USD 80m against USD 100m due is 0.8×. Cash already on hand can still pay the difference. "
    "Here EBITDA changes flow dollar-for-dollar into pre-interest operating cash before incremental working capital and capex.",
    "Cash buffer and revolver exhaustion": "USD 700m after financing breaches a USD 750m buffer while cash remains available. "
    "A USD 100m draw on USD 100m of accessible capacity exhausts it. Draw conditions may limit access. "
    "Opening headroom is an input and the bridge tracks incremental draws, interest and optional repayments.",
    "Refinancing dependency": "Removing USD 1bn of new borrowing removes cash proceeds and can improve the coverage proxy through lower interest.",
    "Seasonality and sensitivity": "Annual cash can be identical while less cash arrives in the repayment period. "
    "Combined sensitivity changes two inputs while holding the others fixed. Narrow crossings can escape detection.",
    "Unmet funding and legal default": "USD 10m unpaid after cash and permitted financing is a USD 10m modeled funding gap. "
    "A legal conclusion requires instrument terms and actual payment evidence.",
}


def threshold_table(findings):
    return pd.DataFrame([{"Threshold": THRESHOLDS[key], "Finding": item["status"],
                          "Last passing shock": item["low"], "First breaching shock": item["high"],
                          "Affected period": item.get("period") or ("Annual" if key == "annual" else ""),
                          "Sampled crossings": item["transitions"], "Sampled recovery": item["recovery"],
                          "Non-monotonic samples": item["non_monotonic"]}
                         for key, item in findings.items()])


REVERSE_DOWNLOAD_EDITION = 1


def render_reverse(case, facts, schedule, rows, weights, table_md):
    st.subheader("Reverse Stress Testing")
    st.write("Choose a financial threshold and find how much additional stress crosses it.")
    context = f"The Kroger Co. · {case['case']} · {case['cash_timing']}"
    st.caption(context)
    if "fixed_operating_cost_share" in case:
        st.caption(f"Analyst assumptions · fixed cost share {case['fixed_operating_cost_share']:.0%} · "
                   f"incremental EBITDA cash realization {case.get('ebitda_cash_realization', 1):.0%}. "
                   "Margin compression adds to the variable input-cost rate.")
    variable = st.selectbox("Stress variable", list(VARIABLES), format_func=lambda v: VARIABLES[v][0])
    threshold = st.selectbox("Focus threshold", list(THRESHOLDS), format_func=THRESHOLDS.get)
    target = st.selectbox("Analytical coverage target", [1.0, 1.2, 1.5], format_func=lambda n: f"{n:.1f}×")
    period = st.selectbox("Repayment period", ["First affected period", "Weakest period", *[r["period_end"] for r in rows]])
    findings, samples = study(case, facts, schedule, variable, target, period)
    label = VARIABLES[variable][0]
    upper = limit(case, variable)
    method = (f"{label} · range 0 to {upper:,.2f} · up to {GRID_STEPS} intervals and {REFINEMENTS} bisections. "
              f"Cash tolerance {CASH_TOL:.2f} USDm. Narrow crossings between samples can escape detection.")
    st.caption(method)
    table = threshold_table(findings)
    st.dataframe(table, hide_index=True, column_config={
        c: st.column_config.NumberColumn(format="%.4f") for c in ("Last passing shock", "First breaching shock")})
    active = findings[threshold]
    present = active.get("result")
    explanation = f"{THRESHOLDS[threshold]} · {active['status'].lower()}"
    if present:
        explanation += f" at {active['high']:,.2f} ({label.lower()}) from the starting scenario. "
        if active.get("period"):
            explanation += f"The affected bucket ends {active['period']}. "
        explanation += (f"Annual cash available is {present['cfads']:,.2f} USDm against {present['service']:,.2f} USDm due. "
                        f"Minimum cash is {present['cash']:,.2f} USDm and peak unmet funding is {present['funding']:,.4f} USDm.")
    st.info(explanation)
    order = sorted((item["high"], THRESHOLDS[key]) for key, item in findings.items() if item["high"] is not None)
    if order:
        st.write("Observed order along this stress path · " + " → ".join(name for _, name in order))
    st.caption("Zero starting accessible headroom indicates an unavailable facility. Exhaustion requires modeled borrowing.")
    st.caption("Independent contractual covenant leverage and stressed contractual headroom remain unavailable for Kroger.")
    base = calculate(case, facts, schedule)
    inputs = pd.DataFrame([{"Trial": name, "Revenue growth (%)": s["revenue_change"] * 100,
                            "Revenue (USDm)": r["sales"], "EBITDA (USDm)": r["ebitda"],
                            "Margin (%)": 100 * r["ebitda"] / r["sales"] if r["sales"] else None,
                            "Cash PP&E (USDm)": s["capex"], "Working capital use (USDm)": s["wc_use"],
                            "Opening usable cash (USDm)": s["usable_cash"], "Access (USDm)": s["accessible_revolver"],
                            "Cash buffer (USDm)": s["minimum_cash"], "Refinance (USDm)": s["refinance"],
                            "Refinance fees (USDm)": s.get("refinance_cost", 0),
                            "Revolver coupon (%)": 100 * s["draw_coupon"], "Refinance coupon (%)": 100 * s["refinance_coupon"]}
                           for name, s, r in ([("Starting scenario", case, base)] +
                                              ([("Breaching trial", active["inputs"], present)] if present else []))])
    names = {"period_end": "Period ending", "opening_cash": "Opening cash", "cfads_proxy": "Cash available for service",
             "scheduled_service_including_draw_interest": "Debt service", "distributions": "Distributions",
             "pre_financing_cash": "Cash before financing", "assumed_refinancing_cash": "Refinancing proceeds",
             "refinancing_cost": "Refinancing fees", "draw": "Revolver draw", "revolver_repayment": "Revolver repayment",
             "closing_cash": "Closing cash before flooring", "remaining_accessible_commitment": "Unused capacity",
             "funding_shortfall": "Unmet funding"}
    bridge = pd.DataFrame(present["rows"] if present else rows)[list(names)].rename(columns=names)
    with st.expander("Starting assumptions and threshold liquidity bridge"):
        st.dataframe(inputs.round(2), hide_index=True)
        st.caption("Other assumptions stay fixed. Maintenance PP&E is unavailable separately. See the active credit scenario for complete inputs.")
        st.dataframe(bridge.round(4), hide_index=True)
    metric = st.selectbox("Chart and sensitivity outcome", list(OUTCOMES), format_func=OUTCOMES.get)
    title = OUTCOMES[metric]
    trend = pd.DataFrame({label: [x for x, _ in samples], title: [r[metric] for _, r in samples]})
    chart = alt.Chart(trend).mark_line().encode(x=alt.X(label, type="quantitative"), y=alt.Y(title, type="quantitative"))
    if present:
        chart += alt.Chart(pd.DataFrame({label: [active["high"]]})).mark_rule(color="#ed945c", strokeDash=[4, 4]).encode(
            x=alt.X(label, type="quantitative"))
    st.altair_chart(chart, width="stretch")
    st.caption("Lines connect sampled model outputs. The marker shows the focused threshold along the shock axis.")
    st.subheader("Combined stress sensitivity")
    options = [v for v in VARIABLES if v != variable and {v, variable} != {"fees", "proceeds"}]
    second = st.selectbox("Second stress variable", options, format_func=lambda v: VARIABLES[v][0])
    x_max = upper * st.selectbox("Share of primary stress range", [.25, .5, 1.0], format_func=lambda n: f"{n:.0%}")
    y_max = limit(case, second) * st.selectbox("Share of secondary stress range", [.25, .5, 1.0], format_func=lambda n: f"{n:.0%}")
    other = VARIABLES[second][0]
    cells = pd.DataFrame(matrix(case, facts, schedule, variable, second, x_max, y_max, target, period))
    cells = cells.drop_duplicates(["x", "y"]).rename(columns={"x": label, "y": other, "flags": "Overlapping findings", **OUTCOMES})
    layer = alt.Chart(cells).encode(x=alt.X(label, type="ordinal", axis=alt.Axis(format=".2f")),
                                   y=alt.Y(other, type="ordinal", sort="descending", axis=alt.Axis(format=".2f")))
    st.altair_chart(layer.mark_rect().encode(color=alt.Color(title, type="quantitative", scale=alt.Scale(scheme="blues")),
                                            tooltip=[label, other, title, "Overlapping findings"])
                    + layer.mark_text(color="#ffffff", stroke="#172332", strokeWidth=0.3).encode(
                        text=alt.Text(title, type="quantitative", format=",.2f")), width="stretch")
    no_refi, _ = study(without_refinancing(case), facts, schedule, variable, target, period)
    comparison = pd.DataFrame([{"Threshold": THRESHOLDS[k], "Selected financing": findings[k]["high"],
                                "No refinancing": no_refi[k]["high"], "No refinancing finding": no_refi[k]["status"]}
                               for k in THRESHOLDS])
    alternate_timing = "Equal allocation" if case["cash_timing"] == "FY2025 cash-flow pattern" else "FY2025 cash-flow pattern"
    alternate = {**case, "cfo_weights": (.25,) * 4, "capex_weights": (.25,) * 4}
    if alternate_timing == "FY2025 cash-flow pattern":
        alternate.update(cfo_weights=tuple(weights["cfo_ytd"]), capex_weights=tuple(weights["capex_ytd"]))
    timing, _ = study(alternate, facts, schedule, variable, target, period)
    comparison[alternate_timing] = [timing[k]["high"] for k in THRESHOLDS]
    comparison["Alternate timing finding"] = [timing[k]["status"] for k in THRESHOLDS]
    with st.expander("Refinancing, cash timing and lender follow-up"):
        st.dataframe(comparison.round(4), hide_index=True)
        st.write("Reconcile maturity dates and refinancing commitments. Confirm whether cash is unrestricted and the revolver remains drawable under stress.")
        if variable in ("wc", "capex"):
            st.write("Check collection periods, inventory needs, supplier terms and committed capital expenditure.")
    with st.expander("Understand the Metrics · Reverse stress"):
        for header, detail in GUIDE.items():
            st.markdown(f"**{header}.** {detail}")
    cost_assumptions = (f"Fixed cost share {case['fixed_operating_cost_share']:.0%}. "
                        f"EBITDA cash realization {case.get('ebitda_cash_realization', 1):.0%}. "
                        f"Other operating adjustment {case.get('incremental_cash_adjustment', 0):,.2f} USDm."
                        if "fixed_operating_cost_share" in case else "Original percentage-margin model.")
    report = "\n\n".join(("# ATLAS | Kroger reverse stress research", context, method, cost_assumptions,
                           f"Coverage target {target:.1f}× · {period}.", explanation,
                           "## Thresholds", table_md(table.round(4)),
                           "## Starting assumptions", table_md(inputs.round(4)),
                           "## Focused liquidity bridge (USDm)", table_md(bridge.round(4)),
                           "## Refinancing and cash timing comparisons", table_md(comparison.round(4)),
                           "## Combined sensitivity", table_md(cells[[label, other, title]].round(4)),
                           "[Kroger FY2025 Form 10-K](https://www.sec.gov/Archives/edgar/data/56873/000110465926037723/kr-20260131x10k.htm)"))
    st.download_button("Download reverse stress report (Markdown)", report, "ATLAS_KR_reverse_stress.md", "text/markdown",
                       on_click="ignore")
    st.download_button("Download combined sensitivity (CSV)", cells.to_csv(index=False), "ATLAS_KR_reverse_matrix.csv", "text/csv",
                       on_click="ignore")
    st.download_button("Download reverse thresholds (CSV)", table.to_csv(index=False), "ATLAS_KR_reverse_thresholds.csv", "text/csv",
                       on_click="ignore")
    try:
        pdf = build_research_pdf(report, company="The Kroger Co.", ticker="KR", source="SEC filings and analyst scenarios",
                                 latest_session="2026-01-31", report_title="Reverse Stress Research")
    except ImportError:
        st.info("Install the PDF reporting dependency to enable the PDF export.")
    else:
        st.download_button("Download reverse stress report (PDF)", pdf, "ATLAS_KR_reverse_stress.pdf", "application/pdf",
                           on_click="ignore")
