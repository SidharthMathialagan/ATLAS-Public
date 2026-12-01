"""Local historical borrower evidence review and conditional operating projections."""
from urllib.parse import urlsplit

import pandas as pd
import streamlit as st

from borrower_scenarios import carrying_reconciliation, compare_operating_models
from credit_operating import incremental_working_capital, revised_capex


def render_borrower_operating(ticker, indexed, annual, days, table_md, key):
    names = ("Revenue", "Operating income", "Operating D&A", "Operating cash flow")
    if not annual or any(pd.isna(indexed.get(name)) for name in names):
        st.caption("An alternative operating model needs annual revenue, operating income, operating D&A and operating cash flow.")
        return ""
    with st.expander("Conditional operating and cash investment scenarios"):
        if not st.checkbox("Model annual operating cash under analyst assumptions", key=f"{key}_op"):
            return ""
        sales, ebit, da, cfo = (float(indexed[name]) for name in names)
        st.caption("Compare identical revenue shocks using the selected filing. Both methods share the same cash conversion assumption.")
        growth = st.number_input("Revenue change from historical sales (%)", -100., 100., -10., key=f"{key}_growth")
        margin = st.number_input("Separate variable input-cost shock (pp of sales)", -20., 20., 0., key=f"{key}_margin")
        share = st.slider("Analyst fixed operating cost share (%)", 0, 100, 30, key=f"{key}_fixed")
        realization = st.slider("Incremental EBITDA carried into cash (%)", 0, 100, 100, key=f"{key}_cash_realization")
        capex = indexed.get("Capital expenditure")
        if pd.isna(capex):
            capex = indexed.get("Cash investment including other items")
        interest = st.number_input("Aligned cash interest add-back (USDm)", min_value=0., value=None, key=f"{key}_cash_interest")
        investment = st.number_input("Base cash investment (USDm)", min_value=0.,
                                     value=float(capex) if pd.notna(capex) else None, key=f"{key}_capex")
        incremental = st.number_input("Added maintenance, committed spending or overrun (USDm)", min_value=0., key=f"{key}_inc_capex")
        discretionary = st.number_input("Identified discretionary base investment (USDm)", min_value=0., key=f"{key}_discretionary")
        deferred = st.number_input("Discretionary spending deferred (USDm)", min_value=0., key=f"{key}_defer")
        cost = st.number_input("Aligned annual purchase or inventory cost base (USDm)", min_value=0., value=None, key=f"{key}_purchases")
        dso, dio, dpo = [st.number_input(label, value=0., key=f"{key}_{short}") for label, short in (
            ("Additional receivable days", "dso"), ("Additional inventory days", "dio"), ("Additional payable days", "dpo"))]
        extra = st.number_input("Other incremental working-capital use (USDm)", value=0., key=f"{key}_additional_wc")
        if interest is None or investment is None or (cost is None and (dio or dpo)):
            st.info("Enter aligned interest and investment explicitly, and a cost base if changing inventory or payable days. Zero is an explicit input.")
            return ""
        try:
            timing = incremental_working_capital(sales * (1 + growth / 100), cost or 0., days, (dso, dio, dpo))
            capex_use = revised_capex(investment, incremental, discretionary, deferred)
            scenarios, fixed = compare_operating_models(
                sales=sales, ebit=ebit, da=da, cfo=cfo, cash_interest=interest, growth=growth / 100, margin_pp=-margin,
                fixed_share=share / 100, realization=realization / 100, additional_wc=extra + sum(timing.values()),
                cash_investment=capex_use)
        except ValueError as exc:
            st.warning(str(exc))
            return ""
        frame = pd.DataFrame(scenarios).round(2)
        assumptions = (f"Analyst assumptions · revenue change {growth:.2f}% · added variable cost {margin:.2f} pp · "
                       f"fixed share {share}% · cash conversion {realization}% · cash interest add-back {interest:,.2f} USDm. "
                       f"Investment {investment:,.2f} + {incremental:,.2f} − {deferred:,.2f} USDm. "
                       "Incremental cash timing (USDm) · " + " · ".join(f"{name} {amount:+,.2f}" for name, amount in timing.items()))
        stats = pd.DataFrame({"Measure": ["Fixed operating costs (USDm)", "Variable operating costs (USDm)",
                                         "EBITDA break-even sales (USDm)", "EBIT break-even sales (USDm)", "Operating leverage (×)"],
                              "Value": [fixed[k] for k in ("fixed_cost", "variable_cost", "ebitda_break_even",
                                                           "ebit_break_even", "operating_leverage")]}).round(2)
        st.caption(assumptions)
        st.dataframe(frame, hide_index=True)
        st.dataframe(stats, hide_index=True)
        st.write("When sales fall, fixed costs absorb a larger share of revenue. A five-day collection delay adds five days of sales to cash tied up in receivables in this model. Apply only incremental changes to avoid counting working capital already embedded in historical operating cash.")
        st.caption("Confirm payment dates, investment commitments, and the definition of the cash-interest add-back before using the conditional cash figure to size a funding requirement.")
        st.download_button("Borrower operating scenario CSV", frame.to_csv(index=False), f"ATLAS_{ticker}_operating.csv", "text/csv")
        return "\n\n## Conditional operating models\n\n" + assumptions + "\n\n" + table_md(frame) + "\n\n" + table_md(stats)


