"""Independent US-GAAP credit analysis at a chosen filing-date cutoff."""
from datetime import date, datetime, timezone
from pathlib import Path
import re

import pandas as pd
import requests
import streamlit as st

from atlas_config import sec_contact
from bank_financials import issuer_type
from borrower_scenarios import funding_bridge
from borrower_review_ui import render_borrower_operating, render_debt_review
from credit_education import guide, search_headlines
from financial_engine import extract_financials, fetch_company
from financial_insights import number
from report_pdf import build_research_pdf

MATURITIES = {
    "Debt principal due within one year": "LongTermDebtMaturitiesRepaymentsOfPrincipalInNextTwelveMonths",
    **{f"Debt principal due in year {n}": f"LongTermDebtMaturitiesRepaymentsOfPrincipalInYear{word}"
       for n, word in enumerate(("Two", "Three", "Four", "Five"), 2)},
    "Debt principal due thereafter": "LongTermDebtMaturitiesRepaymentsOfPrincipalAfterYearFive",
}
BALANCE_TAGS = {
    "Debt and finance leases current": ("LongTermDebtAndFinanceLeaseLiabilitiesCurrent",),
    "Debt and finance leases noncurrent": ("LongTermDebtAndFinanceLeaseLiabilitiesNoncurrent",),
    "Finance leases current": ("FinanceLeaseLiabilityCurrent",),
    "Finance leases noncurrent": ("FinanceLeaseLiabilityNoncurrent",),
    "Operating leases current": ("OperatingLeaseLiabilityCurrent",),
    "Operating leases noncurrent": ("OperatingLeaseLiabilityNoncurrent",),
    "Commercial paper": ("CommercialPaper",),
    "Trade receivables": ("AccountsReceivableNetCurrent",),
    "Inventory": ("InventoryNet",),
    "Trade payables": ("AccountsPayableCurrent",),
    "Short-term investments": ("ShortTermInvestments",),
    "Restricted cash current": ("RestrictedCashAndCashEquivalentsCurrent",),
    "Restricted cash noncurrent": ("RestrictedCashAndCashEquivalentsNoncurrent",),
    **{name: (tag,) for name, tag in MATURITIES.items()},
}
CASH_TAGS = {
    "Cash interest paid": ("InterestPaidNet",),
    "Cash income taxes paid": ("IncomeTaxesPaidNet",),
    "Debt proceeds": ("ProceedsFromIssuanceOfLongTermDebt",),
    "Debt repayments": ("RepaymentsOfLongTermDebt",),
    "Cash acquisition payments": ("PaymentsToAcquireBusinessesNetOfCashAcquired",),
    "Cash disposal proceeds": ("ProceedsFromDivestitureOfBusinessesNetOfCashDivested",),
    "Cash dividend payments": ("PaymentsOfDividends",),
    "Share repurchases": ("PaymentsForRepurchaseOfCommonStock",),
    "Finance lease principal payments": ("FinanceLeasePrincipalPayments",),
}
TAGS = {
    "Operating D&A": ("DepreciationDepletionAndAmortization", "DepreciationAmortizationAndAccretionNet", "DepreciationDepletionAndAmortizationPropertyPlantAndEquipment", "Depreciation"),
    "Cost of revenue": ("CostOfRevenue", "CostOfGoodsAndServicesSold"),
    "Operating expenses": ("OperatingExpenses",),
    "Net nonoperating interest income or expense": ("InterestIncomeExpenseNonoperatingNet",),
    "Income tax expense": ("IncomeTaxExpenseBenefit",),
    **BALANCE_TAGS,
    **CASH_TAGS,
}


# Audit supplements apply only to the exact annual filing. Narrow tags keep their own scope.
REVIEWED_INVESTMENT = (
    (354950, "2026-02-01", "2026-03-18", "0001628280-26-019436", "Capital expenditure", 3679,
     "Form 10-K cash capital expenditures", "https://www.sec.gov/Archives/edgar/data/354950/000035495026000092/thd2025ars.pdf"),
    (18230, "2025-12-31", "2026-02-13", "0000018230-26-000008", "Cash investment including other items", 4286,
     "Cash capital expenditures including equipment leased to others", "https://www.sec.gov/Archives/edgar/data/18230/000001823026000008/cat-20251231.htm"),
    (732712, "2025-12-31", "2026-02-17", "0000732712-26-000007", "Cash investment including other items", 17011,
     "Cash capital expenditures including capitalized software", "https://www.sec.gov/Archives/edgar/data/732712/000073271226000007/vz-20251231.htm"),
    (1045810, "2026-01-25", "2026-02-25", "0001045810-26-000021", "Cash investment including other items", 6042,
     "Cash PP&E and intangible purchases", "https://www.sec.gov/Archives/edgar/data/1045810/000104581026000021/nvda-20260125.htm"),
)


