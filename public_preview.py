"""Offline public credit and Treasury preview."""
import streamlit as st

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
