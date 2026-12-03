"""Private multi-borrower Treasury workspace."""
import pandas as pd
import streamlit as st
from requests import RequestException

from atlas_config import sec_contact
from financial_engine import get_filing_html
from treasury_filing import annual_maturity_candidates, financing_table_candidates

from home_depot_credit import render_home_depot
from treasury_cases import (
    CASES, VERIZON_FX_ISSUANCES, comparison, covenant_debt_capacity, evidence_rows, funding_scenarios,
    operating_funding_scenarios, reverse_borrower_funding, translate_issued_principal,
)


def render_treasury(table_md, *, preview=False):
    name = st.selectbox("Treasury case", ["Home Depot", *CASES, "Verizon and Union Pacific comparison"])
    if name == "Home Depot":
        render_home_depot(table_md, preview=preview, treasury=True)
        return
    if name not in CASES:
        frame = pd.DataFrame(comparison())
        st.dataframe(frame, hide_index=True)
        st.write("Verizon’s first maturity bucket is a larger share of its disclosed repayment schedule. "
                 "The two schedules differ in lease treatment. Read the maturity scope before comparing.")
        st.download_button("Download Treasury comparison (CSV)", frame.to_csv(index=False), "treasury_comparison.csv")
        return
    case = CASES[name]
    frame = pd.DataFrame(evidence_rows(name))
    bridge = pd.DataFrame(case["bridge"], columns=["Carrying reconciliation item", "USDm"])
    st.subheader(f"{name} · FY2025 Treasury evidence")
    st.caption(case["scope"])
    st.metric("First-year maturity share", f"{100 * case['maturities'][0] / frame['Reported maturity (USDm)'].sum():.2f}%")
    st.dataframe(bridge, hide_index=True)
    st.write(f"Reported carrying value ${case['carrying']:,}m. "
             f"Difference after reconciliation ${case['carrying'] - bridge['USDm'].sum():,}m.")
    st.bar_chart(frame.set_index("Period")["Reported maturity (USDm)"], y_label="USD millions")
    st.dataframe(frame, hide_index=True, column_config={"Source": st.column_config.LinkColumn()})
    st.write(case["comment"])
    st.markdown(f"[Fiscal 2025 Form 10-K · {case['note']}]({case['url']})")
    st.download_button("Download reviewed maturities (CSV)", frame.to_csv(index=False), f"{name}_maturities.csv")
    if name == "Verizon":
        with st.expander("Foreign currency issuance and swaps"):
            st.write("Note 7 identifies these issued amounts. Item 7A and Note 9 report $36,074m gross "
                     "cross-currency swap notional. The company uses these swaps to fix designated cash flows in USD.")
            issue = st.selectbox("Reported issuance", VERIZON_FX_ISSUANCES,
                                 format_func=lambda row: f"{row[0]} · {row[2]:,}m {row[1]}")
            start = st.number_input(f"Assumed USD per {issue[1]}", min_value=.0001, value=None, format="%.4f")
            shock = st.number_input("Foreign currency change against USD (%)", -99., 100., 10.)
            if start is not None:
                fx = pd.DataFrame([{"Issuance": issue[0], "Currency": issue[1], "Issued face (millions)": issue[2],
                                    "Assumed USD per unit": start, "Assumed currency change (%)": shock,
                                    **translate_issued_principal(issue[2], start, shock), "Source": case["url"]}])
                st.dataframe(fx.round(4), hide_index=True)
                st.download_button("Download FX issuance illustration (CSV)", fx.to_csv(index=False),
                                   "VZ_fx_issuance.csv")
            st.caption("Illustration uses original issued principal before hedges. If EUR 100m costs $1.10 per euro, "
                       "a 10% stronger euro raises the USD equivalent by $11m. This does not establish current "
                       "outstanding face amount, net FX exposure, or accounting P&L.")
    with st.expander("Revolving facility covenant evidence"):
        if name == "Verizon":
            st.write("Verizon reports that its revolving facility has no financial maintenance covenant. "
                     "Other debt agreements have restrictive provisions. Review those agreements separately.")
        else:
            st.write("Union Pacific reports compliance with the adjusted debt-to-EBITDA maintenance test "
                     "at 31 December 2025. Its defined debt was approximately $33.5bn, against disclosed capacity of $47.7bn. "
                     "The resulting $14.2bn difference measures debt capacity under the covenant at that date. "
                     "The separate reported undrawn facility was $2.0bn.")
            change = st.number_input("Assumed covenant EBITDA change (%)", -99., 100., 0.)
            debt_change = st.number_input("Assumed change in covenant-defined debt (USDm)", -33500., value=0.)
            covenant = pd.DataFrame([{"Test date": "2025-12-31", "Assumed EBITDA change (%)": change,
                                      "Assumed debt change (USDm)": debt_change,
                                      **covenant_debt_capacity(47700, 33500, change, debt_change),
                                      "Source": case["url"]}])
            st.dataframe(covenant.round(2), hide_index=True)
            st.caption("Illustration scales the rounded issuer capacity proportionally with assumed covenant EBITDA. "
                       "It holds the leverage limit and other adjustments constant. The exact contractual ratio and "
                       "EBITDA build remain unverified. A negative gap signals a modeled shortfall under these assumptions.")
            st.download_button("Download covenant capacity illustration (CSV)", covenant.to_csv(index=False),
                               "UNP_covenant_capacity.csv")
    if not preview:
        with st.expander("Review SEC filing table candidates"):
            st.caption("Candidates use table structure. Confirm the debt note, reporting period, currency and units against the filing.")
            state_key = f"treasury_filing_candidates_{name}"
            if st.button("Find annual maturity tables", key=f"treasury_find_{name}"):
                st.session_state.pop(state_key, None)
                try:
                    html = get_filing_html(case["url"], sec_contact())
                    st.session_state[state_key] = (annual_maturity_candidates(html, 2026),
                                                   financing_table_candidates(html, 2025))
                except (RequestException, ValueError):
                    st.warning("SEC filing retrieval failed. Check local configuration or access and use the reviewed evidence above.")
            if state_key in st.session_state:
                candidates, financing = st.session_state[state_key]
                if financing:
                    st.caption("Issuance rows report original transactions. Carrying controls are aggregate rows. "
                               "These candidates are excluded from funded debt and refinancing calculations.")
                    financing_frame = pd.DataFrame(financing).assign(Source=case["url"])
                    st.dataframe(financing_frame, hide_index=True)
                    if st.checkbox("I reviewed these financing candidates and their units in the original filing",
                                   key=f"treasury_financing_review_{name}"):
                        st.download_button("Download reviewed financing candidates (CSV)",
                                           financing_frame.assign(Evidence="Session analyst reviewed").to_csv(index=False),
                                           f"{name}_financing_candidates.csv")
                if candidates:
                    st.dataframe(pd.DataFrame(candidates), hide_index=True)
                    selected = st.selectbox("Candidate filing table", [row["Filing table"] for row in candidates],
                                            key=f"treasury_candidate_{name}")
                    row = next(row for row in candidates if row["Filing table"] == selected)
                    keys = [str(year) for year in range(2026, 2031)] + ["thereafter"]
                    differences = [row[key] - amount for key, amount in zip(keys, case["maturities"], strict=True)]
                    st.dataframe(pd.DataFrame({"Bucket": keys, "Candidate less reviewed (USDm)": differences}),
                                 hide_index=True)
                    if st.checkbox("I confirmed the table against the linked source", key=f"treasury_confirm_{name}_{selected}"):
                        evidence = pd.DataFrame([{**row, "Source": case["url"], "Evidence": "Session analyst confirmed"}])
                        st.download_button("Download confirmed evidence (CSV)", evidence.to_csv(index=False),
                                           f"{name}_filing_evidence.csv", key=f"treasury_download_{name}")
                else:
                    st.info("No unambiguous six-bucket annual table was identified.")
    with st.expander("Understand the Metrics · Maturity concentration"):
        st.write("Divide the first-year maturity bucket by the total disclosed schedule. "
                 "For example, $2bn due next year out of $20bn is 10%. "
                 "The measure indicates how much repayment is concentrated near term. "
                 "Cash availability and committed financing determine how easily that amount can be funded.")
    with st.expander("Conditional annual refinancing and operating stress"):
        st.caption("Supply pre-interest operating cash before incremental stress and cash investment. Include omitted "
                   "obligations in other uses. Net accessible funding of any commercial-paper support. "
                   "These annual scenarios exclude intra-year cash timing and interest on facility draws.")
        operating_model = st.checkbox("Project operating cash from reported financials")
        labels = {"opening": "Opening usable cash", "incremental_wc": "Additional working-capital use",
                  "investment": "Cash investment", "existing_interest": "Existing cash interest",
                  "other": "Other uses including distributions and out-of-scope debt obligations",
                  "capacity": "Accessible financing after overlap"}
        if not operating_model:
            labels.update(operating_cash="Projected pre-interest operating cash",
                          operating_reduction="Operating cash reduction")
        inputs = {key: st.number_input(f"{label} (USDm)", min_value=None if key == "operating_cash" else 0.,
                                       value=None, key=f"treasury_{name}_{key}") for key, label in labels.items()}
        coupon = st.number_input("Replacement coupon (%)", 0., 100., 6.)
        fee = st.number_input("Upfront fee (%)", 0., 100., 1.)
        fraction = st.number_input("Transition year fraction outstanding", 0., 1., .5)
        term = st.number_input("Replacement term (years)", 1, 40, 5)
        amortize = st.checkbox("Equal principal repayments after transition")
        if operating_model:
            historical_interest = st.number_input("Historical net cash interest embedded in CFO (USDm)",
                                                  min_value=0., value=None)
            growth = st.number_input("Revenue change (%)", -100., 100., -10.)
            margin = st.number_input("Additional margin change (pp)", -100., 100., 0.)
            fixed = st.number_input("Fixed share of baseline EBITDA-level costs (%)", 0., 100., 30.)
            realization = st.number_input("EBITDA change realized in cash (%)", 0., 100., 100.)
            st.caption("Historical interest is added back to CFO once. The existing projected cash interest input "
                       "belongs to the debt-service denominator. Incremental working capital and investment "
                       "are each deducted once in the shared bridge.")
        options = dict(coupon=coupon, fee=fee, fraction=fraction, term=term, amortize=amortize)
        if all(value is not None for value in inputs.values()) and (not operating_model or historical_interest is not None):
            try:
                if operating_model:
                    scenario_inputs = inputs | options
                    working_capital = scenario_inputs.pop("incremental_wc")
                    investment = scenario_inputs.pop("investment")
                    rows = operating_funding_scenarios(
                        name, historical_interest=historical_interest, revenue_change=growth / 100, margin_pp=margin,
                        fixed_share=fixed / 100, realization=realization / 100, incremental_wc=working_capital,
                        investment=investment, funding=scenario_inputs,
                    )
                else:
                    rows = funding_scenarios(name, **inputs, **options)
            except ValueError as exc:
                st.warning(str(exc))
            else:
                results = pd.DataFrame(rows)
                st.dataframe(results.round(3), hide_index=True)
                st.download_button("Download funding scenarios (CSV)", results.to_csv(index=False),
                                   f"{name}_funding.csv")

                if st.checkbox("Run reverse tests on a displayed scenario", key=f"treasury_reverse_{name}"):
                    selected = st.selectbox(
                        "Scenario to test", range(len(rows)),
                        format_func=lambda i: " · ".join(filter(None, (
                            rows[i].get("Operating method"), rows[i]["Replacement assumption"]))))
                    target = st.number_input("Analytical coverage target", .01, 10., 1., key=f"cov_target_{name}")
                    upper = st.number_input("Maximum coupon to test (%)", coupon, 100., max(coupon, 20.))
                    reverse = pd.DataFrame(reverse_borrower_funding(
                        name, rows[selected], capacity=inputs["capacity"], coupon=coupon, fee=fee,
                        fraction=fraction, term=term, amortize=amortize, coverage_target=target,
                        coupon_upper=upper))
                    st.dataframe(reverse.round(4), hide_index=True)
                    st.caption("Search starts at the selected scenario and changes one assumption at a time. "
                               "An already-breached result describes that starting scenario. A tested endpoint "
                               "shows the end of the chosen range. Coverage and funding are distinct constraints.")
                    st.download_button("Download reverse funding results (CSV)", reverse.to_csv(index=False),
                                       f"{name}_reverse_funding.csv")
