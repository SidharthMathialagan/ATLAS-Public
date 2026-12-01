from atlas_config import sec_contact
from credit_workspace import render_credit
from datetime import date, timedelta
from pathlib import Path
import re

import pandas as pd
import streamlit as st
import yfinance as yf

from event_engine import run_event_study
from peer_comparison import UnsupportedPeerListing, compare_peers, peer_group, peer_markdown
from peer_discovery import discover_peers, manual_symbols, profile_qualifies, INDUSTRY_ETFS, MAX_PEERS
from market_sessions import check_event_prices, event_sessions, require_closed
from financial_engine import fetch_company, extract_financials
from risk_engine import apply_supplements, make_baseline, stress, reverse_stress
from valuation_engine import eps_snapshot, bridge
from scenario_engine import build_scenarios
from bank_financials import BANK_METRICS, INDUSTRIAL_RATIOS, empty_financial_record, issuer_type
from research_engine import executive_summary, latest_financial_label, plain_english_readouts, study_window, summary_markdown
from report_pdf import build_research_pdf
from atlas_report_formatter import polish_report, executive_brief, executive_pdf_record
from atlas_benchmark_sensitivity import (
    compare_benchmarks, benchmark_interpretation,
)
from atlas_terminal_ui import (
    inject_theme, sidebar_identity, sidebar_caption, sidebar_case, hero,
    casebar, section, kpis, statuses, workspace_card, footer,
    market_chart, contribution_chart, scenario_chart, headroom_chart,
    benchmark_sensitivity_chart,
)


# ATLAS | Corporate Event & Market Risk Engine
st.set_page_config(
    page_title="ATLAS | Financial Intelligence",
    page_icon="📊",
    layout="wide",
)

BASE_DIR = Path(__file__).resolve().parent
CACHED_DATA = BASE_DIR / "data" / "event_study_prices.csv"


@st.cache_data(ttl=900, show_spinner=False)
def fetch_market_prices(ticker, benchmark, start, end):
    """Retrieve adjusted daily closing prices from Yahoo Finance."""
    retrieved_at = pd.Timestamp.now(tz="UTC")
    series = []

    for symbol in (ticker, benchmark):
        history = yf.Ticker(symbol).history(
            start=start.isoformat(),
            end=end.isoformat(),
            auto_adjust=True,
        )
        if history.empty or "Close" not in history.columns:
            raise ValueError(f"Yahoo Finance returned no prices for {symbol}.")

        close = history["Close"].dropna().rename(symbol)
        if close.empty:
            raise ValueError(f"Yahoo Finance returned no closing prices for {symbol}.")

        close.index = pd.DatetimeIndex(close.index).tz_localize(None).normalize()
        close = close[~close.index.duplicated(keep="last")]
        series.append(close)

    prices = pd.concat(series, axis=1).sort_index()
    if prices.empty:
        raise ValueError("No matching trading dates were returned.")
    return prices, retrieved_at


@st.cache_data(ttl=900, show_spinner=False)
def fetch_valuation_closes(ticker, start, before, after):
    stock = yf.Ticker(ticker)
    history = stock.history(start=start.isoformat(),
                            end=(date.today()+timedelta(days=1)).isoformat(),
                            auto_adjust=False, actions=True)
    if history.empty or not {"Close", "Stock Splits"}.issubset(history.columns):
        raise ValueError("Closing prices or split history unavailable.")
    if stock.history_metadata.get("currency") != "USD":
        raise ValueError("Valuation currently requires USD share prices and USD EPS.")
    if history["Stock Splits"].isna().any() or history["Stock Splits"].ne(0).any():
        raise ValueError("Split detected or split history incomplete; manual share-basis reconciliation required.")
    history.index = pd.DatetimeIndex(history.index).tz_localize(None).normalize()
    return float(history.loc[pd.Timestamp(before), "Close"]), float(history.loc[pd.Timestamp(after), "Close"])


def load_saved_prices(ticker, benchmark, start, end):
    """Use the historical CSV we already created when Yahoo is unavailable."""
    if not CACHED_DATA.exists():
        raise ValueError("The saved historical CSV was not found.")

    prices = pd.read_csv(CACHED_DATA, index_col=0, parse_dates=True)
    missing = [symbol for symbol in (ticker, benchmark) if symbol not in prices.columns]
    if missing:
        raise ValueError(
            "The saved historical CSV does not contain: " + ", ".join(missing)
        )

    prices = prices[[ticker, benchmark]].sort_index()
    prices = prices.loc[
        (prices.index >= pd.Timestamp(start))
        & (prices.index < pd.Timestamp(end))
    ]
    if prices.empty:
        raise ValueError("The saved dataset has no data in the selected date range.")
    return prices


@st.cache_data(ttl=900, show_spinner=False)
def fetch_benchmark_history(symbol, start, end, *, require_volume=False):
    """Download one extra adjusted-close series for cross-benchmark robustness."""
    retrieved_at = pd.Timestamp.now(tz="UTC")
    history = yf.Ticker(symbol).history(
        start=start.isoformat(), end=end.isoformat(), auto_adjust=True
    )
    if history.empty or "Close" not in history:
        raise ValueError(f"No Yahoo Finance closing prices for {symbol}.")
    if require_volume:
        # A carried quote with no traded volume cannot establish a usable peer close.
        history = history.loc[history["Volume"].gt(0)] if "Volume" in history else history.iloc[:0]
    close = history["Close"].dropna().rename(symbol)
    close.index = pd.DatetimeIndex(close.index).tz_localize(None).normalize()
    close = close[~close.index.duplicated(keep="last")].sort_index()
    if close.empty:
        raise ValueError(f"No usable closing prices for {symbol}.")
    return close, retrieved_at


@st.cache_data(ttl=21600, show_spinner=False)
def fetch_peer_profile(symbol):
    data = yf.Ticker(symbol).get_info()
    fields = ("quoteType", "currency", "exchange", "industry", "industryKey", "sectorKey",
              "longBusinessSummary", "country", "marketCap")
    return {key: data.get(key) for key in fields}


@st.cache_data(ttl=21600, show_spinner=False)
def fetch_industry_candidates(industry):
    frame = yf.Industry(industry).top_companies
    if frame is None or frame.empty:
        raise ValueError("No industry candidates returned.")
    return tuple(symbol for symbol in frame.index if isinstance(symbol, str))


def fetch_traded_peer_history(symbol, start, end):
    return fetch_benchmark_history(symbol, start, end, require_volume=True)


def fetch_manual_peer_history(symbol, start, end):
    profile = fetch_peer_profile(symbol)
    if not profile.get("quoteType"):
        raise ValueError("Company profile unavailable.")
    if not profile_qualifies(profile):
        raise UnsupportedPeerListing(symbol)
    return fetch_traded_peer_history(symbol, start, end)


def load_benchmark_comparison(ticker, selected_benchmark, event_date, prices, window, sector_symbol=None):
    """Compare broad and relevant sector benchmarks on shared dates."""
    sector = (sector_symbol,) if sector_symbol else ()
    benchmarks = tuple(dict.fromkeys(("QQQ", "SPY", *sector, selected_benchmark)))
    fingerprint = (ticker, selected_benchmark, benchmarks, str(event_date), window,
                   str(prices.index[0]), str(prices.index[-1]), len(prices))
    saved = st.session_state.get("atlas_benchmark_comparison")
    if saved and saved.get("fingerprint") == fingerprint:
        return saved

    series = {ticker: prices[ticker], selected_benchmark: prices[selected_benchmark]}
    problems = []
    previous, sessions = event_sessions(event_date, window)
    start = prices.index[0].date()
    # Include the end date: yfinance's `end` argument is exclusive.
    end = prices.index[-1].date() + timedelta(days=1)
    for symbol in benchmarks:
        if symbol in series:
            continue
        try:
            close, retrieved_at = fetch_benchmark_history(symbol, start, end)
            series[symbol] = check_event_prices(
                close.to_frame(), previous, sessions, retrieved_at,
            )[symbol]
        except Exception as exc:
            problems.append(f"{symbol}: {exc}")

    try:
        result = compare_benchmarks(series, ticker, event_date, benchmarks=benchmarks, window=window)
    except (ValueError, KeyError, IndexError) as exc:
        problems.append(str(exc))
        result = None

    outcome = {"fingerprint": fingerprint, "comparison": result, "problems": problems}
    st.session_state["atlas_benchmark_comparison"] = outcome
    return outcome


def benchmark_comparison_csv(comparison):
    table = comparison["table"]
    if comparison["window"] == 1:
        table = table.assign(**{
            "Previous close date": comparison["previous_close"],
            "Event close date": comparison["event_last"],
        })
    return table.to_csv()


