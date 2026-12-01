"""Sector-specific narrative and source-aware earnings-release fallback."""
import pandas as pd

from financial_insights import number

# Reviewed issuer classifications for use when the SEC submissions feed is unavailable.
BANKS = {"JPM", "BAC", "C", "WFC", "USB", "PNC", "TFC", "FITB", "KEY", "HBAN", "RF", "MTB"}
FINANCIALS = {"GS", "MS", "SCHW", "BLK", "BX", "AIG", "PRU", "MET", "ALL", "TRV", "V", "MA"}
BANK_METRICS = (
    "Net interest income", "Noninterest revenue", "Managed net revenue",
    "Noninterest expense", "Provision for credit losses", "Net charge-offs",
    "Net income", "Estimated standardized CET1 ratio (%)", "Average loan growth (%)",
    "Average deposit growth (%)", "Return on common equity (%)",
    "Return on tangible common equity (%)",
)
INDUSTRIAL_RATIOS = (
    "Gross margin (%)", "Operating margin (%)", "Net margin (%)", "Interest coverage (x)",
    "Current ratio (x)", "Debt / equity (x)", "Free cash flow",
    "Cash flow after PP&E and intangible purchases",
)


def issuer_type(ticker, financials=None):
    ticker = ticker.upper()
    if ticker in BANKS:
        return "Bank"
    sic = str((financials or {}).get("sic") or "")
    if sic[:3] in ("602", "603") or sic == "6712":
        return "Bank"
    if ticker in FINANCIALS or (sic.isdigit() and 6000 <= int(sic) < 6800 and int(sic) != 6719):
        return "Other financial institution"
    return "Non-financial company" if sic.isdigit() and int(sic) > 0 and sic != "6719" else "Unclassified"


def empty_financial_record(ticker, cutoff):
    if ticker != "JPM":
        return None
    return {
        "name": "JPMorgan Chase & Co.", "cik": 19617, "cutoff": cutoff,
        "table": pd.DataFrame(columns=["Revenue", "Net income"], dtype=float),
        "periods": {}, "sources": pd.DataFrame(),
    }


def bank_interpretation(row, prior, kind):
    observations = []
    if kind == "Bank":
        revenue, expense = (number(row.get(metric)) for metric in ("Managed net revenue", "Noninterest expense"))
        prior_revenue, prior_expense = (number(prior.get(metric)) for metric in ("Managed net revenue", "Noninterest expense"))
        if all(value is not None and value > 0 for value in (revenue, expense, prior_revenue, prior_expense)):
            if expense / revenue > prior_expense / prior_revenue:
                observations.append("Noninterest costs absorbed a larger share of managed revenue. Review compensation, business mix and other operating costs to assess whether the pressure is persistent.")
            elif expense / revenue < prior_expense / prior_revenue:
                observations.append("Managed revenue grew relative to noninterest costs, improving this measure of operating efficiency. Changes in revenue mix can influence the comparison.")
        if number(row.get("Net interest income")) is not None:
            observations.append("Net interest income measures the difference between interest earned and interest paid. Loan volumes, asset yields and deposit costs help explain a change.")
        if number(row.get("Provision for credit losses")) is not None:
            observations.append("Read the provision for credit losses alongside charge-offs and reserve movements. A lower provision can coincide with a reserve build. Evaluate portfolio mix and delinquencies before drawing a conclusion about credit quality.")
    if not observations:
        observations.append("Comparable sector-specific income, credit and funding measures are unavailable for this period.")
    if number(row.get("Operating cash flow")) is not None:
        observations.append(f"Reported operating cash flow was ${row['Operating cash flow'] / 1e9:,.2f}bn. Trading and financing-related balance-sheet flows can materially affect its interpretation. Use funding composition, liquid assets and capital disclosures to assess resilience.")
    else:
        observations.append("Use funding, liquidity and capital disclosures to assess resilience. Coverage depends on the available documents.")
    return "\n\n".join(observations)
