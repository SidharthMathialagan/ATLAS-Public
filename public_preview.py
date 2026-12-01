"""Offline Kroger credit demo for a separately approved hosting deployment."""
import streamlit as st

from credit_workspace import render_credit

st.set_page_config(page_title="ATLAS Credit Intelligence Public Preview", layout="wide")
st.title("ATLAS")
st.caption("Public Credit Preview · v2.3.2")
render_credit(preview=True)