def render_benchmark_comparison(context, ticker, event_date):
    """Terminal-style robustness panel; raw calculations remain in event_engine."""
    section("02A", "Benchmark sensitivity", "Compare market-model CAR across broad and relevant sector benchmarks using shared dates.")
    for warning in context["problems"]:
        st.warning(f"Partial benchmark coverage: {warning}")
    comparison = context["comparison"]
    if comparison is None:
        st.info("Comparison unavailable for this run. Your primary event study above is unaffected.")
        return

    table = comparison["table"]
    suffix = "_1session" if comparison["window"] == 1 else ""
    st.dataframe(table.round(4), width="stretch")
    try:
        benchmark_sensitivity_chart(table, comparison["car_column"])
    except Exception:
        st.bar_chart(table[[comparison["car_column"]]])
    st.caption(benchmark_interpretation(comparison))
    st.caption(
        f"Shared sample: {comparison['aligned_rows']} price dates · "
        f"estimation {comparison['estimation_first']}–{comparison['estimation_last']} "
        f"({comparison['lookback']} sessions) · gap {comparison['gap_first']}–{comparison['gap_last']} "
        f"({comparison['gap']} sessions) · event {comparison['event_first']}–{comparison['event_last']} "
        f"({comparison['window']} sessions). All rows use a common fit sample. "
        f"{comparison.get('excluded_historical_returns', 0)} historical returns were skipped within the fitting span."
    )
    st.download_button("Download benchmark comparison (CSV)",
                       benchmark_comparison_csv(comparison),
                       f"ATLAS_{ticker}_{event_date}{suffix}_benchmark_sensitivity.csv", "text/csv")
    with st.expander("Inspect daily abnormal-return comparison"):
        st.dataframe(comparison["daily_abnormal"].round(4), width="stretch")


# ---------------------------------------------------------------------------
# Interface layer v1.0. The established analysis functions above are unchanged.
# ---------------------------------------------------------------------------

inject_theme()

NAV = ["Overview", "Market Intelligence", "Corporate Financials",
       "Valuation", "Risk Lab", "Research Reports", "Credit Intelligence"]

with st.sidebar:
    sidebar_identity()
    st.divider()
    sidebar_caption("RESEARCH WORKSPACES")
    page = st.radio("WORKSPACE", NAV, key="atlas_nav", label_visibility="collapsed")
    st.divider()
    sidebar_caption("NEW RESEARCH CASE")
    with st.form("atlas_analysis_form"):
        ticker = st.text_input("Company ticker", value="NVDA", help="US-listed stock symbol, such as NVDA or AMD.").strip().upper()
        benchmark = st.selectbox("Market benchmark", ["QQQ", "SOXX", "SPY"])
        market_today = pd.Timestamp.now(tz="America/New_York").date()
        event_date = st.date_input(
            "First event trading day", value=date(2026, 11, 18), max_value=market_today
        )
        sec_email = st.text_input(
            "SEC contact email",
            type="password",
            help="Required to retrieve SEC fundamentals. This is a contact address, not a password; ATLAS does not write it to its reports.",
        ).strip()
        window = st.selectbox("Event window", (3, 1),
                              format_func=lambda n: "1 session" if n == 1 else "3 sessions")
        submitted = st.form_submit_button("RUN ANALYSIS", type="primary", width="stretch")
    st.caption("SEC email unlocks company fundamentals, valuation and operating scenarios. Market analysis is available without SEC access.")

# Sidebar workspaces share a Streamlit page, so a rerun normally keeps the
# main pane's scroll position. Reset it only when the selected workspace changes.
previous_workspace = st.session_state.get("atlas_previous_workspace", page)
st.session_state["atlas_previous_workspace"] = page
if previous_workspace != page:
    st.html(f"""<script>
        // Workspace {NAV.index(page)}
        requestAnimationFrame(() => {{
            const main = document.querySelector('[data-testid="stMain"]');
            if (main) main.scrollTop = 0;
            window.scrollTo(0, 0);
        }});
    </script>""", unsafe_allow_javascript=True)

hero()

if submitted:
    st.session_state.pop("analysis", None)
    st.session_state.pop("atlas_benchmark_comparison", None)
    st.session_state.pop("atlas_peer_comparison", None)
    st.session_state.pop("atlas_peer_suggestions", None)
    st.session_state.pop("atlas_peer_override", None)
    if not ticker:
        st.error("Please enter a company ticker.")
        st.stop()
    if ticker == benchmark:
        st.error("Choose different symbols for the company and benchmark.")
        st.stop()

    try:
        previous, sessions = event_sessions(event_date, window)
        require_closed(sessions[:1])
    except ValueError as exc:
        st.error(str(exc))
        st.stop()

    # Includes at least 150 estimation days plus a 20-day gap.
    start = event_date - timedelta(days=600)
    # Yahoo's end parameter is exclusive; do not request beyond tomorrow.
    end = min(sessions[-1].date(), market_today) + timedelta(days=1)

    with st.spinner("ATLAS is retrieving market data and running the analysis..."):
        try:
            prices, retrieved_at = fetch_market_prices(ticker, benchmark, start, end)
            data_source = "Yahoo Finance (live retrieval via yfinance)"
            retrieval_message = None
        except Exception as exc:
            retrieval_message = str(exc)
            try:
                prices = load_saved_prices(ticker, benchmark, start, end)
                retrieved_at = None
                data_source = "Saved local historical dataset (fallback)"
            except Exception as fallback_exc:
                st.error("ATLAS could not retrieve the requested market data.")
                st.write(f"Yahoo Finance: {retrieval_message}")
                st.write(f"Local fallback: {fallback_exc}")
                st.stop()

        try:
            prices = check_event_prices(prices, previous, sessions, retrieved_at)
            study = run_event_study(
                prices, ticker, benchmark, event_date,
                lookback=150, gap=20, window=window,
            )
        except (ValueError, KeyError, IndexError) as exc:
            st.error(f"Event study could not run: {exc}")
            if window == 3:
                try:
                    check_event_prices(prices, previous, sessions[:1], retrieved_at)
                except ValueError:
                    pass
                else:
                    st.info("The first session is available. Select 1 session and run the analysis again.")
            st.stop()

    # Fundamentals use filing dates through the last session of the event window.
    # Date-level cutoff is not an intraday availability guarantee.
    cutoff = study["daily_results"].index[-1].date()
    financials = None
    financial_error = None
    valuation = None
    valuation_error = "Fundamentals required for valuation."
    company_data = None
    try:
        sec_email = sec_contact(sec_email)
    except ValueError as exc:
        financial_error = str(exc)
    if sec_email:
        with st.spinner("ATLAS is retrieving SEC financial disclosures..."):
            try:
                company_data = fetch_company(ticker, sec_email, cutoff=cutoff)
                financials = apply_supplements(
                    extract_financials(company_data, cutoff),
                    BASE_DIR / "verified_financials.csv",
                )
            except Exception as exc:
                # Never include the contact email in output/error reports.
                financial_error = str(exc).replace(sec_email, "[contact hidden]")
    else:
        financial_error = financial_error or "Configure the local SEC operator contact or enter it for this session."

    if financials is None:
        fallback = empty_financial_record(ticker, cutoff.isoformat())
        if fallback is not None:
            candidate = apply_supplements(fallback, BASE_DIR / "verified_financials.csv")
            if not candidate["table"].empty:
                financials = candidate
                financials["verified_fallback"] = True

    if financials is not None and company_data is not None:
        with st.spinner("ATLAS is building the historical valuation bridge..."):
            try:
                previous_close = prices.index[prices.index.get_loc(pd.Timestamp(event_date))-1].date()
                # Conservative date-only point-in-time rule: exclude same-day filings
                # at both endpoints, since filing time may be after the closing price.
                prior_eps = eps_snapshot(company_data, previous_close-timedelta(days=1), BASE_DIR / "verified_financials.csv", email=sec_email)
                final_eps = eps_snapshot(company_data, cutoff-timedelta(days=1), BASE_DIR / "verified_financials.csv", email=sec_email)
                p0,p1 = fetch_valuation_closes(ticker, min(prior_eps['start'], final_eps['start']), previous_close, cutoff)
                valuation = (bridge(p0,p1,prior_eps['eps'],final_eps['eps']),prior_eps,final_eps,previous_close,cutoff)
                valuation_error = None
            except Exception as exc:
                valuation_error = str(exc).replace(sec_email, "[contact hidden]")

    study["price_retrieved_at"] = retrieved_at
    st.session_state["analysis"] = (ticker, benchmark, event_date, prices, study,
                                     data_source, retrieval_message, financials, financial_error, cutoff, valuation, valuation_error)


if submitted and "analysis" in st.session_state:
    st.session_state.pop("atlas_risk_config", None)
    st.success("ATLAS analysis completed.")


