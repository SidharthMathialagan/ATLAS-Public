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
current_module("treasury_debt", "note_maturity_bounds")
current_module("treasury_filing", "note_term_table_candidates")
current_module("bank_risk_evidence", "bank_peer_problem_loan_rows")
current_module("treasury_cases", "exxon_predecessor_debt")
home_depot = current_module("home_depot_credit", "note_maturity_bounds")
bank = current_module("bank_risk_workspace", "bank_peer_problem_loan_rows")
credit = import_module("credit_workspace")
if credit.render_bank_risk is not bank.render_bank_risk:
    credit = reload(credit)
treasury = current_module("treasury_cases_ui", "render_exxon_predecessor")
if treasury.render_home_depot is not home_depot.render_home_depot:
    treasury = reload(treasury)

st.set_page_config(page_title="ATLAS Credit Intelligence Public Preview", layout="wide")
st.title("ATLAS")
st.caption("Public Credit Preview · v2.4.0-preview.5")
st.caption("Offline case manifest · Kroger, Walmart, Verizon, Home Depot, Union Pacific, Caterpillar, NVIDIA, ExxonMobil and JPMorgan. "
           "Live SEC and market-data retrieval are disabled.")
workspace = st.radio("Public research workspace", ("Credit Intelligence", "Treasury & Debt Intelligence"),
                     horizontal=True)
if workspace == "Treasury & Debt Intelligence":
    treasury.render_treasury(credit.table_md, preview=True)
else:
    credit.render_credit(preview=True)