def render_debt_review(ticker, table_md, key):
    with st.expander("Instrument and facility evidence review"):
        if not st.checkbox("Review source-confirmed debt components", key=f"{key}_debt"):
            return ""
        st.caption("Enter one comparable carrying-value perimeter. Keep contractual principal separate. Exclude lease debt, commercial paper and revolver drawings already captured in another row.")
        reported = st.number_input("Reported carrying value of this perimeter (USDm)", min_value=0., value=None, key=f"{key}_carrying")
        columns = ["Instrument", "Principal (USDm)", "Carrying value (USDm)", "Coupon (%)", "Rate basis",
                   "Contractual maturity", "SEC filing link", "Disclosure locator or terms", "Reviewed"]
        frame = pd.DataFrame({column: pd.Series(dtype="float64" if "(USDm)" in column or column == "Coupon (%)"
                                                   else "bool" if column == "Reviewed" else "str")
                              for column in columns})
        reviewed = st.data_editor(frame, num_rows="dynamic", hide_index=True, key=f"{key}_instruments")
        if reviewed.empty:
            return ""
        links = reviewed["SEC filing link"].fillna("").map(urlsplit)
        valid_links = links.map(lambda u: u.scheme == "https" and u.netloc in {"www.sec.gov", "sec.gov"}
                                and u.path.startswith("/Archives/edgar/data/"))
        complete = (reviewed["Reviewed"].fillna(False) & valid_links & reviewed["Instrument"].fillna("").str.strip().ne("")
                    & reviewed["Disclosure locator or terms"].fillna("").str.strip().ne(""))
        if not complete.all() or reviewed["Instrument"].duplicated().any():
            st.warning("Confirm each uniquely named instrument and add its EDGAR filing and disclosure location.")
            return ""
        for column in ("Principal (USDm)", "Carrying value (USDm)", "Coupon (%)"):
            if reviewed[column].dropna().lt(0).any():
                st.warning("Enter nonnegative principal, carrying values and coupon rates.")
                return ""
        clean = reviewed.astype(object).where(reviewed.notna(), None)
        result = carrying_reconciliation(reported, clean.to_dict("records"))
        st.dataframe(pd.DataFrame([result]) if result else pd.DataFrame({"Status": ["Carrying value reconciliation unavailable"]}), hide_index=True)
        st.caption("This is an analyst-reviewed evidence schedule. A matching total does not establish the contractual date or borrowing access.")
        st.download_button("Reviewed debt evidence CSV", clean.to_csv(index=False), f"ATLAS_{ticker}_debt_review.csv", "text/csv")
        summary = table_md(pd.DataFrame([result])) if result else "Carrying value reconciliation unavailable."
        return "\n\n## Analyst-reviewed debt evidence\n\n" + table_md(clean) + "\n\n" + summary