def market_return_outputs(prices, ticker, benchmark, event_date, cutoff):
    """Return from the close before the event through the selected final close."""
    event_ts = pd.Timestamp(event_date)
    event_row = prices.index.get_loc(event_ts)
    before = prices.iloc[event_row - 1]
    after = prices.loc[pd.Timestamp(cutoff)]
    returns = (after / before - 1) * 100
    relative = float(returns[ticker] - returns[benchmark])
    return returns, relative


def daily_abnormal_frame(study, ticker):
    daily = study["daily_results"][[ticker, "Expected", "Abnormal", "CAR_pp"]].copy()
    daily[[ticker, "Expected", "Abnormal"]] *= 100
    daily.columns = ["Actual Return (%)", "Expected Return (%)",
                     "Abnormal Return (pp)", "Cumulative AR (pp)"]
    return daily


def financial_display_frame(financials, kind=None):
    raw = financials["table"]
    display = raw.copy()
    if kind in ("Bank", "Other financial institution"):
        display = display.drop(columns=list(INDUSTRIAL_RATIOS), errors="ignore")
    for column in display.columns:
        if not column.endswith(("(%)", "(x)")) and column != "Diluted EPS":
            display[column] = display[column] / 1e9
    display.columns = [
        column if column.endswith(("(%)", "(x)")) else
        (column + " ($/share)" if column == "Diluted EPS" else column + " ($bn)")
        for column in display.columns
    ]
    return display


def render_key_financial_metrics(financials, ticker):
    label = latest_financial_label(financials)
    if label is None:
        return
    table = financials["table"]
    prior_label = label.replace(" / Latest", " / Prior year")
    prior = table.loc[prior_label] if prior_label in table.index else {}
    source_rows = financials["sources"]
    period = financials["periods"][label]
    st.markdown("### Key Financial Metrics")
    st.caption(f"{label} · {period['start']} to {period['end']} · {period['form']} filed {period['filed']}")
    metrics = BANK_METRICS if issuer_type(ticker, financials) in ("Bank", "Other financial institution") else (
        "Revenue", "Gross margin (%)", "Operating income", "Net income", "Operating cash flow",
        "Capital expenditure", "Cash and equivalents", "Current ratio (x)", "Debt / equity (x)",
    )
    rows = []
    for metric in metrics:
        now, before = table.loc[label].get(metric), prior.get(metric)
        is_percent, is_ratio = metric.endswith("(%)"), metric.endswith("(x)")
        def display(value):
            if pd.isna(value):
                return "Unavailable"
            if is_percent:
                return f"{value:.2f}%"
            if is_ratio:
                return f"{value:.2f}×"
            return f"${value / 1e9:,.2f}bn"
        comparable = pd.notna(now) and pd.notna(before)
        change = (f"{now - before:+.2f} pp" if is_percent else f"{now - before:+.2f}×" if is_ratio
                  else f"{(now / before - 1) * 100:+.1f}%" if before > 0 else "Unavailable") if comparable else "Unavailable"
        urls = source_rows.loc[(source_rows["Period"] == label) & (source_rows["Metric"] == metric), "Filing URL"].dropna() if {"Period", "Metric", "Filing URL"} <= set(source_rows.columns) else []
        rows.append({"Metric": metric, "Current": display(now), "Prior year": display(before),
                     "Change": change, "Evidence": "Available" if pd.notna(now) else "Missing",
                     "Filing": next(iter(urls), None)})
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch",
                 column_config={"Filing": st.column_config.LinkColumn("Source", display_text="SEC filing")})


def render_financial_periods(financials, ticker):
    kind = issuer_type(ticker, financials)
    display = financial_display_frame(financials, kind)
    st.caption(kind)
    if financials.get("verified_fallback"):
        st.info("Showing verified SEC earnings-exhibit data from the local source register. Automated financial statements are unavailable.")
    elif kind in ("Bank", "Other financial institution"):
        st.caption("Reported cash-flow and balance-sheet figures are provided for reference. Industrial ratios are withheld.")
    st.caption(f"Reporting entity: {financials['name']}")
    for period_kind in ("Earnings release", "Quarterly", "Annual"):
        labels = [x for x in display.index if x.startswith(period_kind + " /")]
        if not labels:
            if period_kind != "Earnings release":
                st.info(f"No comparable {period_kind.lower()} periods available.")
            continue
        st.markdown(f"#### {period_kind} financials")
        for label in labels:
            p = financials["periods"][label]
            st.caption(f"{label}: {p['start']} to {p['end']} · {p['form']} filed {p['filed']}")
        st.dataframe(display.loc[labels].T.round(3), width="stretch")
    st.caption(
        "Missing is unavailable, not zero. SEC source trails identify XBRL tags, filing dates "
        "and verified manual supplements. Earnings-release financials are unaudited and "
        "shown separately from 10-Q statements. Quarterly income figures are standalone; "
        "cash flows may be reconstructed from comparable YTD values and Q4 diluted EPS "
        "is not derived by subtraction. Quarterly balance sheets are point-in-time. "
        "Comparative figures are drawn from the selected eligible filings."
    )


def risk_context(financials, ticker, cutoff, interactive=False):
    """Compute identical risk-engine results on every page; show controls only in Risk Lab.

    Settings are held separately from Streamlit widget keys so navigation preserves them.
    """
    if issuer_type(ticker, financials) in ("Bank", "Other financial institution"):
        return None, "Risk Lab covers non-financial operations. Review asset quality, provisions, deposit stability, funding mix, rate sensitivity, regulatory capital and liquidity."
    if financials is None:
        return None, "No SEC financial baseline. Run with an SEC contact email."

    raw = financials["table"]
    choices = [x for x in ("Earnings release / Latest", "Quarterly / Latest", "Annual / Latest") if x in raw.index]
    if not choices:
        return None, "The retrieved filings contain no supported latest-period baseline."

    config = dict(st.session_state.get("atlas_risk_config") or {})
    selected = config.get("selected", choices[0])
    if selected not in choices:
        selected = choices[0]

    if interactive:
        selected = st.selectbox("Financial baseline", choices,
                                index=choices.index(selected), key="risk_baseline_ui")
    config["selected"] = selected
    period = financials["periods"][selected]
    try:
        baseline = make_baseline(raw.loc[selected])
    except ValueError as exc:
        return None, str(exc)

    decline = int(config.get("decline", 20))
    compression = float(config.get("compression", 5.0))
    variable = int(config.get("variable", 0))
    incremental = float(config.get("incremental", 0.0))
    coverage_target = float(config.get("coverage_target", 2.0))

    if interactive:
        st.caption(f"Baseline: {period['start']} to {period['end']} · {period['form']} filed {period['filed']}. All amounts use this same period.")
        m1, m2, m3 = st.columns(3)
        m1.metric("Revenue (USD bn)", f"{baseline['revenue']/1e9:,.2f}")
        m2.metric("Gross margin", f"{baseline['gross_margin']:.2%}")
        m3.metric("Operating expenses (USD bn)", f"{baseline['opex']/1e9:,.2f}")
        st.markdown("#### Scenario assumptions")
        decline = st.slider("Revenue decline (%)", 0, 100, decline, key="risk_decline_ui")
        compression = st.slider("Gross margin compression (percentage points)",
                                0.0, 100.0, compression, step=0.5, key="risk_compression_ui")
        variable = st.slider("Operating expenses variable with revenue (%)", 0, 100, variable,
                             help="The remainder of operating expenses stays fixed. This split is an assumption, not a company disclosure.",
                             key="risk_variable_ui")
        if baseline["interest"] is not None:
            incremental = st.number_input("Additional interest expense for this period (USD bn)",
                                          min_value=0.0, value=incremental, step=0.1,
                                          key="risk_incremental_ui")
            if baseline["interest"] + incremental * 1e9 > 0:
                coverage_target = st.number_input("Illustrative minimum interest coverage (x)",
                                                  min_value=0.1, value=max(0.1, coverage_target),
                                                  step=0.5, key="risk_coverage_ui")
        else:
            st.info("Interest expense is unavailable for this financial period. Interest coverage calculations are disabled; missing is not zero.")

    config.update(selected=selected, decline=decline, compression=compression,
                  variable=variable, incremental=incremental, coverage_target=coverage_target)
    st.session_state["atlas_risk_config"] = config

    actual_target = None
    if baseline["interest"] is not None and baseline["interest"] + incremental * 1e9 > 0:
        actual_target = coverage_target
    else:
        incremental = 0.0

    base = stress(baseline, 0, 0, variable)
    shocked = stress(baseline, decline, compression, variable, incremental * 1e9)
    breakeven = reverse_stress(baseline, compression, variable)
    coverage_result = None
    if actual_target is not None:
        threshold_income = actual_target * (baseline["interest"] + incremental * 1e9)
        coverage_result = reverse_stress(baseline, compression, variable, threshold_income)

    scenarios, matrix, curve = build_scenarios(
        baseline, decline, compression, variable, incremental * 1e9, actual_target
    )
    summary = dict(base=base, shocked=shocked, breakeven=breakeven,
                   scenarios=scenarios, period=period, selected=selected,
                   decline=decline, compression=compression, variable=variable,
                   incremental_interest=incremental * 1e9, coverage_target=actual_target,
                   coverage_result=coverage_result)
    return dict(summary=summary, baseline=baseline, period=period, selected=selected,
                decline=decline, compression=compression, variable=variable,
                incremental=incremental, coverage_target=actual_target,
                base=base, shocked=shocked, breakeven=breakeven,
                coverage_result=coverage_result, scenarios=scenarios, matrix=matrix,
                curve=curve), None


