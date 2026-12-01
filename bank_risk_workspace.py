"""Source-linked historical bank case and earnings-only sensitivity."""
from pathlib import Path

import pandas as pd
import streamlit as st

from report_pdf import build_research_pdf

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


def render_bank_risk(table_md):
    st.subheader("Bank Risk Intelligence · JPMorgan Chase & Co.")
    st.caption("Consolidated bank holding company · Q3 2026 earnings exhibit filed 13 October 2026 · unaudited")
    data, sources = jpm_case(FILING_DATE)
    historical = data.rename_axis("Measure").reset_index()
    st.dataframe(historical.round(2), hide_index=True)
    st.write("The managed efficiency ratio rose because noninterest expense grew faster than managed revenue. "
             "Pre-provision earnings still rose in dollars, and lower provisions supported reported earnings. "
             "Loan and deposit growth help frame funding demand. Growth rates alone cannot establish the deposit mix or liquidity.")
    st.info("The CET1 figure is an issuer-estimated standardized holding-company ratio. "
            "Subsidiary capital, applicable capital headroom, funding mix and liquidity ratios are unavailable in this extract.")
    with st.expander("Conditional quarterly earnings sensitivity"):
        decline = st.slider("NII decline before separate funding-cost shock (%)", 0, 100, 10)
        labels = ("Other income reduction", "Additional funding cost", "Additional provision", "Additional noninterest expense")
        adjustments = [st.number_input(f"{label} (USDm)", min_value=0.0, value=0.0) for label in labels]
        row = data[REPORT_END]
        result = earnings_sensitivity(row["Managed net revenue"], row["Noninterest expense"],
                                      row["Provision for credit losses"], row["Net interest income"],
                                      nii_decline=decline, other_income_loss=adjustments[0], funding_cost=adjustments[1],
                                      extra_provision=adjustments[2], other_cost=adjustments[3])
        sensitivity = pd.DataFrame(result.items(), columns=["Measure", "Modeled quarterly value (USDm)"])
        st.dataframe(sensitivity.round(2), hide_index=True)
        st.caption("The NII shock excludes the separately entered funding cost. Changes in taxes, capital and liquidity are outside this earnings sensitivity.")
    with st.expander("Understand the Metrics · Bank earnings, loss and funding"):
        st.write("Net interest income is interest earned less interest paid. Growth can come from volumes, yields or funding costs. "
                 "Provisions are accounting estimates of credit losses, while net charge-offs reflect loans written off after recoveries. "
                 "CET1 compares qualifying regulatory capital with risk-weighted assets. The reported ratio alone cannot tell you how a funding shock affects capital.")
    url = sources["Filing URL"].iat[0]
    report = ("# ATLAS bank earnings and risk analysis\n\nJPMorgan Chase & Co. consolidated holding company · "
              "Q3 2026 unaudited earnings exhibit.\n\n" + table_md(historical.round(2))
              + f"\n\n## Earnings sensitivity\n\nNII reduction {decline}%. Other income, funding, provision and noninterest expense shocks "
              + ", ".join(f"{label} {value:,.2f} USDm" for label, value in zip(labels, adjustments))
              + ".\n\n" + table_md(sensitivity.round(2))
              + f"\n\nRegulatory capital and liquidity are withheld under stress. [SEC filing]({url})")
    st.markdown(f"[JPMorgan Q3 2026 SEC earnings exhibit]({url})")
    st.download_button("Bank risk report (Markdown)", report, "ATLAS_JPM_bank_risk.md", "text/markdown")
    st.download_button("Bank risk metrics (CSV)", historical.to_csv(index=False), "ATLAS_JPM_bank_metrics.csv", "text/csv")
    try:
        pdf = build_research_pdf(report, company="JPMorgan Chase & Co.", ticker="JPM", source="SEC Q3 2026 earnings exhibit",
                                 latest_session=REPORT_END, report_title="Bank Earnings and Risk Analysis")
    except ImportError:
        return
    st.download_button("Bank risk report (PDF)", pdf, "ATLAS_JPM_bank_risk.pdf", "application/pdf")
