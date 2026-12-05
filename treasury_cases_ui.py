"""Private multi-borrower Treasury workspace."""
from datetime import date

import pandas as pd
import streamlit as st
from requests import RequestException

from atlas_config import sec_contact
from financial_engine import get_filing_html
from treasury_filing import annual_maturity_candidates, financing_table_candidates, note_term_table_candidates

from home_depot_credit import POST_SWAP_FLOATING_PRINCIPAL, home_depot_comparison_row, render_home_depot
from report_pdf import build_research_pdf
from treasury_covenants import (
    CAT_AGREEMENT, CAT_EQUITY, CAT_FILING, CAT_NET_WORTH_FLOOR, CAT_PENSION_AOCI,
    CFSC_COVERAGE_FLOOR, cat_covenant_evidence, cat_net_worth, conditional_cfsc_coverage, covenant_headroom,
)
from treasury_cases import (
    CASES, EXXON_PREDECESSOR_FILING, EXXON_PREDECESSOR_NONCURRENT_FOREIGN_USDM,
    EXXON_TRANSITION_FILING, VERIZON_FX_ISSUANCES, WALMART_CURRENCY_SWAP_FAIR_VALUE_USDM,
    WALMART_CURRENCY_SWAP_NOTIONAL_USDM, WALMART_FOREIGN_DEBT_USDM, NVIDIA_NOTES, annual_funding_waterfall, comparison, covenant_debt_capacity, evidence_rows, funding_scenarios,
    exxon_predecessor_debt, maturity_buckets, nvidia_note_summary, operating_funding_scenarios, reverse_borrower_funding, translate_issued_principal, translate_walmart_debt_proxy,
)


CUMULATIVE_TREASURY_MATURITIES = 1


WALMART_FACILITY_TITLE = "U.S. commercial paper backup facilities"
RATE_EXPOSURE_COMPARISON_TITLE = "Post-hedge interest-rate exposure"
HISTORICAL_MATURITY_DOWNLOAD = "Download {borrower} reviewed maturities (CSV)"
COMPARISON_MATURITY_HEADING = "Reported debt and maturity concentration"
SELECTED_FUNDING_INTERPRETATION_TITLE = "What the selected funding scenario means"
DEBT_INSTRUMENTS_GUIDE_TITLE = "Understand the Metrics · Debt instruments and maturity concentration"
FX_EXPOSURE_GUIDE = (
    "Transaction exposure is the change in home-currency cash needed to make a foreign-currency payment. "
    "For unhedged principal of €100m, a move from 1.10 to 1.21 USD per EUR raises the USD equivalent "
    "from $110m to $121m. Matching currency receipts or swap cash flows can alter the cash result.",
    "Translation exposure arises when foreign-currency balances are expressed in the reporting currency. "
    "The USD value can change before any payment is made. The accounting effect depends on the item and hedge designation.",
    "Economic exposure covers longer-term effects on pricing, costs and competitiveness. "
    "A debt schedule alone cannot measure it.",
)


def render_fx_guide():
    with st.expander("Understand the Metrics · Currency exposure"):
        for explanation in FX_EXPOSURE_GUIDE:
            st.write(explanation)


def download_treasury_report(label, report, filename, *, company, ticker, date, source):
    st.download_button(f"Download {label} (Markdown)", report, f"{filename}.md", "text/markdown", on_click="ignore")
    try:
        pdf = build_research_pdf(report, company=company, ticker=ticker, source=source,
                                 latest_session=date, report_title=label.title())
    except ImportError:
        st.info("Install the PDF reporting dependency to enable PDF exports.")
    else:
        st.download_button(f"Download {label} (PDF)", pdf, f"{filename}.pdf", "application/pdf", on_click="ignore")


