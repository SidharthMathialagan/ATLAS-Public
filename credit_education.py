"""Short explanations beside credit figures and worked examples for each view."""
import pandas as pd
import streamlit as st

GUIDES = {
    "overview": (
        ("EBITDA", "Earnings before interest, taxes, depreciation and amortization. In ATLAS, add operating depreciation and amortization to operating profit. If those figures are $20m and $5m, EBITDA is $25m. Lenders use it to compare earnings capacity. Higher EBITDA can improve leverage ratios, while cash taxes, working capital and capital investment can still absorb the proceeds."),
        ("Operating and free cash flow", "Operating cash flow is cash from ordinary activities after working-capital movements. Subtract cash capital expenditure to see what remains after investment. If operating cash flow is $40m and cash investment is $15m, $25m remains. Lenders look for recurring cash. A one-time working-capital release can temporarily improve the measure."),
    ),
    "liquidity": (
        ("Working capital", "Changes in inventory, receivables and payables can use or release cash. A $5m increase in inventory consumes $5m if no supplier credit offsets it. Lenders examine when cash is tied up. Avoid subtracting baseline working capital again if operating cash flow already includes it."),
        ("Liquidity and revolvers", "Closing cash equals opening usable cash plus cash inflows and draws, less cash uses. A $20m committed facility with $8m drawn has $12m of unused capacity before other deductions. Lenders assess whether draw conditions can be met. Uncommitted refinancing depends on future market access."),
        ("Funding shortfalls", "A borrower with $5m cash, $2m accessible funding and $10m due has $3m unmet. Lenders track both the peak outstanding shortage and when it arises. A cash-buffer breach can occur while contractual payments are still covered. A shortfall carries forward until funded."),
    ),
    "debt": (
        ("Cash available for debt service", "CFADS is cash available for debt service after operating needs and cash investment, before scheduled financing payments. If pre-interest operating cash is $30m and cash investment is $10m, CFADS is $20m before other adjustments. Lenders align this figure to payment dates and verify maintenance capital spending."),
        ("Interest and debt-service coverage", "Divide operating profit by matching accrual interest for interest coverage. Divide CFADS by scheduled principal plus interest for debt-service coverage ratio (DSCR). With $12m CFADS and $15m due, coverage is 0.80×. Lenders consider earlier cash and funding alongside the ratio. A proxy depends on estimated cash flows or payment dates."),
        ("Debt maturities and refinancing", "A bullet repays the full balance at maturity. A $100m bullet due in October uses $100m that month even if annual earnings are positive. Replacement debt adds cash and creates future interest and principal. Lenders verify settlement, fees and the new maturity to assess refinancing exposure."),
    ),
    "covenants": (
        ("Funded debt and leverage", "Gross funded debt includes the applicable borrowings and finance leases once. Eligible cash reduces net debt. With $100m debt, $20m eligible cash and $25m annual EBITDA, gross leverage is 4.0× and net leverage is 3.2×. Lenders use these ratios to assess debt relative to earnings. Compare consistent definitions and confirm which cash is transferable."),
        ("Covenants and headroom", "A covenant applies the agreement's definitions at a specified test date. If the maximum is 3.50× and company-reported leverage is 1.54×, headroom is 1.96×. Lenders assess the room for deterioration under that contract. The difference is in ratio turns, and drawing capacity depends on separate funding terms."),
    ),
    "stress": (
        ("Cash-flow seasonality", "Seasonality changes when cash arrives. If annual cash is $100m, a 15% allocation puts $15m in a quarter compared with $25m under equal weights. Lenders match seasonal cash to dated debt payments. One historical year may reflect unusual cash movements or unequal period lengths."),
        ("Credit stress testing", "Stress testing changes assumptions and recalculates cash and financing needs. If a $10m drop in cash generation takes a $7m surplus to a $3m deficit, the lender can ask how it would be funded. A stronger ratio can coexist with lower cash if a borrower forgoes new proceeds and interest. Scenarios are conditional."),
    ),
}


def guide(*sections):
    with st.expander("Understand the Metrics"):
        for section in sections:
            for title, explanation in GUIDES[section]:
                st.markdown(f"**{title}.** {explanation}")


def headline(container, label, value, explanation):
    with container:
        st.metric(label, value)
        st.caption(explanation)


def search_headlines(metrics):
    indexed = metrics.set_index("Metric")
    selected = (
        ("Operating EBITDA proxy", "Operating earnings before tagged depreciation and amortization. Verify the scope before using it as the basis for leverage."),
        ("Operating cash flow", "Reported operating cash after working-capital movements. Financing and capital investment are assessed separately."),
        ("Accrual interest coverage", "Operating profit per dollar of recorded interest. Scheduled principal requires a separate repayment assessment."),
    )
    for column, (label, explanation) in zip(st.columns(3), selected):
        row = indexed.loc[label]
        value = row["Value"]
        display = ("Unavailable" if pd.isna(value) else
                   f"{value:,.2f}×" if row["Unit"] == "x" else f"${value:,.0f}m")
        headline(column, label, display, explanation if pd.notna(value) else row["Basis"])
