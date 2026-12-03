"""Offline public credit and Treasury preview."""
from importlib import reload
from inspect import signature

import streamlit as st

import borrower_scenarios

# Streamlit Cloud can rerun this entry point while retaining prior imports.
if not hasattr(borrower_scenarios, "integrated_refinancing"):
    reload(borrower_scenarios)

import home_depot_credit

if "treasury" not in signature(home_depot_credit.render_home_depot).parameters:
    reload(home_depot_credit)

from credit_workspace import render_credit, table_md
from treasury_cases_ui import render_treasury

st.set_page_config(page_title="ATLAS Credit Intelligence Public Preview", layout="wide")
st.title("ATLAS")
st.caption("Public Credit Preview · v2.4.0-preview.1")
st.caption("Offline case manifest · Kroger, Walmart, Verizon, Home Depot, Union Pacific and JPMorgan. "
           "Live SEC and market-data retrieval are disabled.")
workspace = st.radio("Public research workspace", ("Credit Intelligence", "Treasury & Debt Intelligence"),
                     horizontal=True)
if workspace == "Treasury & Debt Intelligence":
    render_treasury(table_md, preview=True)
else:
    render_credit(preview=True)