def render_plain_english(body, key="atlas_plain_english"):
    with st.expander("Understand the Metrics", expanded=False):
        st.markdown(body)


def render_readout(body, plain, title="What the move means", *, key="atlas_readout", plain_key="atlas_plain_english"):
    with st.container(key=key, border=True):
        st.markdown("### Financial Interpretation")
        st.markdown(body)
    if plain:
        render_plain_english(plain, key=plain_key)


def peer_csv(comparison):
    return comparison["table"].assign(
        **{"Peer group": comparison["group"], "Selection method": comparison.get("method", "Curated override"),
           "Selection sources": " | ".join(comparison.get("links", {}).values()), "Previous close date": comparison["start"],
           "Event close date": comparison["end"], "Event sessions": comparison["window"]}
    ).to_csv(index=False)


def peer_settings(ticker, benchmark, suggested):
    pending = st.session_state.get("atlas_peer_override") or {}
    proposed = list(suggested["peers"])
    with st.expander("Choose competitors", expanded=not proposed):
        st.caption(suggested["note"])
        for symbol in proposed:
            st.markdown(f"**{symbol}** · {suggested['peers'][symbol]}")
        with st.form("atlas_peer_form"):
            keep = st.multiselect("Suggested tickers to include", proposed,
                                  default=pending.get("keep", proposed))
            entered = st.text_input("Add US-listed tickers", value=pending.get("entered", ""),
                                    placeholder="e.g. WDC, STX", help="Separate tickers with commas. Clear a ticker to remove it.")
            include_sector = st.checkbox("Include suggested sector ETF", value=pending.get("include_sector", True),
                                         disabled=suggested["sector"] is None)
            submitted = st.form_submit_button("Apply comparisons")
        if submitted:
            reserved = {ticker, benchmark, "QQQ", "SPY", "SOXX", "XLF", "XRT", "XLE"}
            reserved.update(symbol for symbol, _ in INDUSTRY_ETFS.values())
            manual, issues = manual_symbols(entered, reserved)
            manual = [symbol for symbol in manual if symbol not in keep]
            if len(keep) + len(manual) > MAX_PEERS:
                issues.append(f"Select at most {MAX_PEERS} peers, including manual additions.")
            for issue in issues:
                st.warning(issue)
            if not issues:
                if keep == proposed and not entered.strip() and include_sector:
                    st.session_state.pop("atlas_peer_override", None)
                else:
                    st.session_state["atlas_peer_override"] = {
                        "keep": keep, "manual": manual, "entered": entered,
                        "include_sector": include_sector,
                    }
                st.session_state.pop("atlas_peer_comparison", None)


def active_peer_selection(suggested, override):
    if override is None:
        return suggested
    selected = {symbol: suggested["peers"][symbol] for symbol in override["keep"] if symbol in suggested["peers"]}
    for symbol in override["manual"]:
        selected[symbol] = suggested["peers"].get(
            symbol, "User-selected comparator. Confirm overlapping businesses or document the reason for including it.")
    return {**suggested, "peers": selected, "method": "User-adjusted selection",
            "manual": tuple(override["manual"]),
            "sector": suggested["sector"] if override["include_sector"] else None}


def render_peers(comparison, message, suggested, ticker, event_date, window):
    st.subheader("Competitor comparison")
    if suggested and suggested.get("context"):
        with st.expander("Other operating comparisons"):
            for name, detail in suggested["context"].items():
                st.markdown(f"**{name}** · {detail}")
            for name, url in suggested["links"].items():
                st.markdown(f"[{name}]({url})")
    if comparison is None:
        st.info(message)
        return
    st.caption(f"{comparison['group']} · {comparison['method']} · Adjusted closing prices from "
               f"{comparison['start']} to {comparison['end']} · Yahoo Finance")
    st.dataframe(comparison["table"].round(2), hide_index=True, width="stretch")
    if comparison.get("links") and not (suggested and suggested.get("context")):
        with st.expander("Peer selection sources"):
            for name, url in comparison["links"].items():
                st.markdown(f"[{name}]({url})")
    render_readout(
        "The spread subtracts the comparison's adjusted return from the selected stock's adjusted return over identical US sessions. "
        "Abnormal return comes from the separate fitted benchmark model. The peer list reflects current classifications.",
        None, "What the peer comparison shows",
        key="atlas_readout_peers", plain_key="atlas_plain_english_peers",
    )
    st.download_button("Download peer comparison (CSV)", peer_csv(comparison),
                       f"ATLAS_{ticker}_{event_date}_{window}session_peers.csv", "text/csv")


def render_market(study, prices, ticker, benchmark, event_date, cutoff, returns, relative, readout, plain):
    st.subheader("Event-window performance")
    m1, m2, m3 = st.columns(3)
    m1.metric(f"{ticker} return", f"{returns[ticker]:+.2f}%")
    m2.metric(f"{benchmark} return", f"{returns[benchmark]:+.2f}%")
    m3.metric("Benchmark-relative return", f"{relative:+.2f} pp")
    window = study_window(study)
    suffix = "_1session" if window == 1 else ""
    st.caption(f"From the close before {event_date} through the final event close on {cutoff}.")
    st.divider()
    st.subheader("Market-model event study")
    a, b, c, d = st.columns(4)
    a.metric("Estimated beta", f"{study['beta']:.4f}",
             help="How strongly the stock tended to respond to benchmark moves during the fitting period.")
    b.metric("Model R²", f"{study['r_squared']:.2%}",
             help="The share of day-to-day variation in the stock return explained by the fitted model in the historical sample.")
    c.metric(f"{window}-session CAR", f"{study['car_pp']:+.2f} pp")
    rank = f"{study['lower_count']} / {study['historical_windows']}" if study["historical_windows"] else "Unavailable"
    d.metric("Historical windows ≤ CAR", rank)
    st.caption(f"Daily alpha {study['alpha_daily_pct']:+.4f}% · 150 valid estimation returns · "
               f"20 scheduled sessions excluded · {window}-session event. "
               f"{study.get('excluded_historical_returns', 0)} returns skipped inside the estimation span.")
    st.caption("The historical count describes this fitting sample. Establishing what caused the move requires separate evidence.")
    render_readout(readout, plain)
    st.markdown("#### Daily abnormal returns")
    st.dataframe(daily_abnormal_frame(study, ticker).round(2), width="stretch")
    st.divider()
    st.subheader("Relative market trajectory")
    chart_prices = prices.loc[
        (prices.index >= pd.Timestamp(event_date) - pd.Timedelta(days=75)) &
        (prices.index <= pd.Timestamp(cutoff))
    ]
    if len(chart_prices) > 1:
        performance = (chart_prices / chart_prices.iloc[0] - 1) * 100
        try:
            market_chart(performance)
        except Exception:
            # Keep core data visible if Altair is unavailable or incompatible.
            st.line_chart(performance)
        st.caption("Cumulative change (%) rebased to the first displayed closing price; not an event attribution chart.")
    else:
        st.info("Insufficient historical observations for the selected chart period.")
    st.download_button("Download market prices (CSV)", prices.to_csv().encode("utf-8"),
                       f"ATLAS_{ticker}_{benchmark}_prices.csv", "text/csv")
    st.download_button("Download abnormal returns (CSV)",
                       daily_abnormal_frame(study, ticker).to_csv().encode("utf-8"),
                       f"ATLAS_{ticker}_{event_date}{suffix}_abnormal_returns.csv", "text/csv")