def reviewed_investment(extracted, label):
    period = extracted["periods"][label]
    table = extracted["table"].copy()
    source = extracted["sources"]
    if "Accession" not in source:
        return extracted
    anchor = source.loc[(source["Period"] == label) & (source["Metric"] == "Revenue"), "Accession"]
    for cik, end, filed, accession, metric, amount, basis, url in REVIEWED_INVESTMENT:
        if (extracted["cik"], period["end"], period["filed"]) != (cik, end, filed) or accession not in set(anchor):
            continue
        if metric in table and pd.notna(table.at[label, metric]):
            continue
        table.at[label, metric] = amount * 1e6
        source = pd.concat([source, pd.DataFrame([{"Period": label, "Metric": metric, "Value": amount * 1e6,
            "Unit": "USD", "Start": period["start"], "End": end, "Filed": filed, "Form": "10-K",
            "Accession": accession, "Filing URL": url, "Source role": "Reconciled filing disclosure",
            "Derivation": basis}])], ignore_index=True)
    return {**extracted, "table": table, "sources": source}


def credit_record(data, cutoff, period_end=None, *, verified=None):
    kind = issuer_type(str(data.get("ticker", "")), data)
    if kind != "Non-financial company":
        raise ValueError(f"{kind}. Industrial credit analysis requires verified non-financial classification. Financial institutions require sector-specific capital, funding and asset-quality analysis.")
    extracted = verified if verified is not None else extract_financials(data, cutoff, additional_tags=TAGS, additional_balance=BALANCE_TAGS, additional_ytd=CASH_TAGS, period_end=period_end)
    table = extracted["table"]
    periods = extracted["periods"]
    label = "Annual / Latest" if "Annual / Latest" in table.index else "Quarterly / Latest"
    if verified is None:
        extracted = reviewed_investment(extracted, label)
        table = extracted["table"]
    row = table.loc[label]
    annual = label.startswith("Annual")
    value = lambda key: number(row.get(key))
    ebit, da = value("Operating income"), value("Operating D&A")
    revenue, cfo, capex = (value(k) for k in ("Revenue", "Operating cash flow", "Capital expenditure"))
    ebitda = ebit + da if ebit is not None and da is not None else None
    cur, long = (value(k) for k in ("Debt and finance leases current", "Debt and finance leases noncurrent"))
    short, cp = value("Short-term borrowings"), value("Commercial paper")
    debt = cur + long + short if all(x is not None and x >= 0 for x in (cur, long, short)) and (cp is None or cp <= short) else None
    # A standalone commercial-paper tag may be nested in another debt balance.
    # Carry it separately and require evidence of disjoint short-term borrowings.
    interest = value("Interest expense")
    assets, liabilities = value("Current assets"), value("Current liabilities")
    metrics = []
    def add(name, val, evidence="Reported", unit="USDm", basis="Selected SEC filing period"):
        metrics.append({"Metric": name, "Value": val / 1e6 if val is not None and unit == "USDm" else val,
                        "Unit": unit, "Evidence": evidence if val is not None else "Missing", "Basis": basis})
    for name in ("Revenue", "Operating income", "Net income", "Operating cash flow", "Capital expenditure",
                 "Cash and equivalents", "Gross profit", "Equity", "Current assets", "Current liabilities", "Current long-term debt",
                 "Noncurrent long-term debt", *TAGS.keys(), "Short-term borrowings", "Cash investment including other items"):
        source = extracted["sources"]
        roles = source.loc[(source["Period"] == label) & (source["Metric"] == name), "Source role"]
        derived = roles.str.contains("YTD component").any()
        reconciled = roles.eq("Reconciled filing disclosure").any()
        matched = source.loc[(source["Period"] == label) & (source["Metric"] == name)]
        basis = ("Same-concept current FY-to-date less previous FY-to-date" if derived else
                 matched["Derivation"].iloc[-1] if reconciled else "Selected SEC filing period")
        add(name, value(name), "Calculated" if derived else "Reconciled" if reconciled else "Reported", basis=basis)
    add("Revenue growth", value("Revenue growth (%)"), "Calculated", "%", "Comparable prior year")
    add("Operating EBITDA proxy", ebitda, "Proxy", basis="Operating income plus tagged D&A; verify its operating scope")
    add("EBITDA margin proxy", ebitda / revenue * 100 if ebitda is not None and revenue and revenue > 0 else None, "Proxy", "%")
    add("Operating cash flow less cash PP&E", cfo - capex if cfo is not None and capex is not None else None, "Calculated")
    broader = value("Cash investment including other items")
    add("Operating cash flow less broader cash investment", cfo - broader if cfo is not None and broader is not None else None,
        "Calculated", basis="Uses the matched filing investment scope, which may include software, intangible purchases or equipment leased to others")
    ni = value("Net income")
    add("CFO / net income", cfo / ni if cfo is not None and ni and ni > 0 else None, "Calculated", "x")
    add("Current assets less current liabilities", assets - liabilities if assets is not None and liabilities is not None else None, "Calculated")
    add("Current ratio", assets / liabilities if assets is not None and liabilities and liabilities > 0 else None, "Calculated", "x")
    receivables, inventory, payables, cost = (value(k) for k in ("Trade receivables", "Inventory", "Trade payables", "Cost of revenue"))
    cash, investments = (value(k) for k in ("Cash and equivalents", "Short-term investments"))
    quick = [cash, investments, receivables]
    add("Quick ratio proxy", sum(quick) / liabilities if liabilities and liabilities > 0
        and all(x is not None and x >= 0 for x in quick) else None,
        "Proxy", "x", "Reported cash, short-term investments and trade receivables over current liabilities")
    add("Operating working capital", receivables + inventory - payables
        if all(x is not None and x >= 0 for x in (receivables, inventory, payables)) else None,
        "Calculated", basis="Trade receivables + inventory − trade payables")
    days = (date.fromisoformat(periods[label]["end"]) - date.fromisoformat(periods[label]["start"])).days + 1
    prior_label = "Annual / Prior year"
    prior = table.loc[prior_label] if annual and prior_label in table.index else None
    prior_end = date.fromisoformat(periods[prior_label]["end"]) if prior is not None else None
    if prior_end and (date.fromisoformat(periods[label]["start"]) - prior_end).days != 1:
        prior = None

    def turnover_days(name, latest, flow):
        earlier = number(prior.get(name)) if prior is not None else None
        return (latest + earlier) / 2 / flow * days if latest is not None and latest >= 0 and earlier is not None and earlier >= 0 and flow and flow > 0 else None

    earlier_wc = [number(prior.get(key)) for key in ("Trade receivables", "Inventory", "Trade payables")] if prior is not None else []
    current_wc = [receivables, inventory, payables]
    wc_change = (current_wc[0] + current_wc[1] - current_wc[2] - earlier_wc[0] - earlier_wc[1] + earlier_wc[2]
                 if earlier_wc and all(x is not None and x >= 0 for x in current_wc + earlier_wc) else None)
    add("Change in operating working capital", wc_change, "Calculated",
        basis="Adjacent annual period-end operating working capital. Balance changes can include noncash effects.")
    dso = turnover_days("Trade receivables", receivables, revenue)
    dio = turnover_days("Inventory", inventory, cost)
    dpo = turnover_days("Trade payables", payables, cost)
    add("Days sales outstanding proxy", dso, "Proxy", "days", "Average trade receivables / fiscal-year revenue × actual fiscal days")
    add("Days inventory outstanding proxy", dio, "Proxy", "days", "Average inventory / fiscal-year cost of revenue × actual fiscal days")
    add("Days payables outstanding proxy", dpo, "Proxy", "days", "Average trade payables / fiscal-year cost of revenue × actual fiscal days")
    add("Cash conversion cycle proxy", dso + dio - dpo if all(x is not None for x in (dso, dio, dpo)) else None,
        "Proxy", "days", "Receivable days + inventory days − payable days")
    add("Cash PP&E intensity", capex / revenue * 100 if capex is not None and capex >= 0 and revenue and revenue > 0 else None,
        "Calculated", "%", "Cash PP&E / same-period revenue")
    add("Operating cash flow / EBITDA proxy", cfo / ebitda if cfo is not None and ebitda and ebitda > 0 else None,
        "Proxy", "x", "Cash flow includes taxes, working capital and applicable cash interest")
    maturity_amounts = [value(name) for name in MATURITIES]
    maturity_total = sum(maturity_amounts) if all(x is not None and x >= 0 for x in maturity_amounts) else None
    add("Debt principal across six maturity buckets", maturity_total, "Calculated",
        basis="Complete tagged schedule only. Contractual principal may differ from carrying value")
    add("Principal due within one year / maturity total",
        maturity_amounts[0] / maturity_total * 100 if maturity_total and maturity_total > 0 else None,
        "Calculated", "%", "Share of the complete tagged contractual principal schedule")
    add("Reported funded-debt components", debt, "Calculated", basis="Combined debt and finance lease current/noncurrent plus separately reported short-term borrowing; confirm component scope")
    add("Gross leverage proxy", debt / ebitda if annual and debt is not None and ebitda and ebitda > 0 else None, "Proxy", "x", "Annual EBITDA only; review debt scope")
    add("Accrual interest expense", interest)
    add("Accrual interest coverage", ebit / interest if ebit is not None and interest and interest > 0 else None, "Calculated", "x", "Operating income divided by tagged interest expense")
    for name, unit, reason in (
        ("Eligible cash", "USDm", "Borrower transferability and restrictions require reconciliation"),
        ("Net debt", "USDm", "Requires eligible cash and independently verified funded-debt scope"),
        ("Net leverage", "x", "Requires eligible cash, complete debt and aligned full-year EBITDA"),
        ("Cash interest coverage", "x", "Requires reconciliation of gross and net cash interest. Accrual interest coverage, where shown, measures operating earnings relative to interest and excludes principal."),
        ("Committed available capacity", "USDm", "Facility terms, utilisation and drawing conditions require verification"),
        ("Definitive debt-service coverage", "x", "Requires dated principal, interest and lease payments plus cash available for debt service. You can model a conditional funding case with analyst inputs below."),
    ):
        add(name, None, unit=unit, basis=reason)
    level = 2 if value("Debt principal due within one year") is not None and interest is not None and (debt is not None or value("Noncurrent long-term debt") is not None) else 1
    return extracted, label, pd.DataFrame(metrics), level