def render_cat_covenants(table_md):
    st.subheader("Caterpillar and Cat Financial · facility covenants")
    st.caption("31 December 2025 · separate borrower perimeters · USD millions unless stated")
    evidence = pd.DataFrame(cat_covenant_evidence())
    st.dataframe(evidence.round(3), hide_index=True, column_config={
        "Executed agreement": st.column_config.LinkColumn(), "Issuer filing": st.column_config.LinkColumn(),
    })
    st.write("The parent net worth bridge subtracts signed pension and postretirement AOCI from filed equity. "
             "$21,318m minus negative $70m equals $21,388m, matching the issuer figure. "
             "Cat Financial’s ratios are reported observations. The lender numerator and six month-end "
             "balances have not been independently recreated.")
    st.markdown(f"[Executed five-year agreement §§5.03–5.04]({CAT_AGREEMENT}) · [2025 Form 10-K]({CAT_FILING})")
    with st.expander("Conditional maintenance covenant sensitivity"):
        equity_change = st.number_input("Change in Caterpillar shareholders’ equity (USDm)", value=0.)
        pension_change = st.number_input("Change in excluded pension AOCI (USDm)", value=0.)
        value = cat_net_worth(CAT_EQUITY + equity_change, CAT_PENSION_AOCI + pension_change)
        cfsc_profit = st.number_input("Change in Cat Financial covenant coverage numerator (%)", -100., 100., 0.)
        interest = st.number_input("Change in Cat Financial covenant interest expense (%)", -99., 100., 0.)
        coverage = conditional_cfsc_coverage(cfsc_profit, interest)
        results = pd.DataFrame([
            {"Borrower": "Caterpillar Inc.", "Measure": "Conditional net worth (USDm)", "Result": value,
             "Gap to minimum": covenant_headroom(value, CAT_NET_WORTH_FLOOR, "minimum")},
            {"Borrower": "Cat Financial", "Measure": "Conditional coverage based on reported ratio (×)",
             "Result": coverage, "Gap to minimum": covenant_headroom(coverage, CFSC_COVERAGE_FLOOR, "minimum")},
        ])
        st.dataframe(results.round(3), hide_index=True)
        st.caption("Parent net worth excludes pension AOCI even if equity moves. The subsidiary coverage scenario "
                   "scales a rounded starting ratio and assumes its lender definition stays constant. "
                   "Both sensitivities are illustrative and do not establish future compliance.")
        st.download_button("Download covenant sensitivities (CSV)", results.assign(
            Parent_equity_change_USDm=equity_change, Excluded_pension_AOCI_change_USDm=pension_change,
            CFSC_numerator_change_pct=cfsc_profit, CFSC_interest_change_pct=interest,
            Agreement=CAT_AGREEMENT, Filing=CAT_FILING).to_csv(index=False), "ATLAS_CAT_covenant_sensitivity.csv")
    with st.expander("Understand the Metrics · Covenant headroom"):
        st.write("A maintenance covenant is a test defined by a credit agreement. For a minimum coverage "
                 "requirement of 1.25×, a measured 1.60× gives 0.35× of headroom. Use the agreement’s "
                 "definitions, borrower group and measurement dates. A ratio from published statements "
                 "can differ when the agreement excludes particular items or averages balances.")
    st.download_button("Download covenant evidence (CSV)", evidence.to_csv(index=False), "ATLAS_CAT_covenant_evidence.csv")
    report = (
        "# Caterpillar and Cat Financial | Covenant evidence\n\n"
        "## Contractual evidence\n\n"
        f"[Executed agreement §§5.03–5.04]({CAT_AGREEMENT}) · [2025 Form 10-K]({CAT_FILING})\n\n"
        "The parent net worth measure excludes signed pension and postretirement AOCI. "
        "Cat Financial’s coverage and leverage ratios are issuer-reported. The lender numerator "
        "and six month-end balances have yet to be independently recreated.\n\n"
        + table_md(evidence[["Borrower", "Maintenance test", "Agreement section", "Test cadence"]])
        + "\n\n## Reported balances and covenant headroom\n\n"
        + table_md(evidence[["Maintenance test", "Unit", "Direction", "Threshold", "Issuer reported",
                             "Independently reconciled", "Headroom on reported value"]].round(3))
        + "\n\n## Conditional sensitivity\n\n"
        f"Parent equity change {equity_change:,.2f} USDm and excluded pension AOCI change {pension_change:,.2f} USDm. "
        f"Cat Financial coverage numerator change {cfsc_profit:,.2f}% and interest change {interest:,.2f}%. "
        "Subsidiary sensitivity scales a rounded starting ratio and holds the lender definition constant.\n\n"
        + table_md(results.round(3))
    )
    download_treasury_report("covenant report", report, "ATLAS_CAT_covenants",
                             company="Caterpillar and Cat Financial", ticker="CAT", date="2025-12-31",
                             source="Executed credit agreement and SEC Form 10-K")



