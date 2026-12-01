"""Home Depot fiscal 2025 annual disclosure reconciliation and conditional funding."""
import pandas as pd
import streamlit as st

from borrower_scenarios import funding_bridge
from report_pdf import build_research_pdf

SOURCE = "https://www.sec.gov/Archives/edgar/data/354950/000035495026000092/thd2025ars.pdf"
MATURITY = (4684, 3625, 3115, 3852, 2072, 32049)
LEASES = (391, 386, 346, 318, 294, 1856)
SENIOR_NOTES = (("3.00% · April 2026", 1300, 1299), ("5.15% · June 2026", 1500, 1499),
                ("2.125% · September 2026", 1000, 999), ("4.95% · September 2026", 750, 749))
NONLEASE_PRINCIPAL = MATURITY[0]
SENIOR_INTEREST = 2000  # issuer rounded near-term amount, includes active swaps
GROSS_FINANCE_LEASE = LEASES[0]
HISTORICAL_CFADS = 16325 + 2405 - 3679


def debt_totals():
    carrying = 47748 + 597 + 2963
    return {
        "Senior note principal (USDm)": 48800, "Senior note carrying value (USDm)": 47748,
        "Principal less carrying adjustments, net (USDm)": 48800 - 47748,
        "Other long-term debt carrying value (USDm)": 597, "Finance leases included in debt (USDm)": 2963,
        "Reconciled long-term carrying total (USDm)": carrying, "Current + noncurrent carrying (USDm)": 4967 + 46341,
        "Contractual nonlease principal across maturity buckets (USDm)": sum(MATURITY),
        "Commercial paper (USDm, outside long-term debt)": 4464,
        "Disclosed backup facilities (USDm, backs commercial paper)": 11000,
        "Post-swap floating principal (USDm, rounded)": 5400,
    }


def render_home_depot(table_md, *, preview=False):
    st.subheader("Home Depot · Debt structure and annual funding")
    st.caption("Fiscal 2025 Form 10-K · financial position 1 February 2026 · USD millions")
    debt = pd.DataFrame(debt_totals().items(), columns=["Reported or reconciled measure", "USDm"])
    schedule = pd.DataFrame({"Fiscal bucket": ["2026", "2027", "2028", "2029", "2030", "Thereafter"],
                             "Nonlease principal (USDm)": MATURITY, "Gross finance leases (USDm)": LEASES})
    short = pd.DataFrame(SENIOR_NOTES, columns=["Near-term senior note · coupon and maturity month",
                                              "Principal (USDm)", "Carrying value (USDm)"])
    st.dataframe(debt, hide_index=True)
    st.dataframe(short, hide_index=True)
    st.dataframe(schedule, hide_index=True)
    st.bar_chart(schedule.set_index("Fiscal bucket")[["Nonlease principal (USDm)", "Gross finance leases (USDm)"]],
                 stack=False, y_label="USD millions")
    st.write("Senior note principal and carrying values differ by $1,052m. The note identifies discounts, premiums, issuance costs and hedge accounting as carrying adjustments. "
             "Finance leases are already included in the carrying total. Commercial paper and its backup facilities overlap as funding sources.")
    rate = st.slider("Shock to post-swap floating rates (pp)", 0., 5., 1., .25)
    extra = 5400 * rate / 100
    st.metric("Annual interest cost increase", f"${extra:,.1f}m")
    st.caption("The interest shock applies to disclosed post-swap floating principal. It assumes a full year and fixed principal. "
               "The issuer estimates roughly $54m per 1 pp. Backup facilities are disclosed commitments for the statement date.")
    st.markdown(f"[Form 10-K · Notes 3 and 5 and Liquidity and Capital Resources]({SOURCE})")
    service = NONLEASE_PRINCIPAL + SENIOR_INTEREST + GROSS_FINANCE_LEASE + extra
    st.markdown("### Conditional annual coverage")
    st.metric("Historical cash benchmark / selected annual obligations", f"{HISTORICAL_CFADS / service:.2f}×")
    st.caption("Historical $16,325m operating cash plus $2,405m cash interest less $3,679m capex is a $15,051m benchmark. "
               "The denominator includes disclosed nonlease principal, rounded senior-note interest and gross finance lease payments. "
               "Commercial paper rollover and interest on other debt must be assessed separately. Operating lease cash is embedded in historical CFO.")
    funding = None
    if not preview:
        with st.expander("Analyst-defined fiscal-year funding scenario"):
            labels = ["Opening usable cash", "Projected cash available before debt service", "Other cash uses including any CP repayment and interest", "Accessible financing net of CP support", "Minimum cash reserve"]
            vals = [st.number_input(f"{label} (USDm)", min_value=0. if i != 1 else None, value=None, key=f"hd_funding_{i}")
                    for i, label in enumerate(labels)]
            if all(v is not None for v in vals):
                opening, cfads, other, capacity, reserve = vals
                funding = pd.DataFrame([funding_bridge(opening, cfads, service, other, capacity, 0, reserve)])
                st.dataframe(funding.round(2), hide_index=True)
            st.caption("No intrayear payment schedule is inferred. Check draw conditions, commercial-paper rollovers, eligible cash and omitted obligations before use.")
    with st.expander("Understand the Metrics · Principal, carrying value and rate exposure"):
        st.write("Principal is what the issuer owes at maturity. Carrying value is the accounting balance. "
                 "If $100m face value carries at $98m after costs, the maturity schedule still uses $100m. "
                 "Swap-adjusted floating principal is the more relevant base for a floating-rate sensitivity.")
    report = ("# ATLAS | Home Depot credit evidence\n\n" + table_md(debt) + "\n\n" + table_md(short)
              + "\n\n" + table_md(schedule)
              + f"\n\nRate shock {rate:.2f} pp adds {extra:,.2f} USDm. Historical CFADS benchmark {HISTORICAL_CFADS:,} USDm "
              f"against selected annual obligations {service:,.2f} USDm. Coverage proxy {HISTORICAL_CFADS/service:.2f}×. "
              "Includes gross finance lease payments and excludes commercial paper rollovers and separately unverified interest. "
              + (f"\n\n## Analyst funding assumptions\n\n{dict(zip(labels, vals))}\n\n" + table_md(funding.round(2)) if funding is not None else "")
              + f"\n\n[SEC Form 10-K]({SOURCE})")
    st.download_button("Home Depot credit evidence (Markdown)", report, "ATLAS_HD_debt_evidence.md", "text/markdown")
    st.download_button("Home Depot maturity schedule (CSV)", schedule.to_csv(index=False), "ATLAS_HD_maturities.csv", "text/csv")
    try:
        pdf = build_research_pdf(report, company="The Home Depot, Inc.", ticker="HD", source="Form 10-K",
                                 latest_session="2026-02-01", report_title="Debt and Funding Evidence")
    except ImportError:
        return
    st.download_button("Home Depot credit evidence (PDF)", pdf, "ATLAS_HD_debt_evidence.pdf", "application/pdf")