def render_valuation(valuation, valuation_error, ticker):
    st.subheader("Earnings vs. multiple: price-return bridge")
    st.caption("Point-in-time four-quarter GAAP diluted EPS approximation using standalone quarters, SEC disclosures and verified supplements where available. Same-day filings excluded at both price endpoints; no analyst forecast or fair-value calculation.")
    if valuation is None:
        st.info(f"Valuation unavailable for this case: {valuation_error}")
        return

    val, prior_eps, final_eps, before_date, after_date = valuation
    st.caption(f"Closing prices: {before_date} to {after_date}. Eligible disclosures through {prior_eps['cutoff']} and {final_eps['cutoff']}. Yahoo Finance Close excludes dividend adjustments but is split-adjusted; split checks applied.")
    m1, m2, m3 = st.columns(3)
    m1.metric("Trailing EPS change", f"{val['eps_change_pct']:+.2f}%")
    m2.metric("Trailing P/E change", f"{val['multiple_change_pct']:+.2f}%")
    m3.metric("Share-price change", f"{val['price_change_pct']:+.2f}%")
    comparison = pd.DataFrame(
        {"Before event": [val['price_before'], val['eps_before'], val['pe_before']],
         "After event": [val['price_after'], val['eps_after'], val['pe_after']]},
        index=["Closing price (USD)", "Four-quarter EPS (USD/share)", "Trailing P/E approximation (x)"]
    )
    st.dataframe(comparison.round(3), width="stretch")
    st.markdown("#### Exact symmetric price attribution")
    effects = pd.DataFrame(
        {"Contribution (pp)": [val['earnings_effect_pp'], val['multiple_effect_pp']]},
        index=["Reported EPS effect", "Valuation multiple effect"]
    )
    try:
        contribution_chart(effects)
    except Exception:
        st.bar_chart(effects)
    st.dataframe(effects.round(2), width="stretch")
    st.caption("This is an accounting identity, not proof of investor motives or causal drivers. EPS/multiple interaction is split equally. Summed quarterly diluted EPS approximates trailing EPS because weighted-average shares and rounding can differ; share basis must be reviewed.")
    eps_trail = pd.concat([prior_eps["quarters"].assign(Snapshot="Before event"),
                           final_eps["quarters"].assign(Snapshot="After event")],
                          ignore_index=True)
    with st.expander("Inspect every EPS input and filing"):
        st.dataframe(eps_trail, width="stretch")
    a, b = st.columns(2)
    with a:
        st.download_button("Download valuation bridge (CSV)", pd.DataFrame([val]).to_csv(index=False),
                           f"ATLAS_{ticker}_valuation.csv", "text/csv")
    with b:
        st.download_button("Download EPS source trail (CSV)", eps_trail.to_csv(index=False),
                           f"ATLAS_{ticker}_eps_sources.csv", "text/csv")


def render_risk(risk, ticker, cutoff):
    st.subheader("Selected stress vs. reported baseline")
    tab = pd.DataFrame({"Baseline": risk["base"], "Selected stress": risk["shocked"]})
    display = tab.copy()
    display.index = [x if x.endswith(("(%)", "(x)")) else x + " ($bn)" for x in display.index]
    for metric in display.index:
        if metric.endswith("($bn)"):
            display.loc[metric] = display.loc[metric] / 1e9
    st.dataframe(display.round(3), width="stretch")
    st.caption("This is a static same-period operating sensitivity, not a liquidity forecast, covenant test or default-probability estimate. No tax, working capital, debt maturities or management actions are modelled.")
    st.divider()
    st.subheader("Reverse stress testing")
    br = risk["breakeven"]
    if br["decline_pct"] is not None:
        st.metric("Revenue decline to operating break-even", f"{br['decline_pct']:.2f}%")
    # A solver status of "Threshold reached" means a crossing exists in the
    # simulated range. Compare it with the selected stress before describing it.
    if br["decline_pct"] is not None:
        gap_to_threshold = br["decline_pct"] - risk["decline"]
        if gap_to_threshold > 1e-8:
            st.caption(f"Selected {risk['decline']:g}% decline remains {gap_to_threshold:.2f} percentage "
                       "points below the modelled operating break-even threshold. "
                       "The selected scenario has NOT reached break-even.")
        elif gap_to_threshold < -1e-8:
            st.caption(f"Selected {risk['decline']:g}% decline is {-gap_to_threshold:.2f} "
                       "percentage points beyond the modelled break-even threshold.")
        else:
            st.caption("The selected stress reaches the modelled operating break-even threshold.")
    else:
        st.caption(br["status"] + ". No operating break-even crossing was calculated within the modelled range.")
    st.caption("Conditional on selected gross margin and cost assumptions; not a default or insolvency threshold.")
    cr = risk["coverage_result"]
    if cr is not None:
        if cr["decline_pct"] is not None:
            st.metric(f"Decline to {risk['coverage_target']:.1f}× illustrative coverage",
                      f"{cr['decline_pct']:.2f}%")
        if cr["decline_pct"] is not None:
            cover_gap = cr["decline_pct"] - risk["decline"]
            if cover_gap > 1e-8:
                st.caption(f"Selected revenue decline is {cover_gap:.2f} percentage points below "
                           "the modelled interest-coverage threshold.")
            elif cover_gap < -1e-8:
                st.caption(f"Selected revenue decline exceeds the modelled coverage threshold "
                           f"by {-cover_gap:.2f} percentage points.")
            else:
                st.caption("Selected revenue decline is at the modelled coverage threshold.")
        else:
            st.caption(cr["status"])
        st.caption("Illustrative analytical threshold, not a verified loan covenant.")
    st.divider()
    st.subheader("Multi-scenario operating resilience")
    st.caption("Illustrative presets, not probability-weighted forecasts. Selected variable-cost and incremental-interest assumptions apply to every stressed scenario. Dollar values are in USD billions for the chosen financial period.")
    scenarios = risk["scenarios"]
    scenario_display = scenarios.copy()
    amounts = ["Revenue", "Gross profit", "Operating expenses", "Operating income", "Interest expense", "Incremental interest (USD)"]
    for col in amounts:
        scenario_display[col] = pd.to_numeric(scenario_display[col], errors="coerce") / 1e9
    scenario_display = scenario_display.rename(columns={
        m: ("Incremental interest ($bn)" if m == "Incremental interest (USD)" else m + " ($bn)")
        for m in amounts
    })
    visible = ["Revenue decline (%)", "Margin compression (pp)", "Revenue ($bn)",
               "Operating income ($bn)", "Operating margin (%)", "Interest coverage (x)"]
    st.dataframe(scenario_display[visible].round(2), width="stretch")
    try:
        scenario_chart(scenario_display)
    except Exception:
        st.bar_chart(scenario_display[["Operating income ($bn)"]])
    st.download_button("Download all scenarios (CSV, original USD)", scenarios.to_csv(),
                       f"ATLAS_{ticker}_{cutoff}_scenarios.csv", "text/csv")

    st.divider()
    st.subheader("Operating-profit sensitivity matrix")
    st.caption("Rows: gross-margin compression (pp). Columns: revenue decline (%). Values: same-period operating income (USD bn). Interest expense does not affect operating income.")
    matrix = risk["matrix"]
    matrix_display = (matrix / 1e9).rename(index=lambda x: f"{x:g} pp", columns=lambda x: f"{x:g}%")

    def cell_style(value):
        if abs(value) < 1e-9:
            return "background-color: #E2E8F0; color: #172033"
        if value < 0:
            return "background-color: #FEE2E2; color: #991B1B"
        return "background-color: #DCFCE7; color: #14532D"

    styled = matrix_display.style.format("{:.2f}")
    styled = styled.map(cell_style) if hasattr(styled, "map") else styled.applymap(cell_style)
    st.dataframe(styled, width="stretch")
    st.download_button("Download sensitivity matrix (CSV, original USD)", matrix.to_csv(),
                       f"ATLAS_{ticker}_{cutoff}_sensitivity.csv", "text/csv")

    st.divider()
    st.subheader("Financial headroom")
    st.caption(f"Revenue declines from 0% to 100%, at {risk['compression']:g} pp gross-margin compression and {risk['variable']:g}% variable operating expenses.")
    curve = risk["curve"]
    curve_display = curve[["Operating income", "Operating income without margin compression", "Operating break-even"]] / 1e9
    curve_display.columns = ["Stressed operating income (USD bn)",
                             "Operating income at baseline margin (USD bn)",
                             "Break-even (USD bn)"]
    try:
        headroom_chart(curve_display)
    except Exception:
        st.line_chart(curve_display)
    if br["status"].startswith("Already"):
        st.warning("Already at or below the selected operating threshold with no revenue decline.")
    elif br["decline_pct"] is not None:
        remaining = br["decline_pct"] - risk["decline"]
        if remaining > 1e-8:
            st.metric("Additional decline to break-even (pp of baseline revenue)", f"{remaining:.2f} pp")
        elif abs(remaining) <= 1e-8:
            st.info("Selected decline equals the modelled break-even threshold.")
        else:
            st.warning("Selected scenario is beyond the modelled operating break-even threshold.")
    else:
        st.info("No operating break-even crossing within the modelled 0–100% range.")
    if "Coverage threshold (x)" in curve.columns:
        st.markdown("#### Interest coverage headroom")
        st.line_chart(curve[["Interest coverage (x)", "Coverage threshold (x)"]])
        st.caption("An analytical threshold, not a verified debt covenant.")
    else:
        st.info("Interest coverage sensitivity is unavailable; missing expense is not zero.")
    st.download_button("Download headroom curves (CSV, original USD)", curve.to_csv(),
                       f"ATLAS_{ticker}_{cutoff}_headroom.csv", "text/csv")