def render_exxon_predecessor(table_md):
    st.subheader("Exxon Mobil Corporation · predecessor Treasury evidence")
    st.caption("31 December 2025 · SEC CIK 34088 · USD millions")
    debt = pd.DataFrame(exxon_predecessor_debt().items(), columns=["Measure", "USDm"])
    st.dataframe(debt, hide_index=True)
    st.write("Current maturities are included in notes and loans payable. The noncurrent carrying value "
             "exceeds the sum of rounded currency amounts by $41m. The July 2026 successor registrant "
             "is outside this historical balance and no current financing capacity is inferred.")
    maturities = pd.DataFrame({"Calendar year": [2027, 2028, 2029, 2030],
                               "Filed debt maturities excluding finance leases (rounded USDm)": [2500, 1700, 1700, 5300]})
    st.dataframe(maturities, hide_index=True)
    st.caption("The filing does not provide a like-for-like full schedule in this extract. "
               "The four disclosed years alone cannot establish a whole-portfolio maturity share.")
    with st.expander("Foreign currency debt and net investment hedge"):
        st.write("Note 12 identifies $3.5bn of euro debt and related accrued interest designated as "
                 "a net investment hedge of the European business. The filing reports currency changes in AOCI "
                 "under that method. The gross noncurrent foreign debt base below is broader than the designated hedge.")
        shock = st.number_input("Uniform foreign-currency appreciation versus USD (%)", -99., 100., 0.)
        change = EXXON_PREDECESSOR_NONCURRENT_FOREIGN_USDM * shock / 100
        st.metric("Gross noncurrent debt translation (USDm)", f"{change:,.2f}")
        st.caption("Scales the summed USD carrying equivalent under a uniform currency shock. "
                   "This is not a cash-flow forecast and no net hedge exposure is computed.")
    st.markdown(f"[Predecessor FY2025 Form 10-K · Note 12]({EXXON_PREDECESSOR_FILING}) · "
                f"[Registrant transition · June 2026 Form 10-Q]({EXXON_TRANSITION_FILING})")
    st.download_button("Download predecessor debt evidence (CSV)", debt.assign(
        Reporting_date="2025-12-31", SEC_CIK="34088", Source=EXXON_PREDECESSOR_FILING
    ).to_csv(index=False), "ATLAS_XOM_predecessor_debt.csv")
    fx = pd.DataFrame([{"Foreign-currency appreciation (%)": shock,
                       "Gross noncurrent foreign debt base (USDm)": EXXON_PREDECESSOR_NONCURRENT_FOREIGN_USDM,
                       "Gross debt translation (USDm)": change}])
    st.download_button("Download predecessor FX illustration (CSV)",
                       fx.assign(Source=EXXON_PREDECESSOR_FILING).to_csv(index=False), "ATLAS_XOM_predecessor_fx.csv")
    report = (
        "# Exxon Mobil Corporation | Predecessor debt and FX\n\n"
        "## Filing and borrower perimeter\n\n"
        f"[Predecessor FY2025 Form 10-K · Note 12]({EXXON_PREDECESSOR_FILING}) · "
        f"[Registrant transition · June 2026 Form 10-Q]({EXXON_TRANSITION_FILING})\n\n"
        "The balance date is December 31, 2025 and the predecessor SEC CIK is 34088. "
        "The successor registrant falls outside this snapshot.\n\n"
        + table_md(debt)
        + "\n\n## Disclosed maturity years\n\n"
        "These four years are a partial schedule excluding finance leases.\n\n"
        + table_md(maturities)
        + "\n\n## Conditional currency translation\n\n"
        "The gross foreign debt base is broader than the designated net investment hedge. "
        "The uniform FX shock estimates gross carrying-value translation only. "
        "Net hedge exposure and cash-flow effects require additional inputs.\n\n"
        + table_md(fx.round(2))
    )
    render_fx_guide()
    download_treasury_report("predecessor debt and FX report", report, "ATLAS_XOM_predecessor_debt_fx",
                             company="Exxon Mobil Corporation", ticker="XOM", date="2025-12-31",
                             source="Predecessor Form 10-K and registrant transition Form 10-Q")



