"""Source-linked historical bank case and earnings-only sensitivity."""
from pathlib import Path

import pandas as pd
import streamlit as st

from bank_risk_evidence import (
    JPM, JPM_FACTS, PEERS, USB_CET1_REQUIREMENT_SOURCE, bank_peer_capital_rows, bank_peer_deposit_cost_rows, bank_peer_deposit_rows, bank_peer_wholesale_funding_rows, bank_peer_liquidity_rows, bank_peer_long_term_debt_cost_rows, bank_peer_short_term_cost_rows, bank_peer_nsfr_rows, bank_peer_loan_loss_rows, bank_peer_loan_mix_rows, bank_peer_operating_rows, bank_peer_problem_loan_rows, bank_peer_return_rows, conditional_cet1, conditional_deposit_runoff, deposit_cost_sensitivity,
)
from report_pdf import build_research_pdf

REGULATORY_LIQUIDITY_GUIDE_TITLE = "Understand the Metrics · Regulatory liquidity"
BANK_EARNINGS_STRESS_GUIDE = "Understand the Metrics · Bank earnings stress"
QUARTERLY_EARNINGS_CSV_LABEL = "Download conditional quarterly earnings (CSV)"
REPORT_END = "2026-09-30"
FILING_DATE = "2026-10-13"
READY_METRICS = ("Managed net revenue", "Net interest income", "Noninterest revenue", "Noninterest expense",
                 "Provision for credit losses", "Net charge-offs", "Net income", "Average loan growth (%)",
                 "Average deposit growth (%)", "Estimated standardized CET1 ratio (%)")


def jpm_case(cutoff):
    table = pd.read_csv(Path(__file__).with_name("verified_financials.csv"),
                        dtype={"End": str, "Filed": str})
    rows = table.loc[(table["CIK"] == 19617) & (table["Filed"] == FILING_DATE)
                     & (table["Filed"] <= cutoff) & table["Metric"].isin(READY_METRICS)].copy()
    if rows.empty:
        raise ValueError("The selected cutoff precedes the reviewed JPMorgan disclosure.")
    rows["Value"] = rows["Value"].where(rows["Unit"] != "USD", rows["Value"] / 1e6)
    rows.loc[rows["Unit"] == "USD", "Unit"] = "USDm"
    data = rows.pivot(index="Metric", columns="End", values="Value")
    for period in data.columns:
        revenue = data.loc["Managed net revenue", period]
        expense = data.loc["Noninterest expense", period]
        data.loc["Managed efficiency ratio (calculated, %)", period] = expense / revenue * 100
        data.loc["Managed pre-provision earnings proxy (USDm)", period] = revenue - expense
    return data, rows


def earnings_sensitivity(managed_revenue, expense, provision, nii, *, nii_decline, other_income_loss,
                         funding_cost, extra_provision, other_cost):
    """All monetary amounts are quarterly USDm. Funding shock is separate from NII shock."""
    stressed_nii = nii * (1 - nii_decline / 100) - funding_cost
    revenue = managed_revenue - nii * nii_decline / 100 - funding_cost - other_income_loss
    pre_provision = revenue - expense - other_cost
    return {"Net interest income (USDm)": stressed_nii, "Managed net revenue (USDm)": revenue,
            "Pre-provision earnings proxy (USDm)": pre_provision,
            "Earnings proxy after provisions (USDm)": pre_provision - provision - extra_provision}


def funding_report_tables(peer_funding):
    sources = ["Holding company", "Reporting date", "SEC filing"]
    liabilities = ["Reported long-term debt (USDm)", "Reported short-term borrowings (USDm)",
                   "Separate securities financing line (USDm)"]
    return peer_funding.drop(columns=liabilities), peer_funding[[*sources[:2], *liabilities, sources[2]]]


WORKED_EXAMPLES_EDITION = 1