def integrated_markdown(ticker, benchmark, event_date, cutoff, prices, study,
                        returns, relative, source, financials, valuation, risk, summary_text,
                         benchmark_comparison=None, peer_comparison=None, peer_message=None, plain_readouts=None, risk_error=None):
    window = study_window(study)
    report = [
        f"# ATLAS | {ticker} Integrated Research Report",
        f"Generated for first event trading day {event_date} · {window}-session window ending {cutoff} · filing cutoff {cutoff}",
        "", "## Executive research summary", summary_text,
        "", "## Market intelligence",
        f"Benchmark: {benchmark}; price data source: {source}",
        f"Price history: {prices.index[0]:%Y-%m-%d} to {prices.index[-1]:%Y-%m-%d}",
        f"Market price retrieval (UTC): {study.get('price_retrieved_at') or 'Saved archive, retrieval time unavailable'}",
        f"{ticker} {window}-session return: {returns[ticker]:+.2f}%",
        f"{benchmark} {window}-session return: {returns[benchmark]:+.2f}%",
        f"Benchmark-relative return: {relative:+.2f} percentage points",
        f"Alpha (% per session): {study['alpha_daily_pct']:+.4f}%",
        f"Beta: {study['beta']:.4f}",
        f"R-squared: {study['r_squared']:.2%}",
        f"{window}-session CAR: {study['car_pp']:+.2f} percentage points",
        f"Historical windows at/below CAR: {study['lower_count']}/{study['historical_windows']}",
        f"Model: 150 valid returns before the 20 scheduled-session exclusion gap, followed by the {window}-session event window. "
        "Each return uses two consecutive closes. Historical multi-session comparisons use uninterrupted windows.",
        f"Skipped historical returns in fitting span: {study.get('excluded_historical_returns', 0)}",
        "Historical rarity is not a p-value; the event's cause is not established.",
    ]
    dates = study.get("estimation_dates")
    if dates is not None:
        report.append(f"Estimation span: {dates[0].date()} to {dates[-1].date()}")
    report.extend(["", "## Daily event returns",
                   "| Session | Actual (%) | Expected (%) | Abnormal (pp) | Running CAR (pp) |",
                   "| --- | ---: | ---: | ---: | ---: |"])
    daily = daily_abnormal_frame(study, ticker)
    for session, row in daily.iterrows():
        values = " | ".join(f"{value:+.2f}" for value in row)
        report.append(f"| {session.date()} | {values} |")
    if benchmark_comparison is not None:
        comp = benchmark_comparison
        comp_table = comp["table"]
        report.extend([
            "", "## Benchmark sensitivity",
            f"| Benchmark | Beta | R² | Relative return | {window}-session CAR | Historical windows ≤ CAR |",
            "| --- | ---: | ---: | ---: | ---: | ---: |",
        ])
        for symbol, row in comp_table.iterrows():
            report.append(
                f"| {symbol} | {row['Beta']:.4f} | {row['R² (%)']:.2f}% | "
                f"{row['Relative return (pp)']:+.2f} pp | {row[comp['car_column']]:+.2f} pp | "
                f"{int(row['Historical windows ≤ CAR'])}/{int(row['Historical windows total'])} |"
            )
        report.extend([
            "", f"Matched estimation dates: {comp['estimation_first']} to {comp['estimation_last']} "
            f"({comp['lookback']} valid returns); {comp['gap']}-session exclusion gap; "
            f"event window {comp['event_first']} to {comp['event_last']}. "
            "Each sensitivity fit uses the common sample across included benchmarks. "
            "The primary two-symbol study can use different dates when the common sample has gaps.",
            "", "**Interpretation:** " + benchmark_interpretation(comp),
        ])

    if peer_comparison is not None or peer_message:
        report.extend(["", "## Automatic peer comparison",
                       peer_markdown(peer_comparison) if peer_comparison else peer_message])

    if financials is not None:
        report.extend(["", "## Corporate financial intelligence",
                       "Values in USD except EPS (USD/share), percentages and ratios. Missing is unavailable."])
        for label, row in financials["table"].iterrows():
            if issuer_type(ticker, financials) in ("Bank", "Other financial institution"):
                row = row.drop(labels=list(INDUSTRIAL_RATIOS), errors="ignore")
            p = financials["periods"][label]
            report.append(f"### {label} · {p['start']} to {p['end']} · {p['form']} filed {p['filed']}")
            for name, value in row.items():
                report.append(f"- {name}: " + (f"{value:,.6g}" if pd.notna(value) else "Unavailable"))
        report.append("### Filing URLs")
        for url in financials["sources"]["Filing URL"].dropna().unique():
            report.append(f"- {url}")
    else:
        report.extend(["", "## Corporate financial intelligence", "Unavailable in this run."])

    report.extend(["", "## Valuation decomposition"])
    if valuation is not None:
        val, before_eps, after_eps, before_date, after_date = valuation
        report.append(f"Price endpoints {before_date} to {after_date}. EPS disclosure cutoffs {before_eps['cutoff']} and {after_eps['cutoff']}.")
        for key, value in val.items():
            report.append(f"- {key}: {value:.6g}")
        report.append("Symmetric exact price-identity decomposition, not proof of motives or implied fair value.")
        eps_rows = pd.concat([before_eps["quarters"].assign(Snapshot="Before event"),
                              after_eps["quarters"].assign(Snapshot="After event")], ignore_index=True)
        for _, record in eps_rows.iterrows():
            report.append(f"- {record['Snapshot']} EPS {record['EPS']} for {record['Start']} to {record['End']}; filed {record['Filed']}; {record['Source']}: {record['URL']}")
    else:
        report.append("Unavailable. See the valuation explanation in the executive summary for the reason.")

    report.extend(["", "## Operating stress and scenario sensitivities"])
    if risk:
        r = risk
        p = r["period"]
        report.extend([f"Baseline {r['selected']}: {p['start']} to {p['end']} (filed {p['filed']})",
                       f"Shock: {r['decline']}% revenue reduction, {r['compression']} pp margin compression, {r['variable']}% variable expense share.",
                       f"Additional period interest: USD {r['incremental']*1e9:,.0f}.",
                       "### Baseline vs selected stress (USD unless ratio/percentage)"])
        for key, value in r["base"].items():
            report.append(f"- {key}: baseline {value}; selected stress {r['shocked'][key]}")
        report.append(f"Operating break-even reverse test: {r['breakeven']}")
        if r["coverage_result"] is not None:
            report.append(f"Coverage threshold {r['coverage_target']}x: {r['coverage_result']}")
        report.append("### Scenarios (original USD, ratios and percentages)")
        for name, row in r["scenarios"].iterrows():
            report.append(f"- {name}: " + "; ".join(f"{k}={v}" for k, v in row.items()))
        report.append("Download scenario and sensitivity CSVs from the Risk Lab for full matrices and curves.")
    else:
        report.append("Unavailable. " + (risk_error or "A supported SEC financial baseline is required."))
    if plain_readouts:
        report.extend(["", "## Understand the Metrics"])
        for heading, body in plain_readouts.items():
            report.extend([f"### {heading}", body])
    report.extend(["", "## Publication and model limitations",
                   "Check market prices and event timing independently. Filing-date-only cutoffs are not intraday proof of public availability.",
                   "Verify accounting units, EPS share basis and source filing trails. Missing is not zero.",
                   "Single-benchmark event models cannot isolate overlapping news or establish causality.",
                   "Static operating scenarios are not cash flow forecasts, default models or investment advice."])
    return re.sub(r"(?m)(^\|[^\n]*)\n\n(?=\|)", r"\1\n", "\n\n".join(report)) + "\n"


if page == "Credit Intelligence":
    render_credit()
    st.stop()

if "analysis" not in st.session_state:
    st.divider()
    st.info("Start on the left: enter a ticker, benchmark and event date, then select **Run ATLAS Analysis**. Add an SEC contact email for corporate financials, valuation and stress testing.")
    section("00", "Workstation modules", "Select a research workspace after your first analysis run.")
    names = [
        ("01 / OVERVIEW", "Integrated research synthesis and availability checks"),
        ("02 / MARKET INTELLIGENCE", "Benchmark-relative performance and abnormal returns"),
        ("03 / CORPORATE FINANCIALS", "Comparable SEC statements with source trails"),
        ("04 / VALUATION", "Trailing EPS and multiple attribution"),
        ("05 / RISK LAB", "Operating scenarios, reverse stress and headroom"),
        ("06 / RESEARCH REPORTS", "Readable export packs and reproducibility data"),
    ]
    for i in range(0, 6, 2):
        left, right = st.columns(2)
        with left:
            with st.container(border=True):
                workspace_card(*names[i])
        with right:
            with st.container(border=True):
                workspace_card(*names[i+1])
    st.stop()

