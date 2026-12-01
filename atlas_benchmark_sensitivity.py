"""ATLAS cross-benchmark event-study comparison.

Pure calculation module: no Streamlit, web requests, charts, or SEC dependencies.
Compares supplied closing-price series on a common set of trading sessions.
"""
from __future__ import annotations

from collections.abc import Mapping

import pandas as pd

from event_engine import fit_event, study_inputs


DEFAULT_BENCHMARKS = ("QQQ", "SPY", "SOXX")


def compare_benchmarks(
    price_series: Mapping[str, pd.Series],
    ticker: str,
    event_date,
    *,
    benchmarks: tuple[str, ...] = DEFAULT_BENCHMARKS,
    lookback: int = 150,
    gap: int = 20,
    window: int = 3,
) -> dict:
    """Run unchanged ATLAS market models with synchronized price observations.

    `price_series` maps symbol -> unadjusted/adjusted closes chosen by the caller.
    All input series must use the *same* price-adjustment convention. All fitted models use the same set of valid consecutive-session returns. Results are
    descriptive, not inferential probabilities or causal estimates.
    """
    ticker = ticker.upper().strip()
    selected = [symbol for symbol in benchmarks if symbol in price_series and symbol != ticker]
    if ticker not in price_series or not selected:
        raise ValueError("Need company prices and at least one benchmark series.")

    normalized = {}
    for symbol in [ticker, *selected]:
        series = price_series[symbol].copy()
        if not isinstance(series, pd.Series):
            raise ValueError(f"Prices for {symbol} must be a pandas Series.")
        index = pd.DatetimeIndex(series.index)
        if index.tz is not None:
            index = index.tz_localize(None)
        series.index = index.normalize()
        series = pd.to_numeric(series, errors="coerce").sort_index()
        if series.index.has_duplicates:
            raise ValueError(f"Duplicate price dates in {symbol}.")
        normalized[symbol] = series

    inputs = study_inputs(pd.concat(normalized, axis=1), event_date, lookback, gap, window)
    endpoints = inputs["event_prices"]
    total_returns = (endpoints.iloc[-1] / endpoints.iloc[0] - 1) * 100
    results = []
    daily_returns = {}
    for symbol in selected:
        study = fit_event(inputs, ticker, symbol)
        daily = study["daily_results"]
        daily_returns[symbol] = daily["Abnormal"].mul(100).rename(symbol)
        results.append({
            "Benchmark": symbol,
            "Stock return (%)": float(total_returns[ticker]),
            "Benchmark return (%)": float(total_returns[symbol]),
            "Relative return (pp)": float(total_returns[ticker] - total_returns[symbol]),
            "Beta": study["beta"],
            "Daily alpha (%)": study["alpha_daily_pct"],
            "R² (%)": study["r_squared"] * 100,
            f"{window}-day CAR (pp)": study["car_pp"],
            "Historical windows ≤ CAR": study["lower_count"],
            "Historical windows total": study["historical_windows"],
            "Last-session abnormal return (pp)": float(daily_returns[symbol].iloc[-1]),
        })
    table = pd.DataFrame(results).set_index("Benchmark")
    stock_event_return = float(total_returns[ticker])
    return {
        "table": table,
        "daily_abnormal": pd.concat(daily_returns.values(), axis=1),
        "stock_return_pct": stock_event_return,
        "aligned_rows": inputs["valid_price_rows"],
        "estimation_first": inputs["sample"].index[0].date(),
        "estimation_last": inputs["sample"].index[-1].date(),
        "estimation_dates": inputs["sample"].index,
        "excluded_historical_returns": inputs["excluded_historical_returns"],
        "gap_first": inputs["gap_dates"][0].date() if gap else None,
        "gap_last": inputs["gap_dates"][-1].date() if gap else None,
        "previous_close": endpoints.index[0].date(),
        "event_first": endpoints.index[1].date(),
        "event_last": endpoints.index[-1].date(),
        "window": window,
        "car_column": f"{window}-day CAR (pp)",
        "lookback": lookback,
        "gap": gap,
    }


def benchmark_interpretation(comparison: dict) -> str:
    """Descriptive summary suitable for dashboard and report."""
    table = comparison["table"]
    if table.empty:
        return "No benchmark sensitivity results are available."
    values = table[comparison["car_column"]]
    n = len(table)
    if (values == 0).all():
        direction = "CAR is zero across the available benchmarks"
    elif (values < 0).all():
        direction = f"Negative CAR across all {n} available benchmarks"
    elif (values > 0).all():
        direction = f"Positive CAR across all {n} available benchmarks"
    else:
        direction = "CAR direction varies with the benchmark"
    return (
        f"{direction} (range {values.min():+.2f} to {values.max():+.2f} percentage points). "
        "Magnitude is benchmark-sensitive. These in-sample historical counts are not "
        "p-values, and an event window may include confounding news; this analysis "
        "does not isolate an announcement's causal effect."
    )