def render_bank_risk(table_md, *, preview=False):
    st.subheader("Bank Risk Intelligence · JPMorgan Chase & Co.")
    st.caption("Consolidated bank holding company · Q3 2026 earnings exhibit filed 13 October 2026 · unaudited")
    data, sources = jpm_case(FILING_DATE)
    historical = data.rename_axis("Measure").reset_index()
    st.dataframe(historical.round(2), hide_index=True)
    st.write("The managed efficiency ratio rose because noninterest expense grew faster than managed revenue. "
             "Pre-provision earnings still rose in dollars, and lower provisions supported reported earnings. "
             "Loan and deposit growth help frame funding demand. Growth rates alone cannot establish the deposit mix or liquidity.")
    st.info("The earnings exhibit contains a preliminary 13.9% CET1 estimate. The later 10-Q reports 14.0%. "
            "Both refer to the holding company. The bank subsidiary's LCR is identified separately.")
    evidence = pd.DataFrame(JPM_FACTS, columns=["Area", "Reported measure", "Value", "Unit", "Filing section"])
    evidence["SEC filing"] = JPM
    derived = pd.DataFrame([
        ("Loan-to-deposit ratio", 1584641 / 2780793 * 100),
        ("Noninterest-bearing share of deposits", (636070 + 39945) / 2780793 * 100),
        ("Standardized CET1 headroom vs filed requirement (pp)", 14.0 - 11.5),
    ], columns=["Calculated measure", "Value"]).round(2)
    cols = {"SEC filing": st.column_config.LinkColumn("Form 10-Q")}
    with st.expander("Asset quality, funding and regulatory capital", expanded=True):
        st.dataframe(evidence, hide_index=True, column_config=cols)
        st.dataframe(derived, hide_index=True)
        st.write("Card balances make up a minority of retained loans but account for a majority of the retained-loan allowance. "
                 "The allowance is a balance-sheet estimate. Provisions add to it, charge-offs consume it, and other movements may affect it. "
                 "The filed LCR uses regulatory outflows and eligible liquid assets at the indicated entity.")
        st.caption("Review transferability and borrowing haircuts before treating liquid assets as available cash.")
    peer = pd.DataFrame(PEERS, columns=["Holding company", "Standardized CET1 (%)", "Filed CET1 requirement (%)", "SEC filing"])
    peer["Headroom vs filed requirement (pp)"] = (
        peer["Standardized CET1 (%)"] - peer["Filed CET1 requirement (%)"]
    ).round(2)
    usb_requirement = f"[U.S. Bancorp filed capital requirement]({USB_CET1_REQUIREMENT_SOURCE})"
    peer["Supplementary requirement source"] = [
        USB_CET1_REQUIREMENT_SOURCE if company == "U.S. Bancorp" else ""
        for company in peer["Holding company"]
    ]

    peer["Difference to filed requirement (pp)"] = (peer.iloc[:, 1] - peer.iloc[:, 2]).round(2)
    with st.expander("Bank peer comparison · 30 September 2026", expanded=True):
        st.dataframe(peer, hide_index=True, column_config=cols)
        st.caption("Common date and standardized approach. Issuer-specific requirements and risk weights differ. Missing requirements are withheld.")
    peer_operating = peer_loan_loss = None
    with st.expander("Bank peer earnings and deposits · Q3 2026"):
        peer_operating = pd.DataFrame(bank_peer_operating_rows())
        st.dataframe(peer_operating.round(2), hide_index=True, column_config=cols)
        st.caption("Consolidated holding-company GAAP income statements and quarter-end deposits. "
                   "The expense proxy divides reported operating expense by net interest and noninterest revenue. "
                   "Citi credit provisions exclude policyholder benefits and claims. "
                   "Business mix and one-time items affect comparability.")
        st.download_button("Download bank peer earnings and deposits (CSV)", peer_operating.to_csv(index=False),
                           "ATLAS_bank_peer_operations.csv", "text/csv")
    with st.expander("Bank peer funded loan losses · Q3 2026"):
        peer_loan_loss = pd.DataFrame(bank_peer_loan_loss_rows())
        st.dataframe(peer_loan_loss.round(2), hide_index=True, column_config=cols)
        st.caption("Funded loan allowances exclude unfunded commitments and securities reserves. "
                   "Net charge-offs are realized quarterly write-offs less recoveries. "
                   "Loan bases, portfolio mix and reported precision differ across issuers.")
        st.download_button("Download peer loan-loss evidence (CSV)", peer_loan_loss.to_csv(index=False),
                           "ATLAS_bank_peer_loan_losses.csv", "text/csv")
    problem_loans = pd.DataFrame(bank_peer_problem_loan_rows())
    with st.expander("Bank peer nonaccrual and nonperforming loans · 30 September 2026"):
        st.dataframe(problem_loans, hide_index=True, column_config=cols)
        st.caption("Nonaccrual generally means a bank stops booking interest as it becomes due. "
                   "The lenders use different rules for reporting problem loans. Portfolio size, "
                   "loan mix and fair-value treatment matter when comparing these balances.")
        st.download_button("Download bank peer problem loans (CSV)", problem_loans.to_csv(index=False),
                           "ATLAS_bank_peer_problem_loans.csv", "text/csv")
    peer_deposits = None
    with st.expander("Bank peer deposit mix · 30 September 2026"):
        peer_deposits = pd.DataFrame(bank_peer_deposit_rows())
        st.dataframe(peer_deposits.round(2), hide_index=True, column_config=cols)
        st.caption("Period-end holding-company balances. A larger noninterest-bearing share can reduce direct "
                   "interest cost, but the table does not measure deposit stability, fees or rate sensitivity. "
                   "Mix is measured using reported deposit liabilities and excludes borrowings.")
        st.download_button("Download bank peer deposit mix (CSV)", peer_deposits.to_csv(index=False),
                           "ATLAS_bank_peer_deposit_mix.csv", "text/csv")
    loan_mix = pd.DataFrame(bank_peer_loan_mix_rows())
    with st.expander("Bank peer loan portfolio mix · 30 September 2026"):
        st.dataframe(loan_mix.round(2), hide_index=True, column_config=cols)
        st.caption("Consumer or retail share divides the issuer’s portfolio subtotal by its loans before credit allowance. "
                   "Read each issuer’s scope. The other balance includes different types of commercial, corporate or "
                   "wholesale exposure. This view does not establish a uniform C&I or commercial real estate comparison.")
        st.download_button("Download bank peer loan mix (CSV)", loan_mix.to_csv(index=False),
                           "ATLAS_bank_peer_loan_mix.csv", "text/csv", on_click="ignore")
    short_term_cost = pd.DataFrame(bank_peer_short_term_cost_rows())
    short_term_scope = (
        "Each rate applies to the listed line in that bank’s quarterly average-balance schedule. "
        "Some lines include securities financing or other interest-bearing liabilities. "
        "Differences in those balances and in netting conventions prevent a uniform cost ranking."
    )
    with st.expander("Bank reported short-term funding costs · Q3 2026"):
        st.caption(short_term_scope)
        st.dataframe(short_term_cost, hide_index=True, column_config=cols)
        st.download_button("Download reported short-term funding costs (CSV)", short_term_cost.to_csv(index=False),
                           "ATLAS_bank_short_term_funding_costs.csv", "text/csv", on_click="ignore")
    debt_cost = pd.DataFrame(bank_peer_long_term_debt_cost_rows())
    debt_cost_scope = (
        "The reported annualized rate describes interest on the issuer’s average long-term debt for the quarter. "
        "The mix of maturities, hedges and excluded liabilities differs. The rate measures historical borrowing "
        "cost for this line and cannot price a new issue or represent total wholesale funding."
    )
    with st.expander("Bank peer long-term debt costs · Q3 2026"):
        st.caption(debt_cost_scope)
        st.dataframe(debt_cost, hide_index=True, column_config=cols)
        st.download_button("Download bank peer long-term debt costs (CSV)", debt_cost.to_csv(index=False),
                           "ATLAS_bank_peer_long_term_debt_costs.csv", "text/csv", on_click="ignore")
    peer_returns = pd.DataFrame(bank_peer_return_rows())
    with st.expander("Bank peer reported margins and returns · Q3 2026"):
        st.dataframe(peer_returns, hide_index=True, column_config=cols)
        st.caption("Issuer-reported quarterly profitability measures. Net interest margin and yield "
                   "retain their stated managed or taxable-equivalent basis. ROTCE is a non-GAAP measure "
                   "whose equity and earnings adjustments can differ across banks.")
        st.download_button("Download bank peer margins and returns (CSV)", peer_returns.to_csv(index=False),
                           "ATLAS_bank_peer_returns.csv", "text/csv")
    peer_capital = pd.DataFrame(bank_peer_capital_rows())
    with st.expander("Bank peer regulatory capital · 30 September 2026"):
        st.dataframe(peer_capital, hide_index=True, column_config=cols)
        st.caption("CET1 capital measures the highest-quality regulatory capital. Risk-weighted assets "
                   "adjust exposures for risk. The table uses the standardized approach for all five "
                   "holding companies. Binding regulatory constraints can use a different approach. "
                   "Bank of America reports risk-weighted assets to the nearest billion dollars.")
        st.download_button("Download bank peer regulatory capital (CSV)", peer_capital.to_csv(index=False),
                           "ATLAS_bank_peer_capital.csv", "text/csv")
    deposit_cost = pd.DataFrame(bank_peer_deposit_cost_rows())
    with st.expander("Bank peer interest-bearing deposit costs · Q3 2026"):
        st.dataframe(deposit_cost, hide_index=True, column_config=cols)
        st.caption("The annualized rate uses interest-bearing deposits only. Total deposit funding cost "
                   "also depends on the share of deposits that pay no interest. Product mix and geography "
                   "can explain differences across banks.")
        st.download_button("Download bank peer deposit costs (CSV)", deposit_cost.to_csv(index=False),
                           "ATLAS_bank_peer_deposit_costs.csv", "text/csv")
    peer_funding = pd.DataFrame(bank_peer_wholesale_funding_rows())
    with st.expander("Bank peer balance-sheet funding · 30 September 2026"):
        st.dataframe(peer_funding, hide_index=True, column_config=cols)
        st.caption("Loans divided by deposits shows how large the loan book is relative to deposit funding. "
                   "Compare it alongside short-term borrowings and long-term debt. Securities financing uses "
                   "the issuer’s separate balance-sheet line where shown and can include federal funds purchased. "
                   "A blank indicates no separate "
                   "line in this comparison. Avoid summing wholesale funding across different perimeters. "
                   "Investment scope varies by bank and reported securities "
                   "can include assets unavailable for immediate sale.")
        st.download_button("Download bank peer balance-sheet funding (CSV)",
                           peer_funding.to_csv(index=False), "ATLAS_bank_peer_funding.csv", "text/csv")
    nsfr = pd.DataFrame(bank_peer_nsfr_rows())
    nsfr_scope = (
        "June holding-company disclosures are presented separately from September compliance statements. "
        "NSFR measures stable funding available against stable funding required over one year. The reported "
        "quarterly ratio may differ from dividing the displayed average balances, especially when the issuer "
        "averages daily ratios. A matching U.S. Bancorp numerical disclosure has yet to be verified."
    )
    with st.expander("Reported bank net stable funding ratios · June 2026"):
        st.caption(nsfr_scope)
        st.dataframe(nsfr, hide_index=True,
                     column_config={"Regulatory disclosure": st.column_config.LinkColumn("Original disclosure")})
        st.download_button("Download reviewed NSFR comparison (CSV)", nsfr.to_csv(index=False),
                           "ATLAS_bank_peer_nsfr.csv", "text/csv", on_click="ignore")
    peer_liquidity = pd.DataFrame(bank_peer_liquidity_rows())
    with st.expander("Bank peer regulatory liquidity · Q3 2026"):
        st.dataframe(peer_liquidity, hide_index=True, column_config=cols)
        st.caption("The liquidity coverage ratio (LCR) compares eligible liquid assets with "
                   "regulatory net outflows over 30 days. These figures are quarterly averages "
                   "for holding companies. The net stable funding ratio (NSFR) covers one year. "
                   "The reviewed quarterly filings describe compliance. A numerical NSFR "
                   "and its buffer require a separate matched-period disclosure.")
        st.download_button("Download bank peer regulatory liquidity (CSV)",
                           peer_liquidity.to_csv(index=False), "ATLAS_bank_peer_liquidity.csv", "text/csv")
    capital_assumptions = ""
    if not preview:
        with st.expander("Conditional capital and liquidity sensitivity"):
            earnings = st.number_input("Incremental after-tax earnings before distributions (USDm)", value=0.0)
            distribution = st.number_input("Incremental distributions (USDm)", min_value=0.0)
            adjustment = st.number_input("Net regulatory capital adjustments (USDm)", value=0.0)
            rwa_change = st.number_input("Change in standardized RWA (USDm)", value=0.0)
            buffer = st.number_input("Analyst-verified accessible liquidity (USDm)", min_value=0., value=None)
            asset_value = st.number_input("Additional assets available for monetisation (USDm)",
                                          min_value=0., value=0.)
            haircut = st.slider("Assumed asset monetisation haircut (%)", 0, 100, 0)
            runoff_pct = st.slider("Assumed deposit runoff (%)", 0, 100, 5)
            try:
                capital, rwa, ratio = conditional_cet1(earnings, distribution, adjustment, rwa_change)
            except ValueError as exc:
                st.warning(str(exc))
            else:
                st.metric("Conditional standardized CET1 ratio", f"{ratio:.2f}%")
                capital_assumptions = (f"Conditional CET1 {ratio:.2f}% · capital {capital:,.2f} USDm · RWA {rwa:,.2f} USDm. "
                                       f"After-tax earnings {earnings:,.2f}, distributions {distribution:,.2f}, "
                                       f"regulatory adjustments {adjustment:,.2f}, change in RWA {rwa_change:,.2f} USDm.")
                st.caption("Enter after-tax earnings independently from the pre-tax sensitivity. No supervisory stress results are inferred.")
            if buffer is not None:
                balances = {measure: value for area, measure, value, _, _ in JPM_FACTS if area == "Funding"}
                outcome = conditional_deposit_runoff(balances["Deposits"], runoff_pct, buffer, asset_value, haircut)
                st.dataframe(pd.DataFrame(outcome.items(), columns=["Liquidity bridge", "USDm"]).round(2),
                             hide_index=True)
                capital_assumptions += (f" Deposit runoff assumption {runoff_pct}%. Additional assets "
                                        f"{asset_value:,.2f} USDm with a {haircut}% haircut. "
                                        + " ".join(f"{name} {value:,.2f}." for name, value in outcome.items()))
            else:
                st.caption("Enter accessible liquidity, or enter zero to model asset proceeds alone.")
            st.caption("Exclude the additional assets from accessible liquidity to avoid double counting. "
                       "Use unencumbered, transferable assets only. This single-period bridge excludes "
                       "other cash flows and regulatory weights. Regulatory LCR and NSFR require separate models.")
    funding_assumptions = ""
    modeled_cost = None
    if not preview:
        with st.expander("Conditional quarterly deposit funding cost"):
            use_model = st.checkbox("Use deposit funding model in earnings sensitivity")
            share = st.number_input("Share of existing interest-bearing deposits repriced (%)", 0., 100., 25.)
            shock = st.number_input("Rate increase on repriced balances (bp)", 0., 1000., 50.)
            migration = st.number_input("Noninterest-bearing deposits migrating (%)", 0., 100., 5.)
            migrated_rate = st.number_input("Rate paid on migrated deposits (%)", 0., 100., 3.)
            balances = {measure: value for area, measure, value, _, _ in JPM_FACTS if area == "Funding"}
            bearing = balances["Interest-bearing deposits, U.S."] + balances["Interest-bearing deposits, non-U.S."]
            nonbearing = balances["Noninterest-bearing deposits, U.S."] + balances["Noninterest-bearing deposits, non-U.S."]
            funding_values = deposit_cost_sensitivity(bearing, nonbearing, share, shock, migration, migrated_rate, .25)
            funding_table = pd.DataFrame(funding_values.items(), columns=["Measure", "Value"])
            st.dataframe(funding_table.round(2), hide_index=True)
            st.caption("Assumes disclosed period-end cohorts remain constant for one quarter. "
                       "Migration changes mix while holding total deposits steady. "
                       "The cost excludes runoff, asset yield changes and capital effects.")
            if use_model:
                modeled_cost = funding_values["Total incremental funding cost (USDm)"]
            funding_assumptions = (f"Repriced share {share:.2f}%, cost increase {shock:.2f} bp, "
                                   f"migration {migration:.2f}% at {migrated_rate:.2f}%. "
                                   f"Quarterly cost {'applied' if use_model else 'shown separately'}.\n\n"
                                   + table_md(funding_table.round(2)))
    with st.expander("Conditional quarterly earnings sensitivity"):
        decline = st.slider("NII decline before separate funding-cost shock (%)", 0, 100, 10)
        labels = ("Other income reduction", "Additional funding cost", "Additional provision", "Additional noninterest expense")
        adjustments = [modeled_cost if label == "Additional funding cost" and modeled_cost is not None else
                       st.number_input(f"{label} (USDm)", min_value=0.0, value=0.0) for label in labels]
        row = data[REPORT_END]
        result = earnings_sensitivity(row["Managed net revenue"], row["Noninterest expense"],
                                      row["Provision for credit losses"], row["Net interest income"],
                                      nii_decline=decline, other_income_loss=adjustments[0], funding_cost=adjustments[1],
                                      extra_provision=adjustments[2], other_cost=adjustments[3])
        sensitivity = pd.DataFrame(result.items(), columns=["Measure", "Modeled quarterly value (USDm)"])
        st.dataframe(sensitivity.round(2), hide_index=True)
        baseline = row["Managed net revenue"] - row["Noninterest expense"] - row["Provision for credit losses"]
        stressed = result["Earnings proxy after provisions (USDm)"]
        earnings_interpretation = (
            f"The selected shocks reduce the quarterly earnings proxy after credit provisions by "
            f"${baseline - stressed:,.2f}m, from ${baseline:,.2f}m to ${stressed:,.2f}m. "
            f"The {decline}% decline in net interest income accounts for "
            f"${row['Net interest income'] * decline / 100:,.2f}m of that reduction. "
            f"The separate funding-cost input contributes ${adjustments[1]:,.2f}m. "
            "The result shows how much quarterly earnings could change before taxes under these assumptions."
        )
        st.write(earnings_interpretation)
        earnings_export = sensitivity.assign(**{
            "Reporting date": REPORT_END,
            "NII decline before separate funding cost (%)": decline,
            **{f"{label} (USDm)": value for label, value in zip(labels, adjustments, strict=True)},
            "Deposit funding model applied": modeled_cost is not None,
            "SEC earnings exhibit": sources["Filing URL"].iat[0],
        })
        st.download_button(QUARTERLY_EARNINGS_CSV_LABEL,
                           earnings_export.to_csv(index=False), "ATLAS_JPM_conditional_earnings.csv",
                           "text/csv", on_click="ignore")
        st.caption("The NII shock excludes the separately entered funding cost. Changes in taxes, capital and liquidity are outside this earnings sensitivity.")
    with st.expander("Understand the Metrics · Bank earnings, loss and funding"):
        st.write("Net interest income is interest earned less interest paid. Growth can come from volumes, yields or funding costs. "
                 "Provisions are accounting estimates of credit losses, while net charge-offs reflect loans written off after recoveries. "
                 "CET1 compares qualifying regulatory capital with risk-weighted assets. The reported ratio alone cannot tell you how a funding shock affects capital.")
        st.write("For example, $5m of interest earned and $2m paid produces $3m of net interest income. "
                 "$4m of write-offs less $1m of recoveries produces $3m of net charge-offs. "
                 "If $100m of deposits reprices 1 percentage point higher for a quarter, the added "
                 "interest cost is about $0.25m using a quarter-year convention and an unchanged balance.")
        st.write("A bank with $12m of qualifying CET1 capital and $100m of risk-weighted assets has a "
                 "12% CET1 ratio. A funding shock can affect earnings, asset values and the size of the balance "
                 "sheet. Recalculating regulatory capital requires assumptions for those effects and for "
                 "what qualifies as capital under the applicable rules.")
    with st.expander(BANK_EARNINGS_STRESS_GUIDE):
        st.write("Start with revenue less operating expenses and credit provisions. "
                 "For example, if net interest income is $100m, a 10% reduction removes $10m. "
                 "An additional $5m provision brings the combined earnings reduction to $15m. "
                 "Apply a separate deposit-cost shock only if it is outside the assumed decline in net interest income. "
                 "The scenario holds other inputs fixed, so it cannot estimate how customers or managers would respond.")
    with st.expander(REGULATORY_LIQUIDITY_GUIDE_TITLE):
        st.write("The liquidity coverage ratio checks whether eligible liquid assets can cover modeled net "
                 "cash outflows over 30 days. If a bank has $120m of eligible liquid assets after regulatory "
                 "adjustments and $100m of modeled outflows net of eligible inflows, its LCR is 120%. "
                 "The assets and outflows in that calculation follow regulatory definitions.")
        st.write("The net stable funding ratio looks one year ahead. It applies regulatory weights to funding "
                 "sources and to the assets and commitments they support. With $110m of available stable funding "
                 "and $100m required, NSFR is 110%. A bank can improve its 30-day position by selling assets while "
                 "its one-year funding mix remains dependent on short-term borrowing.")
        st.write("The local deposit runoff bridge asks how much cash an analyst-defined outflow would use. "
                 "To recalculate the regulatory ratios, an analyst also needs eligible asset classifications, "
                 "funding maturities, regulatory weights and offsetting cash flows.")
    url = sources["Filing URL"].iat[0]
    funding_overview, wholesale_funding = funding_report_tables(peer_funding)
    report = ("# ATLAS bank earnings and risk analysis\n\nJPMorgan Chase & Co. consolidated holding company · "
              "Q3 2026 unaudited earnings exhibit.\n\n" + table_md(historical.round(2))
              + f"\n\n## Earnings sensitivity\n\nNII reduction {decline}%. Other income, funding, provision and noninterest expense shocks "
              + ", ".join(f"{label} {value:,.2f} USDm" for label, value in zip(labels, adjustments))
              + ".\n\n" + earnings_interpretation + "\n\n" + table_md(sensitivity.round(2))
              + "\n\n## 10-Q funding, asset quality and capital\n\n" + table_md(evidence)
              + "\n\n" + table_md(derived) + "\n\n## Standardized CET1 peer comparison\n\n" + table_md(peer.drop(columns="Supplementary requirement source"))
              + "\n\n" + usb_requirement
              + ("\n\n## Holding-company peer earnings and deposits · Q3 2026\n\n"
                 "GAAP basis. Citi credit provision excludes policyholder benefits and claims.\n\n"
                 + table_md(peer_operating.round(2)) if peer_operating is not None else "")
              + ("\n\n## Funded loan allowance and quarterly net charge-offs\n\n"
                 "Funded loan allowance excludes unfunded commitments and securities.\n\n"
                 + table_md(peer_loan_loss.round(2)) if peer_loan_loss is not None else "")
              + ("\n\n## Period-end peer deposit mix\n\n" + table_md(peer_deposits.round(2))
                 if peer_deposits is not None else "")
              + "\n\n## Consumer and retail loan mix\n\n"
              "Holding-company balances before credit allowances. Portfolio classifications differ across issuers.\n\n"
              + table_md(loan_mix.iloc[:, [0, 2, 3, 4, 5]].round(2))
              + "\n\n## Reported short-term funding cost evidence\n\n" + short_term_scope
              + "\n\n" + table_md(short_term_cost.iloc[:, :5])
              + "\n\n" + "\n".join(
                  f"- {row['Holding company']} · {row['Issuer line']}. {row['Funding scope']}"
                  for _, row in short_term_cost.iterrows()
              )
              + "\n\n## Reported long-term debt costs\n\n" + debt_cost_scope
              + "\n\n" + table_md(debt_cost.iloc[:, :5])
              + "\n\n## Issuer-reported margins and returns\n\n" + table_md(peer_returns)
              + "\n\n## Standardized regulatory capital\n\n" + table_md(peer_capital)
              + "\n\n## Nonaccrual and nonperforming loan balances\n\n" + table_md(problem_loans)
              + "\n\n## Reported regulatory liquidity\n\n" + table_md(peer_liquidity)
              + "\n\n## Reported net stable funding ratios · June 2026\n\n" + nsfr_scope
              + "\n\n" + table_md(nsfr.iloc[:, :5])
              + "\n\n" + "\n".join(
                  f"- [{row['Holding company']} regulatory disclosure]({row['Regulatory disclosure']})"
                  for _, row in nsfr.iterrows()
              )
              + "\n\n## Balance-sheet funding comparison\n\n" + table_md(funding_overview)
              + "\n\n## Reported wholesale funding\n\n"
              "Securities financing uses each issuer’s separate balance-sheet line and can include "
              "federal funds purchased. Unavailable indicates no separate comparison line.\n\n"
              + table_md(wholesale_funding)
              + "\n\n## Interest-bearing deposit costs\n\n" + table_md(deposit_cost)
              + ("\n\n## Conditional deposit funding cost\n\n" + funding_assumptions if funding_assumptions else "")
              + ("\n\n## Conditional capital and runoff\n\n" + capital_assumptions if capital_assumptions else "")
              + f"\n\n[SEC earnings exhibit]({url}) · [SEC Form 10-Q]({JPM})")
    st.markdown(f"[JPMorgan Q3 2026 SEC earnings exhibit]({url})")
    st.download_button("Bank risk report (Markdown)", report, "ATLAS_JPM_bank_risk.md", "text/markdown")
    st.download_button("Bank balance sheet and capital evidence (CSV)", evidence.to_csv(index=False), "ATLAS_JPM_bank_evidence.csv", "text/csv")
    st.markdown(usb_requirement)
    st.download_button("Bank standardized capital comparison (CSV)", peer.to_csv(index=False), "ATLAS_bank_capital_peers.csv", "text/csv")
    st.download_button("Bank risk metrics (CSV)", historical.to_csv(index=False), "ATLAS_JPM_bank_metrics.csv", "text/csv")
    try:
        pdf = build_research_pdf(report, company="JPMorgan Chase & Co.", ticker="JPM", source="SEC Q3 2026 earnings exhibit",
                                 latest_session=REPORT_END, report_title="Bank Earnings and Risk Analysis")
    except ImportError:
        return
    st.download_button("Bank risk report (PDF)", pdf, "ATLAS_JPM_bank_risk.pdf", "application/pdf")