(ticker, benchmark, event_date, prices, study, data_source, retrieval_message,
 financials, financial_error, cutoff, valuation, valuation_error) = st.session_state["analysis"]

window = study_window(study)
suffix = "_1session" if window == 1 else ""
returns, relative = market_return_outputs(prices, ticker, benchmark, event_date, cutoff)
with st.sidebar:
    st.divider()
    sidebar_caption("ACTIVE RESEARCH CASE")
    sidebar_case(ticker, benchmark, f"{event_date:%d %b %Y}", f"{cutoff:%d %b %Y}")

casebar(ticker, benchmark, f"{event_date:%d %b %Y}",
        f"{cutoff:%d %b %Y}", data_source)
st.caption(f"MARKET DATA SERIES  /  {prices.index[0]:%d %b %Y} – {prices.index[-1]:%d %b %Y}  /  {data_source}")
if study.get("price_retrieved_at") is not None:
    st.caption(f"MARKET PRICE RETRIEVAL STARTED  /  {study['price_retrieved_at']:%Y-%m-%d %H:%M UTC}")
if retrieval_message:
    st.warning("Live market retrieval was unavailable; a potentially stale local historical dataset was used instead. "
               f"Retrieval error: {retrieval_message}")

if page == "Risk Lab":
    section("05", "Risk Lab", "Live operating scenarios · adjust the assumptions to recalculate results across the workspaces.")

risk, risk_error = risk_context(financials, ticker, cutoff, interactive=(page == "Risk Lab"))
risk_summary = risk["summary"] if risk else None
# Sensitivity runs automatically on Market Intelligence and Research Reports,
# not on unrelated Risk Lab slider updates.
benchmark_context = None
benchmark_comparison = None
peer_comparison = None
peer_message = None
peer_suggestions = None
sector_symbol = None
if page in ("Overview", "Market Intelligence", "Research Reports"):
    if "fallback" in data_source.lower():
        peer_message = "Peer comparison requires a Yahoo Finance run so every return uses the same price source."
        curated = peer_group(ticker)
        sector_symbol = curated[1] if curated else None
    else:
        if "atlas_peer_suggestions" not in st.session_state:
            with st.spinner("ATLAS is identifying operating peers..."):
                st.session_state["atlas_peer_suggestions"] = discover_peers(
                    ticker, event_date, fetch_industry_candidates, fetch_peer_profile,
                )
        peer_suggestions = st.session_state["atlas_peer_suggestions"]
        if page == "Market Intelligence":
            peer_settings(ticker, benchmark, peer_suggestions)
        selection = active_peer_selection(peer_suggestions, st.session_state.get("atlas_peer_override"))
        sector_symbol = selection["sector"][0] if selection["sector"] else None
        if selection["peers"]:
            if "atlas_peer_comparison" not in st.session_state:
                with st.spinner("ATLAS is aligning selected peer closes..."):
                    st.session_state["atlas_peer_comparison"] = compare_peers(
                        ticker, benchmark, event_date, window, prices,
                        fetch_benchmark_history if peer_suggestions["method"] == "Curated override" else fetch_traded_peer_history,
                        selection=selection, fetch_manual=fetch_manual_peer_history,
                    )
            peer_comparison = st.session_state["atlas_peer_comparison"]
        else:
            peer_message = ("No peers are selected. Choose operating comparators in Market Intelligence."
                            if selection["method"] == "User-adjusted selection" else selection["note"])
if page in ("Market Intelligence", "Research Reports"):
    with st.spinner("ATLAS is comparing benchmark market models..."):
        benchmark_context = load_benchmark_comparison(ticker, benchmark, event_date, prices, window, sector_symbol)
    benchmark_comparison = benchmark_context["comparison"]


findings = executive_summary(ticker, benchmark, event_date, cutoff,
                             returns, study, financials, valuation, risk_summary,
                             data_source, financial_error, valuation_error, peers=peer_comparison, risk_error=risk_error, benchmark_comparison=benchmark_comparison)
summary_text = summary_markdown(findings)
readouts = dict(findings)
plain_readouts = plain_english_readouts(ticker, benchmark, returns, study, financials, valuation, risk_summary)
market_readout = readouts["Market reaction"]



if page == "Overview":
    section("01", "Research overview", "A connected snapshot of the selected event. Descriptive analysis, not an estimate of causation or fair value.")
    kpis([
        (f"{ticker} / EVENT RETURN", f"{returns[ticker]:+.2f}%", f"Previous close → {cutoff} ({window}-session window)", "neg" if returns[ticker] < 0 else "pos"),
        ("RELATIVE / BENCHMARK", f"{relative:+.2f} pp", f"Versus {benchmark} over the same window", "neg" if relative < 0 else "pos"),
        ("EVENT / CUMULATIVE AR", f"{study['car_pp']:+.2f} pp", "Market-model cumulative abnormal return", "neg" if study['car_pp'] < 0 else "pos"),
        ("HISTORICAL / WINDOWS", f"{study['lower_count']} / {study['historical_windows']}", "In-sample windows at or below event CAR", ""),
    ])
    render_readout(market_readout, plain_readouts["Market reaction"])
    if "Connected Financial Insights" in readouts:
        with st.container(key="atlas_readout_connected", border=True):
            st.subheader("Connected Financial Insights")
            st.markdown(readouts["Connected Financial Insights"])
    section("01A", "Research findings", "Financial data and risk findings come from the same selected research case.")
    narrative = [(heading, body) for heading, body in findings if heading not in ("Market reaction", "Connected Financial Insights", "Review before relying on the analysis")]
    for i in range(0,len(narrative),2):
        left,right=st.columns(2, gap="medium")
        with left:
            with st.container(border=True):
                st.markdown(f"**{narrative[i][0].upper()}**")
                st.write(narrative[i][1])
        if i+1 < len(narrative):
            with right:
                with st.container(border=True):
                    st.markdown(f"**{narrative[i+1][0].upper()}**")
                    st.write(narrative[i+1][1])
    caveats = next((body for heading,body in findings if heading == "Review before relying on the analysis"), "")
    with st.expander("Research qualifications and evidence gaps", expanded=False):
        st.markdown(caveats)
    section("01B", "Coverage & export", "Availability reflects data successfully retrieved for this run, not data correctness.")
    statuses([
        ("Market model",True),
        ("SEC fundamentals",financials is not None),
        ("Valuation bridge",valuation is not None),
        ("Operating scenario",risk is not None),
    ])
    if financials is None:
        st.info(f"To unlock corporate workspaces, rerun with an SEC contact email. {financial_error}")
    if valuation is None:
        st.caption(f"Valuation coverage: {valuation_error}")
    st.caption("Missing data is unavailable, not zero. Review the filing trail and modelling assumptions before using this externally.")
    st.download_button("Export executive summary · Markdown",
                       f"# ATLAS | {ticker} Executive Research Summary\n\n" + summary_text,
                       f"ATLAS_{ticker}_{event_date}{suffix}_executive_summary.md", "text/markdown")

elif page == "Market Intelligence":
    section("02", "Market intelligence", "Benchmark-relative performance, historical beta and event-model abnormal returns.")
    render_market(study, prices, ticker, benchmark, event_date, cutoff, returns, relative, market_readout,
                  plain_readouts["Market reaction"])
    render_peers(peer_comparison, peer_message, peer_suggestions, ticker, event_date, window)
    render_benchmark_comparison(benchmark_context, ticker, event_date)

elif page == "Corporate Financials":
    section("03", "Corporate financial intelligence", "Comparable annual, quarterly and earnings-release metrics with filing provenance.")
    st.caption(f"SEC filings available by {cutoff}; date-level resolution, not intraday.")
    if financials is None:
        st.warning(f"Fundamentals unavailable: {financial_error}")
    else:
        render_key_financial_metrics(financials, ticker)
        render_readout(readouts["Corporate fundamentals"], plain_readouts["Corporate fundamentals"],
                       "What the financials mean")
        render_financial_periods(financials, ticker)
        with st.expander("Inspect SEC source trail for reported figures"):
            st.dataframe(financials["sources"], width="stretch")
        a, b = st.columns(2)
        with a:
            st.download_button("Download SEC source trail (CSV)", financials["sources"].to_csv(index=False),
                               f"ATLAS_{ticker}_{cutoff}_sec_sources.csv", "text/csv")
        with b:
            st.download_button("Download financial metrics (CSV, original USD)",
                               financials["table"].to_csv(), f"ATLAS_{ticker}_{cutoff}_financials.csv", "text/csv")

