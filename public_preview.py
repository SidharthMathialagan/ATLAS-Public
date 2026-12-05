"""Offline public credit and Treasury preview."""
from importlib import import_module, reload

import streamlit as st


def current_module(name, required):
    module = import_module(name)
    if not hasattr(module, required):
        module = reload(module)
    return module


# Load dependencies in order to recover from a retained prior deployment.
current_module("borrower_scenarios", "integrated_refinancing")
current_module("treasury_debt", "EXACT_MATURITIES")
current_module("treasury_filing", "note_term_table_candidates")
current_module("bank_risk_evidence", "bank_peer_short_term_cost_rows")
treasury_data = current_module("treasury_cases", "COMPARISON_INCLUDES_CASH_INPUTS")
if not treasury_data.CASES["Walmart"]["note"].startswith("Note 5"):
    treasury_data = reload(treasury_data)
report = current_module("report_pdf", "filing_table_label")


def current_report_consumer(module):
    if module.build_research_pdf is not report.build_research_pdf:
        return reload(module)
    return module


home_depot = current_report_consumer(current_module("home_depot_credit", "BACKUP_FACILITIES"))
bank = current_report_consumer(current_module("bank_risk_workspace", "QUARTERLY_EARNINGS_CSV_LABEL"))
search = current_report_consumer(import_module("credit_search"))
reverse = current_report_consumer(current_module("credit_reverse_ui", "REVERSE_DOWNLOAD_EDITION"))
credit = import_module("credit_workspace")
if (credit.render_bank_risk is not bank.render_bank_risk
        or credit.render_home_depot is not home_depot.render_home_depot
        or credit.render_search is not search.render_search
        or credit.render_reverse is not reverse.render_reverse
        or credit.build_research_pdf is not report.build_research_pdf):
    credit = reload(credit)
treasury = current_module("treasury_cases_ui", "SELECTED_FUNDING_INTERPRETATION_TITLE")
if (treasury.render_home_depot is not home_depot.render_home_depot
        or treasury.CASES is not treasury_data.CASES):
    treasury = reload(treasury)

st.set_page_config(page_title="ATLAS Credit Intelligence Public Preview", layout="wide")
st.title("ATLAS")
st.caption("Public Credit Preview · v2.4.0-preview.38")
st.caption("Reviewed historical filings and conditional scenarios. Live SEC and market-data retrieval are disabled.")
with st.expander("Find a case by company or analysis"):
    st.markdown(
        "**Credit Intelligence**\n\n"
        "- **Kroger** · Cash-flow timing, liquidity, covenant evidence and reverse stress.\n"
        "- **Walmart and Verizon** · Historical credit snapshots and a cash reinvestment comparison.\n"
        "- **Home Depot** · Debt structure, rate sensitivity and conditional refinancing.\n"
        "- **JPMorgan** · Earnings sensitivity and five-bank comparisons of profitability, loan quality, funding, "
        "capital and regulatory liquidity.\n\n"
        "**Treasury & Debt Intelligence**\n\n"
        "- **Home Depot, Verizon, Union Pacific, Walmart and NVIDIA** · Reviewed maturity schedules and "
        "issuer-specific funding analysis. The expanded comparison shows cash generation and maturity concentration.\n"
        "- **Verizon and Walmart** · Gross currency illustrations using analyst-defined shocks.\n"
        "- **Caterpillar and Cat Financial** · Separate borrower covenant evidence and conditional sensitivity.\n"
        "- **ExxonMobil predecessor** · Historical debt evidence and gross currency translation."
    )
workspace = st.radio("Public research workspace", ("Credit Intelligence", "Treasury & Debt Intelligence"),
                     horizontal=True)
if workspace == "Treasury & Debt Intelligence":
    treasury.render_treasury(credit.table_md, preview=True)
else:
    credit.render_credit(preview=True)