def verified_snapshot(ticker, cutoff, period):
    path = Path(__file__).parent / "credit" / "verified_annual.csv"
    entries = pd.read_csv(path, dtype={"Start": str, "End": str, "Filed": str})
    candidate = entries.loc[(entries["Ticker"] == ticker) & (entries["Filed"] <= cutoff.isoformat())]
    if period:
        candidate = candidate.loc[candidate["End"] == period.isoformat()]
    if candidate.empty:
        raise ValueError("No verified historical filing extract is available for this ticker and date.")
    filing = candidate.sort_values("End").iloc[-1]
    label = "Annual / Latest"
    fields = entries.columns[8:-1]
    values = {key: float(filing[key]) * 1e6 for key in fields if pd.notna(filing[key])}
    source = [{"Period": label, "Metric": key, "Value": amount, "Unit": "USD", "Form": "10-K",
               "Filed": filing["Filed"], "Start": filing["Start"], "End": filing["End"],
               "Source role": "Verified filing extract", "Filing URL": filing["Filing URL"]}
              for key, amount in values.items()]
    extracted = {"name": filing["Company"], "cutoff": cutoff.isoformat(), "periods": {
        label: {"start": filing["Start"], "end": filing["End"], "filed": filing["Filed"], "form": "10-K"}},
        "table": pd.DataFrame([values], index=[label]), "sources": pd.DataFrame(source)}
    return credit_record({"ticker": ticker, "sic": filing["SIC"]}, cutoff, period, verified=extracted)