elif page == "Valuation":
    section("04", "Valuation decomposition", "Approximate trailing diluted EPS and exact earnings-versus-multiple attribution.")
    if valuation is not None:
        render_readout(readouts["Valuation"], plain_readouts["Valuation"],
                       "What changed in the valuation")
    render_valuation(valuation, valuation_error, ticker)

elif page == "Risk Lab":
    if risk is None:
        st.warning(f"Risk analysis unavailable: {risk_error}")
    else:
        st.divider()
        render_readout(readouts["Operating resilience"], plain_readouts["Operating resilience"],
                       "What this stress test tells you")
        render_risk(risk, ticker, cutoff)

elif page == "Research Reports":
    section("06", "Research reports & exports", "Readable research deliverables, original source trails and reproducibility data for the selected case.")
    with st.container(key="atlas_readout", border=True):
        st.markdown("### What the report findings mean")
        for index, title in enumerate(plain_readouts):
            with st.expander(title, expanded=title == "Market reaction"):
                st.markdown(readouts[title])
                render_plain_english(plain_readouts[title], key=f"atlas_plain_english_{index}")
        if "Connected Financial Insights" in readouts:
            with st.expander("Connected Financial Insights", expanded=True):
                st.markdown(readouts["Connected Financial Insights"])
        if peer_comparison is not None:
            with st.expander("Automatic peer comparison"):
                st.caption(peer_comparison["group"])


    report = integrated_markdown(ticker, benchmark, event_date, cutoff, prices, study,
                                 returns, relative, data_source, financials, valuation,
                                 risk, summary_text, benchmark_comparison, peer_comparison, peer_message, plain_readouts, risk_error)
    # Presentation-only transformation of the existing raw report.
    # The model, calculations, and original report remain unchanged.
    section("06A", "Primary deliverables", "Report formatting changes display only. Raw audit data and numerical precision are retained in CSV exports.")
    try:
        polished_report = polish_report(report)
        brief_report = executive_brief(report)
    except ValueError as exc:
        polished_report, brief_report = None, None
        st.warning(f"Report formatting unavailable: {exc}. The raw research record is still available below.")

    if polished_report is not None and brief_report is not None:
        charts = {
            "Daily event returns": ("Daily abnormal return", "pp",
                                    [(str(day.date()), value * 100)
                                     for day, value in study["daily_results"]["Abnormal"].items()]),
        }
        if peer_comparison is not None:
            available = peer_comparison["table"].dropna(subset=["Return (%)"])
            charts["Automatic peer comparison"] = ("Adjusted event returns", "%",
                                                    list(zip(available["Ticker"], available["Return (%)"])))
        if risk is not None:
            charts["Operating stress and scenario sensitivities"] = ("Operating income", "USD bn", [
                ("Baseline", risk["base"]["Operating income"] / 1e9),
                ("Selected stress", risk["shocked"]["Operating income"] / 1e9),
            ])
        if valuation is not None:
            val = valuation[0]
            charts["Valuation decomposition"] = ("Price-return contributions", "pp", [
                ("Trailing EPS", val["earnings_effect_pp"]), ("Trailing P/E", val["multiple_effect_pp"]),
            ])
        try:
            company = financials["name"] if financials is not None else ticker
            pdf = build_research_pdf(
                polished_report, company=company, ticker=ticker, source=data_source,
                latest_session=cutoff, charts=charts,
            )
            brief_pdf = build_research_pdf(
                executive_pdf_record(report), company=company, ticker=ticker, source=data_source,
                latest_session=cutoff, brief=True,
            )
        except ImportError:
            st.warning("PDF export requires the optional reporting dependency. Markdown and CSV are available.")
        else:
            st.download_button("Download Executive Research Brief (PDF)", brief_pdf,
                               f"ATLAS_{ticker}_{event_date}_{window}session_brief.pdf",
                               "application/pdf", width="stretch")
            st.download_button("Download Detailed Research Report (PDF)", pdf,
                               f"ATLAS_{ticker}_{event_date}_{window}session_research.pdf",
                               "application/pdf", width="stretch")
        left, right = st.columns(2)
        with left:
            st.caption("01 / FULL RESEARCH PACK  ·  TABLES + SEC TRAIL")
            st.download_button(
                "Download polished integrated report (Markdown)",
                polished_report,
                f"ATLAS_{ticker}_{event_date}{suffix}_integrated_report_polished.md",
                "text/markdown",
                width="stretch",
            )
        with right:
            st.caption("02 / EXECUTIVE BRIEF  ·  SUMMARY + LIMITATIONS")
            st.download_button(
                "Download executive research brief (Markdown)",
                brief_report,
                f"ATLAS_{ticker}_{event_date}{suffix}_integrated_report_brief.md",
                "text/markdown",
                width="stretch",
            )
        st.caption("Presentation-ready Markdown. Financial amounts are rounded for readability; no model calculations are changed.")

    with st.expander("Original research record and unformatted executive summary"):
        st.download_button(
            "Download original integrated report (Markdown)", report,
            f"ATLAS_{ticker}_{event_date}{suffix}_integrated_report.md", "text/markdown",
        )
        st.download_button(
            "Download original executive summary (Markdown)",
            f"# ATLAS | {ticker} Executive Research Summary\n\n" + summary_text,
            f"ATLAS_{ticker}_{event_date}{suffix}_executive_summary.md", "text/markdown",
        )
    section("06B", "Reproducibility data", "Original-precision CSVs to inspect the assumptions, event outputs and source claims.")
    if peer_comparison is not None:
        st.download_button("Automatic peer comparison (CSV)", peer_csv(peer_comparison),
                           f"ATLAS_{ticker}_{event_date}_{window}session_peers.csv", "text/csv")
    if benchmark_comparison is not None:
        st.download_button("Cross-benchmark sensitivity (CSV)",
                           benchmark_comparison_csv(benchmark_comparison),
                           f"ATLAS_{ticker}_{event_date}{suffix}_benchmark_sensitivity.csv", "text/csv")
    if "estimation_dates" in study:
        st.download_button("Estimation session dates (CSV)",
                           pd.Series(study["estimation_dates"], name="Session").to_csv(index=False),
                           f"ATLAS_{ticker}_{event_date}_{window}session_estimation_dates.csv", "text/csv")
    st.download_button("Market prices (CSV)", prices.to_csv(),
                       f"ATLAS_{ticker}_{benchmark}_prices.csv", "text/csv")
    st.download_button("Daily abnormal returns (CSV)",
                       daily_abnormal_frame(study, ticker).to_csv(),
                       f"ATLAS_{ticker}_{event_date}{suffix}_abnormal_returns.csv", "text/csv")
    if financials is not None:
        st.download_button("SEC-source audit trail (CSV)", financials["sources"].to_csv(index=False),
                           f"ATLAS_{ticker}_{cutoff}_sec_sources.csv", "text/csv")
        st.download_button("Financial metrics, original units (CSV)",
                           financials["table"].to_csv(),
                           f"ATLAS_{ticker}_{cutoff}_financials.csv", "text/csv")
    if valuation is not None:
        val, prior_eps, final_eps, _, _ = valuation
        st.download_button("Valuation calculations (CSV)",
                           pd.DataFrame([val]).to_csv(index=False),
                           f"ATLAS_{ticker}_valuation.csv", "text/csv")
        trail = pd.concat([prior_eps["quarters"].assign(Snapshot="Before event"),
                           final_eps["quarters"].assign(Snapshot="After event")], ignore_index=True)
        st.download_button("EPS audit trail (CSV)", trail.to_csv(index=False),
                           f"ATLAS_{ticker}_eps_sources.csv", "text/csv")
    if risk:
        st.download_button("Operating scenarios (CSV)", risk["scenarios"].to_csv(),
                           f"ATLAS_{ticker}_{cutoff}_scenarios.csv", "text/csv")
        st.download_button("Operating sensitivity matrix (CSV)", risk["matrix"].to_csv(),
                           f"ATLAS_{ticker}_{cutoff}_sensitivity.csv", "text/csv")
        st.download_button("Headroom curve (CSV)", risk["curve"].to_csv(),
                           f"ATLAS_{ticker}_{cutoff}_headroom.csv", "text/csv")
    st.divider()
    with st.expander("Read the research methodology and important limitations", expanded=True):
        st.markdown(
            "**Market study:** 150-session estimation, 20-session exclusion gap, "
            f"{window}-session event window with simple closing-price returns. "
            "**Financial data:** selected eligible SEC filings, original-unit exports, "
            "source trails and explicit missing values. **Valuation:** historical "
            "four-quarter GAAP diluted EPS approximation and exact symmetric "
            "price-identity bridge, not intrinsic fair value. **Risk:** static "
            "same-period operating scenario engine, not a forecast. "
            "Benchmark sensitivity, disclosure timing, accounting consistency, "
            "confounding news and source accuracy require human verification."
        )

footer()