def render_treasury(table_md, *, preview=False):
    choices = ["Home Depot", "Verizon", "Union Pacific", "Verizon and Union Pacific comparison"]
    choices.extend(("Walmart", "NVIDIA", "Reviewed Treasury borrowers comparison", "Caterpillar and Cat Financial covenants",
                    "ExxonMobil predecessor debt and FX"))
    name = st.selectbox("Treasury case", choices)
    if name == "Caterpillar and Cat Financial covenants":
        render_cat_covenants(table_md)
        return
    if name == "ExxonMobil predecessor debt and FX":
        render_exxon_predecessor(table_md)
        return
    if name == "Home Depot":
        render_home_depot(table_md, preview=preview, treasury=True)
        return
    if name not in CASES:
        expanded = name == "Reviewed Treasury borrowers comparison"
        rows = [home_depot_comparison_row(), *comparison(tuple(CASES))] if expanded else comparison()
        frame = pd.DataFrame(rows)
        st.dataframe(frame, hide_index=True)
        maturity_context = (
            "Verizon’s first maturity bucket is a larger share of its disclosed repayment schedule. "
            "The schedules differ in lease treatment and can cover different fiscal periods. Read each scope before comparing."
        )
        cash_context = (
            "Cash investment follows each case’s filing scope. A historical cash residual shows cash generation "
            "after investment. Debt service, refinancing proceeds and facility availability are evaluated in each borrower case."
        )
        st.write(maturity_context)
        st.caption(cash_context)
        rate_context = ""
        if expanded:
            rate_context = (
                "Home Depot’s modeled $54m annual interest change per 100 bp uses its disclosed post-swap "
                "floating principal. The issuer-reported sensitivity column is reserved for figures reported directly."
            )
            st.caption(rate_context)
        rate_rows = pd.DataFrame([
            {"Borrower": "Home Depot", "Post-hedge floating principal (USDm)": POST_SWAP_FLOATING_PRINCIPAL,
             "Post-hedge floating share (%)": None,
             "Exposure basis": "Disclosed floating principal after interest-rate swaps."},
            {"Borrower": "Verizon", "Post-hedge floating principal (USDm)": None,
             "Post-hedge floating share (%)": 21,
             "Exposure basis": "Approximate complement of the issuer’s 79% fixed share after designated swaps."},
            {"Borrower": "Walmart", "Post-hedge floating principal (USDm)": None,
             "Post-hedge floating share (%)": 27,
             "Exposure basis": "Issuer variable-rate exposure includes commercial paper and interest-rate swaps."},
        ]).set_index("Borrower")
        exposure = frame[["Borrower"]].join(rate_rows, on="Borrower")
        exposure["Exposure basis"] = exposure["Exposure basis"].fillna("No matching reviewed floating exposure.")
        rate_scope = (
            "The reviewed post-hedge principal and shares retain each issuer’s borrowing scope. "
            "A blank amount means the scope-matched exposure was unavailable. "
            "A sensitivity also depends on balance, duration and rate assumptions."
        )
        st.subheader(RATE_EXPOSURE_COMPARISON_TITLE)
        st.caption(rate_scope)
        st.dataframe(exposure, hide_index=True)
        export = frame.merge(exposure, on="Borrower", validate="one_to_one")
        st.download_button("Download Treasury comparison (CSV)", export.to_csv(index=False),
                           "treasury_comparison.csv", on_click="ignore")
        report = (
            f"# {name}\n\n## Reported debt and maturity concentration\n\n{maturity_context}\n\n"
            + table_md(frame.iloc[:, :6].round(2))
            + f"\n\n## Cash generation and investment\n\n{cash_context}\n\n"
            + table_md(frame.iloc[:, [0, 6, 7, 8]].round(2))
            + "\n\n## Reported financing evidence\n\n"
            + (rate_context + "\n\n" if rate_context else "")
            + table_md(frame.iloc[:, [0, 9, 10]].round(2).astype(object).fillna("Unavailable"))
            + f"\n\n## Post-hedge interest-rate exposure\n\n{rate_scope}\n\n"
            + table_md(exposure.astype(object).fillna("Unavailable"))
            + "\n\n## Borrowing scope and original filings\n\n"
            + "\n".join(f"- [{row['Borrower']} original filing]({row['Source']}). {row['Maturity scope']}" for row in rows)
        )
        download_treasury_report("Treasury comparison", report, "ATLAS_treasury_comparison",
                                 company=name, ticker="Treasury", date="See borrower reporting dates",
                                 source="Original annual filings")
        return
    case = CASES[name]
    frame = pd.DataFrame(evidence_rows(name))
    frame["Cumulative reported maturity (USDm)"] = frame["Reported maturity (USDm)"].cumsum()
    bridge = pd.DataFrame(case["bridge"], columns=["Carrying reconciliation item", "USDm"])
    st.subheader(f"{name} · {case['fiscal_label']} Treasury evidence")
    st.caption(case["scope"])
    maturity_share = 100 * case["maturities"][0] / frame["Reported maturity (USDm)"].sum()
    st.metric("First-year maturity share", f"{maturity_share:.2f}%")
    st.dataframe(bridge, hide_index=True)
    st.write(f"Reported carrying value ${case['carrying']:,}m. "
             f"Difference after reconciliation ${case['carrying'] - bridge['USDm'].sum():,}m.")
    st.bar_chart(frame.set_index("Period")["Reported maturity (USDm)"], y_label="USD millions")
    st.dataframe(frame, hide_index=True, column_config={"Source": st.column_config.LinkColumn()})
    st.caption("The cumulative column adds the disclosed repayments through each bucket within this issuer’s "
               "stated debt scope. Thereafter includes the rest of the disclosed schedule.")
    st.write(case["comment"])
    st.markdown(f"[{case['fiscal_label']} Form 10-K · {case['note']}]({case['url']})")
    st.download_button(HISTORICAL_MATURITY_DOWNLOAD.format(borrower=name), frame.to_csv(index=False),
                       f"{name}_maturities.csv", on_click="ignore")
    walmart_facility_section = ""
    if name == "Walmart":
        facilities = pd.DataFrame(
            [("Five-year", 5000, 0, "April 2030"), ("364-day", 10000, 0, "April 2026")],
            columns=["US credit facility", "Commitment (USDm)", "Drawn (USDm)", "Reported expiry"],
        )
        facility_scope = (
            "The January 31, 2026 snapshot reports $15.0bn committed and undrawn to support commercial paper. "
            "The $10.0bn facility had an April 2026 expiry at that date. Note 5 gives SOFR plus 45 basis points "
            "and commitment fees of 1.5 to 4.0 basis points. The terms and inputs needed to calculate "
            "secured-debt covenant headroom independently are unavailable in the reviewed filings."
        )
        walmart_facility_section = (
            f"\n\n## {WALMART_FACILITY_TITLE}\n\n{facility_scope}\n\n"
            + table_md(facilities)
        )
    historical_report = (
        f"# {name} Treasury evidence\n\n"
        f"## Debt carrying value\n\nReported carrying value is {case['carrying']:,} USDm. "
        f"The reconciliation residual is {case['carrying'] - bridge['USDm'].sum():,} USDm.\n\n"
        + table_md(bridge)
        + f"\n\n## Disclosed repayments\n\n{case['scope']} "
        f"The first maturity bucket represents {maturity_share:.2f}% of the disclosed schedule.\n\n"
        + table_md(frame.drop(columns="Source"))
        + f"\n\n{case['comment']}\n\n"
        f"[{case['fiscal_label']} original Form 10-K · {case['note']}]({case['url']})"
        + walmart_facility_section
    )
    download_treasury_report(f"{name} historical Treasury evidence", historical_report,
                             f"ATLAS_{name.replace(' ', '_')}_historical_treasury",
                             company=name, ticker=name, date=case["reporting_date"],
                             source="Reviewed annual filing")
    if name == "NVIDIA":
        summary = nvidia_note_summary()
        note_frame = pd.DataFrame(NVIDIA_NOTES, columns=["Calendar maturity year", "Fixed coupon (%)",
                                                        "Filed expected remaining term (years)", "Face principal (USDm)"])
        st.dataframe(note_frame, hide_index=True)
        st.metric("Weighted reported remaining term", f"{summary['Weighted reported remaining term (years)']:.2f} years")
        st.caption(f"Full-year face-coupon run rate is ${summary['Annual face-coupon run rate (USDm)']:,.2f}m. "
                   "The term average weights the issuer's rounded expected terms by face principal. Calendar maturity "
                   "years do not specify payment dates, and the run rate does not estimate maturity-year cash interest.")
        st.download_button("Download reviewed NVIDIA senior notes (CSV)", note_frame.assign(
            Source=case["url"]).to_csv(index=False), "ATLAS_NVDA_notes.csv")
        if not preview:
            with st.expander("Recheck NVIDIA Note 11 against SEC HTML"):
                key = "nvda_note_review"
                if st.button("Find dated outstanding notes"):
                    st.session_state.pop(key, None)
                    try:
                        st.session_state[key] = note_term_table_candidates(
                            get_filing_html(case["url"], sec_contact()), date(2026, 1, 25))
                    except (RequestException, ValueError):
                        st.warning("SEC filing retrieval failed. The reviewed historical notes remain available.")
                if key in st.session_state and not st.session_state[key]:
                    st.info("No supported dated Note 11 candidate was found.")
                for candidate in st.session_state.get(key, []):
                    table = candidate["Filing table"]
                    gap = candidate["Unexplained carrying difference (USDm)"]
                    st.write(f"Filing table {table}. Unexplained carrying difference ${gap:,}m.")
                    reviewed = pd.DataFrame(candidate["Notes"], columns=note_frame.columns)
                    st.dataframe(reviewed, hide_index=True)
                    if st.checkbox("I reviewed this table against the original filing", key=f"confirm_nvda_{table}"):
                        st.download_button("Download reviewed SEC candidates (CSV)", reviewed.assign(
                            Source=case["url"], Evidence="Session analyst review").to_csv(index=False),
                            "ATLAS_NVDA_live_candidate_notes.csv", key=f"export_nvda_{table}")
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
            if start is not None:
                report_values = fx.drop(columns="Source").round(4).assign(
                    **{"Assumed USD per unit": f"{start:.4f}"}
                ).T.reset_index().set_axis(["Measure", "Value"], axis=1)
                report = (
                    "# Verizon | Foreign currency issuance\n\n"
                    "## Filing evidence and selected FX assumptions\n\n"
                    f"[FY2025 Form 10-K · Notes 7 and 9]({case['url']})\n\n"
                    "The illustration uses gross original issue face before hedges. "
                    "It does not establish current outstanding face or net FX exposure.\n\n"
                    + table_md(report_values)
                )
                download_treasury_report("FX issuance report", report, "ATLAS_VZ_fx_issuance",
                                         company=name, ticker="VZ", date=case["reporting_date"], source="SEC Form 10-K")
        render_fx_guide()
    if name == "Walmart":
        with st.expander("Foreign currency debt and cash-flow hedges"):
            st.write(f"Walmart reported ${WALMART_CURRENCY_SWAP_NOTIONAL_USDM:,}m of fixed-for-fixed "
                     f"cross-currency swap notional and a ${abs(WALMART_CURRENCY_SWAP_FAIR_VALUE_USDM):,}m "
                     "derivative fair-value liability. Note 7 describes cash-flow hedges of certain "
                     "foreign debt principal and interest payments.")
            shocks = {currency: st.number_input(f"{currency} change against USD (%)", -99., 100., 0.)
                      for currency, _ in WALMART_FOREIGN_DEBT_USDM}
            translated = pd.DataFrame(translate_walmart_debt_proxy(shocks))
            st.dataframe(translated.round(2), hide_index=True)
            gross_change = translated["Gross change before hedging (USDm)"].sum()
            st.metric("Gross translating effect before hedges", f"${gross_change:,.2f}m")
            st.caption("A positive shock means one unit of foreign currency costs more USD. The proxy scales "
                       "reported USD carrying values and holds other valuation effects constant. "
                       "Swap notional is a separate reference amount. Net exposure, net cash flows and hedge valuation "
                       "require a matched instrument schedule and swap terms.")
            st.download_button("Download gross FX translation illustration (CSV)",
                               translated.assign(Source=case["url"]).to_csv(index=False), "ATLAS_WMT_FX.csv")
            report = (
                "# Walmart | Gross currency translation\n\n"
                "## Filing evidence and selected FX assumptions\n\n"
                f"[FY2026 Form 10-K · Notes 5 and 7]({case['url']})\n\n"
                f"Gross reporting-currency change before hedging: {gross_change:,.2f} USDm. "
                "Positive shocks increase the USD equivalent. Matched instrument and swap terms are "
                "required to measure net exposure or actual cash flows.\n\n"
                + table_md(translated.round(2))
            )
            download_treasury_report("gross FX translation report", report, "ATLAS_WMT_fx_translation",
                                     company=name, ticker="WMT", date=case["reporting_date"], source="SEC Form 10-K")
        render_fx_guide()
    with st.expander("Revolving facility covenant evidence"):
        if name == "Verizon":
            st.write("Verizon reports that its revolving facility has no financial maintenance covenant. "
                     "Other debt agreements have restrictive provisions. Review those agreements separately.")
        elif name == "NVIDIA":
            st.write("NVIDIA reports compliance with nonfinancial covenants under its outstanding notes at "
                     "25 January 2026. This instrument perimeter has no published financial test in Note 11.")
        elif name == "Walmart":
            st.write(facility_scope)
            st.dataframe(facilities, hide_index=True)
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
                    st.session_state[state_key] = (annual_maturity_candidates(html, case["first_year"]),
                                                   financing_table_candidates(html, int(case["reporting_date"][:4])))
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
                    keys = [bucket.lower() for bucket in maturity_buckets(case["first_year"])]
                    differences = [row[key] - amount for key, amount in zip(keys, case["maturities"], strict=True)]
                    st.dataframe(pd.DataFrame({"Bucket": keys, "Candidate less reviewed (USDm)": differences}),
                                 hide_index=True)
                    if st.checkbox("I confirmed the table against the linked source", key=f"treasury_confirm_{name}_{selected}"):
                        evidence = pd.DataFrame([{**row, "Source": case["url"], "Evidence": "Session analyst confirmed"}])
                        st.download_button("Download confirmed evidence (CSV)", evidence.to_csv(index=False),
                                           f"{name}_filing_evidence.csv", key=f"treasury_download_{name}")
                else:
                    st.info("No unambiguous six-bucket annual table was identified.")
    with st.expander(DEBT_INSTRUMENTS_GUIDE_TITLE):
        st.write("A bond or term loan commits the borrower to a repayment schedule. Commercial paper is "
                 "short-term borrowing that may need to be rolled over frequently. A revolving credit facility "
                 "provides access to funds up to its limit if the borrower can meet its draw conditions. "
                 "For example, if $300m of commercial paper already relies on a $500m facility as a backstop, "
                 "$200m remains before any other limits or draws. Counting the full $500m as separate funding "
                 "would count the same support twice.")
        st.write("Divide the first-year maturity bucket by the total disclosed schedule. "
                 "For example, $2bn due next year out of $20bn is 10%. "
                 "The measure indicates how much repayment is concentrated near term. "
                 "Cash availability and committed financing determine how easily that amount can be funded.")
    with st.expander("Understand the Metrics · Refinancing, fees and accessible cash"):
        st.write("Refinancing replaces an obligation coming due with new borrowing. For example, issuing "
                 "$100m at a 6% coupon creates $6m of annual interest. If it is outstanding for half the "
                 "first year, the model charges $3m of transition interest. A 1% upfront fee uses another "
                 "$1m of cash, leaving $96m of the $100m available after those two costs.")
        st.write("Annual coverage divides cash available for debt service by the modeled debt payments. "
                 "The funding bridge also includes opening usable cash, net issuance and accessible facilities. "
                 "A company can have coverage below 1× and still meet payments if it has cash or can borrow. "
                 "A full-year bridge can miss a shortfall before cash arrives, and an assumed facility draw "
                 "depends on actual availability and lender terms.")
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

                selected = st.selectbox(
                    "Scenario for cash bridge and reverse tests", range(len(rows)),
                    format_func=lambda i: " · ".join(filter(None, (
                        rows[i].get("Operating method"), rows[i]["Replacement assumption"]))))
                chosen = rows[selected]
                coverage = chosen["Coverage proxy (×)"]
                shortfall = chosen["Unmet funding (USDm)"]
                coverage_text = (
                    f"Cash available for debt service covers {coverage:.2f}× modeled annual debt service."
                    if coverage is not None else "This scenario has no positive modeled annual debt service."
                )
                funding_text = (
                    f"The annual bridge leaves ${shortfall:,.2f}m of payments unfunded."
                    if shortfall > 0 else "The annual bridge covers modeled payments under the selected funding assumptions."
                )
                interpretation = (
                    f"{coverage_text} {funding_text} The selected scenario includes "
                    f"${chosen['One-time financing fee (USDm)']:,.2f}m in upfront fees and "
                    f"${chosen['Replacement interest in transition (USDm)']:,.2f}m in first-year interest on replacement debt. "
                    "An annual result leaves the timing of cash and facility draw availability to separate review."
                )
                st.subheader(SELECTED_FUNDING_INTERPRETATION_TITLE)
                st.write(interpretation)
                waterfall = pd.DataFrame(annual_funding_waterfall(chosen))
                st.dataframe(waterfall.round(3), hide_index=True)
                st.caption("Running balances explain the arithmetic within the fiscal year. This is not "
                           "a dated intra-year cash forecast. The final negative balance equals modeled unmet funding.")
                st.download_button("Download selected cash bridge (CSV)", waterfall.to_csv(index=False),
                                   f"{name}_cash_bridge.csv")
                reverse_section = ""
                if st.checkbox("Run reverse tests on a displayed scenario", key=f"treasury_reverse_{name}"):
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

                    reverse_section = (
                        f"\n\n## Reverse stress tests\n\nCoverage target {target:.2f}×. "
                        f"Maximum tested coupon {upper:.2f}%. "
                        "A passing boundary is conditional on financing availability.\n\n"
                        + table_md(reverse[["Constraint", "Passing boundary or endpoint", "status"]].round(4))
                    )
                assumptions = {f"{label} (USDm)": inputs[key] for key, label in labels.items()}
                assumptions.update({"Replacement coupon (%)": coupon, "Upfront fee (%)": fee,
                                    "Transition year fraction outstanding": fraction,
                                    "Replacement term (years)": term,
                                    "Equal principal repayments after transition": "Yes" if amortize else "No"})
                if operating_model:
                    assumptions.update({"Historical net cash interest (USDm)": historical_interest,
                                        "Revenue change (%)": growth, "Additional margin change (pp)": margin,
                                        "Fixed cost share (%)": fixed, "EBITDA change realized in cash (%)": realization})
                summary_columns = [column for column in (
                    "Operating method", "Replacement assumption", "Projected EBITDA (USDm)",
                    "Cash available for debt service (USDm)", "Coverage proxy (×)", "Unmet funding (USDm)",
                ) if column in results]
                report = (
                    f"# {name} | Treasury funding analysis\n\n"
                    f"## Filing and debt scope\n\nFiling as of {case['reporting_date']}. {case['scope']}\n\n"
                    f"[Original Form 10-K · {case['note']}]({case['url']})\n\n"
                    "## Analyst assumptions\n\n"
                    + table_md(pd.DataFrame(assumptions.items(), columns=["Assumption", "Value"]))
                    + "\n\n## Annual funding scenarios\n\n"
                    + table_md(results[summary_columns].round(3))
                    + f"\n\n## Financial interpretation\n\n{interpretation}"
                    + f"\n\n## Selected cash bridge\n\n{chosen.get('Operating method', 'Direct cash inputs')} · "
                    f"{chosen['Replacement assumption']} replacement. "
                    "This annual bridge does not establish when liquidity is available during the year. "
                    "It excludes interest on facility draws.\n\n"
                    + table_md(waterfall.round(3))
                    + reverse_section
                )
                filename = f"ATLAS_{name.replace(' ', '_')}_treasury_funding"
                download_treasury_report("Treasury funding report", report, filename, company=name,
                                         ticker=name, date=case["reporting_date"],
                                         source="SEC filing and analyst assumptions")