def render_search(table_md):
    with st.form("independent_credit_search"):
        ticker = st.text_input("Company ticker", key="credit_lookup_ticker", placeholder="NVDA")
        cutoff = st.date_input("Credit information cutoff", value=date.today(), max_value=date.today(), key="credit_lookup_cutoff")
        end = st.text_input("Reporting period end (optional, YYYY-MM-DD)", key="credit_lookup_period")
        contact = st.text_input("SEC contact email", type="password", key="credit_lookup_contact")
        fresh = st.checkbox("Refresh SEC Company Facts instead of using the recent cache", key="credit_refresh_facts")
        archived = st.checkbox("Use a verified historical filing extract when available", key="credit_use_verified")
        st.caption("Leave the email field blank to use your private ATLAS operator configuration.")
        submit = st.form_submit_button("Retrieve credit financials")
    if submit:
        st.session_state.pop("credit_lookup_result", None)
        ticker = ticker.strip().upper()
        if not re.fullmatch(r"[A-Z0-9][A-Z0-9.-]{0,14}", ticker):
            st.error("Enter a valid SEC-listed ticker.")
            return
        if issuer_type(ticker) in ("Bank", "Other financial institution"):
            st.info("Bank and financial institution coverage requires sector-specific capital, funding and asset-quality analysis.")
            return
        try:
            period = date.fromisoformat(end.strip()) if end.strip() else None
            if period and period > cutoff:
                raise ValueError("Reporting period end must be on or before the information cutoff.")
            if archived:
                result = verified_snapshot(ticker, cutoff, period)
                mode = "Verified historical filing extract"
            else:
                data = {**fetch_company(ticker, sec_contact(contact), fresh=fresh, cutoff=cutoff), "ticker": ticker}
                result = credit_record(data, cutoff, period)
                mode = "SEC Company Facts · " + data["retrieval"]["Company Facts"]
        except requests.HTTPError as exc:
            status = exc.response.status_code if exc.response is not None else "unknown"
            st.error(f"SEC returned HTTP {status}. No live result is available for this request.")
        except requests.RequestException:
            st.error("SEC data retrieval is temporarily unavailable.")
        except ValueError as exc:
            st.error(str(exc))
        else:
            st.session_state["credit_lookup_result"] = (ticker, result, datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"), mode)
    stored = st.session_state.get("credit_lookup_result")
    if stored is None:
        st.info("Run a ticker lookup, or select a verified demonstration case above.")
        return
    render_credit_record(*stored, table_md=table_md)


def render_credit_record(ticker, result, checked, mode, *, table_md, allow_scenario=True):
    financials, label, metrics, level = result
    period = financials["periods"][label]
    scope = f"{label} · {period['start']} to {period['end']} · {period['form']} filed {period['filed']} · cutoff {financials['cutoff']} · {mode} · checked {checked}."
    st.subheader(f"{financials['name']} · Level {level}")
    st.caption(scope)
    if financials.get("registrant_source"):
        st.markdown(f"[{financials['registrant_note']}]({financials['registrant_source']})")
    st.markdown("### Key Financial Metrics")
    search_headlines(metrics)
    st.dataframe(metrics, hide_index=True, width="stretch")
    indexed = metrics.set_index("Metric")["Value"]
    maturity = metrics.loc[metrics["Metric"].isin(MATURITIES)].set_index("Metric")["Value"].dropna()
    if not maturity.empty:
        st.markdown("### Reported debt principal maturities")
        st.caption("Contractual principal in USDm. Only available buckets are shown. Carrying values, interest and lease obligations may have different scopes.")
        st.bar_chart(maturity, horizontal=True)

    cash_after = indexed["Operating cash flow less cash PP&E"]
    if ticker == "CAT" or pd.isna(cash_after):
        broader_cash_after = indexed["Operating cash flow less broader cash investment"]
        if pd.notna(broader_cash_after):
            cash_after = broader_cash_after
    if pd.isna(cash_after):
        commentary = "The available filings do not establish comparable cash investment for the selected period."
    elif cash_after < 0:
        commentary = "Cash investment exceeded operating cash flow in this period. Review the source of funding and project timing."
    else:
        commentary = f"The issuer generated ${cash_after:,.0f}m after the disclosed cash investment measure. Compare that residual with scheduled principal and financing uses before assessing repayment capacity."
    if ticker == "CAT":
        commentary += " Consolidated cash flow includes financing operations. The standardized PP&E tag may exclude equipment leased to others; review the filing before using it as total investment."
    elif ticker == "XOM":
        commentary += " Commodity prices, volumes and downstream margins can move cash flow in different directions. Compare reported segment changes separately from hypothetical price sensitivity."
    if pd.isna(indexed["Gross leverage proxy"]):
        commentary += " Gross leverage is unavailable because complete nonoverlapping funded-debt components or comparable annual earnings are missing."
    st.markdown("### Financial Interpretation")
    st.write(commentary)
    guide("overview", "liquidity", "debt", "covenants")
    st.dataframe(financials["table"], width="stretch")
    if allow_scenario:
        st.markdown("### Analyst assumptions")
    enabled = allow_scenario and st.checkbox("Model a single-period funding case with analyst inputs", key=f"credit_lookup_scenario_{ticker}")
    conditional = ""
    if enabled:
        labels = ("Opening usable cash", "CFADS before financing", "Scheduled principal", "Scheduled cash interest and finance leases",
                  "Accessible unused revolver", "Refinancing proceeds", "Refinancing fees", "Minimum cash buffer")
        items = [st.number_input(f"{name} (USDm)", min_value=0.0 if name != labels[1] else None,
                                 value=None, key=f"manual_credit_{ticker}_{i}") for i, name in enumerate(labels)]
        if all(x is not None for x in items):
            opening, cfads, principal, interest, capacity, refi, fees, buffer = items
            outcome = funding_bridge(opening, cfads, principal + interest, 0, capacity, refi - fees, buffer)
            detail = ", ".join(f"{name} {amount:,.2f}" for name, amount in zip(labels, items))
            amounts = ", ".join(f"{key} {value:,.2f}" if value is not None else f"{key} unavailable" for key, value in outcome.items())
            conditional = (f"Conditional single-period analyst scenario (USDm). {detail}. {amounts}. "
                           "Align all inputs to the same period and include interest on modeled borrowing.")
            st.write(conditional)
            st.caption("Coverage compares your cash before financing with scheduled interest and principal. The funding result also uses opening cash and your financing assumptions.")
            guide("stress")
        else:
            st.info("Enter all funding assumptions explicitly. A verified zero can be entered as 0.")
    additional = ""
    if allow_scenario:
        review_key = f"borrower_{ticker}_{financials.get('cik', 'verified')}_{period['end']}"
        days = (date.fromisoformat(period["end"]) - date.fromisoformat(period["start"])).days + 1
        additional += render_borrower_operating(ticker, indexed, label.startswith("Annual"), days, table_md, review_key)
        additional += render_debt_review(ticker, table_md, review_key)
    source = financials["sources"]
    urls = "\n\n".join(f"[SEC {r.Form} · filed {r.Filed}]({getattr(r, 'URL')})"
                       for r in source[["Form", "Filed", "Filing URL"]].drop_duplicates().rename(columns={"Filing URL":"URL"}).itertuples(index=False))
    detail = f"# ATLAS Credit\n\n## Financial Interpretation\n{scope}\n\n{commentary}\n\n## Credit metrics\n{table_md(metrics)}\n\n## Source filings\n{urls}"
    if conditional:
        detail += f"\n\n## Analyst scenario\n{conditional}"
    detail += additional
    st.download_button("Credit report Markdown", detail, f"ATLAS_{ticker}_credit.md")
    st.download_button("Credit metrics CSV", metrics.to_csv(index=False), f"ATLAS_{ticker}_credit.csv")
    st.download_button("SEC source trail CSV", source.to_csv(index=False), f"ATLAS_{ticker}_credit_sources.csv")
    brief_metrics = metrics.loc[
        metrics["Metric"].isin(("Revenue", "Operating EBITDA proxy", "Operating cash flow",
                                "Operating cash flow less cash PP&E", "Operating cash flow less broader cash investment",
                                "Gross leverage proxy", "Accrual interest coverage", "Eligible cash")),
        ["Metric", "Value", "Unit", "Evidence"]]
    for brief, title in ((True, "Executive Credit Brief"), (False, "Detailed Credit Research Report")):
        try:
            content = detail if not brief else f"# ATLAS Credit\n\n## Key findings\n{scope}\n\n{commentary}\n\n{conditional}\n\n## Selected metrics\n{table_md(brief_metrics)}\n\n## Source filings\n{urls}"
            pdf = build_research_pdf(content, company=financials["name"], ticker=ticker, source=mode,
                                     latest_session=period["end"], brief=brief, report_title=title)
        except ImportError:
            break
        st.download_button(title, pdf, f"ATLAS_{ticker}_{title.replace(' ', '_')}.pdf")
