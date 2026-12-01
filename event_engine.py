"""Market-model event studies on consecutive US exchange sessions."""
import pandas as pd

from market_sessions import event_sessions, us_schedule


def study_inputs(prices, event_date, lookback, gap, window):
    """Find common valid returns, preserving holes in the exchange calendar."""
    if lookback < 2 or gap < 0:
        raise ValueError("Estimation requires at least two returns and a nonnegative gap.")
    try:
        previous, event_dates = event_sessions(event_date, window)
    except ValueError as exc:
        raise ValueError(f"Event date or window is invalid: {exc}") from exc

    prices = prices.copy()
    prices.index = pd.DatetimeIndex(prices.index).tz_localize(None).normalize()
    if prices.index.has_duplicates:
        raise ValueError("Duplicate closing-price dates.")
    earliest = min(prices.index.min(), previous) if len(prices) else previous
    years = range(earliest.year, event_dates[-1].year + 1)
    calendar = us_schedule(earliest.year).index
    for year in years:
        calendar = calendar.union(us_schedule(year).index)
    calendar = calendar[(calendar >= earliest) & (calendar <= event_dates[-1])]
    closes = prices.reindex(calendar).apply(pd.to_numeric, errors="coerce")
    closes = closes.where(closes.gt(0) & closes.lt(float("inf")))
    required = closes.reindex(event_dates.insert(0, previous))
    missing = required.index[required.isna().any(axis=1)]
    if len(missing):
        dates = ", ".join(day.strftime("%Y-%m-%d") for day in missing)
        raise ValueError(f"Missing or nonpositive closing prices for required event dates: {dates}.")

    returns = closes.pct_change(fill_method=None)
    first = calendar.get_loc(event_dates[0])
    gap_start = max(0, first - gap)
    history = returns.iloc[1:gap_start]
    valid = history.dropna()
    if first < gap + 1 or len(valid) < lookback:
        raise ValueError(
            f"Insufficient historical data: {len(valid)} valid consecutive-session returns "
            f"before the {gap}-session exclusion gap; {lookback} required."
        )
    sample = valid.tail(lookback)
    history_grid = history.loc[sample.index[0]:]
    return {
        "sample": sample, "sample_grid": history_grid.index,
        "event": returns.loc[event_dates], "previous": previous,
        "gap_dates": calendar[gap_start:first],
        "event_prices": required, "valid_price_rows": int(closes.notna().all(axis=1).sum()),
        "excluded_historical_returns": len(history_grid) - len(sample),
    }


def fit_event(inputs, ticker, benchmark):
    """Fit on prepared common rows and compare only consecutive historical windows."""
    sample = inputs["sample"]
    stock, market = sample[ticker], sample[benchmark]
    variance = market.var()
    if variance <= 0:
        raise ValueError("Invalid benchmark variance.")
    beta = stock.cov(market) / variance
    alpha = stock.mean() - beta * market.mean()
    event = inputs["event"][[ticker, benchmark]].copy()
    event["Expected"] = alpha + beta * event[benchmark]
    event["Abnormal"] = event[ticker] - event["Expected"]
    event["CAR_pp"] = event["Abnormal"].cumsum() * 100
    final_car = float(event["CAR_pp"].iloc[-1])

    window = len(event)
    residuals = stock - (alpha + beta * market)
    historical_cars = residuals.reindex(inputs["sample_grid"]).rolling(window).sum().dropna() * 100
    historical_windows = len(historical_cars)
    lower_count = int((historical_cars <= final_car).sum())
    return {
        "ticker": ticker, "benchmark": benchmark, "event_date": str(event.index[0].date()),
        "window": window, "beta": float(beta), "alpha_daily_pct": float(alpha * 100),
        "r_squared": float(stock.corr(market) ** 2), "car_pp": final_car,
        "lower_count": lower_count, "historical_windows": historical_windows,
        "lower_tail_pct": lower_count / historical_windows * 100 if historical_windows else None,
        "daily_results": event, "estimation_dates": sample.index,
        "gap_dates": inputs["gap_dates"],
        "excluded_historical_returns": inputs["excluded_historical_returns"],
    }


def run_event_study(prices, ticker, benchmark, event_date, lookback=150, gap=20, window=3):
    if ticker == benchmark:
        raise ValueError("Company and benchmark must be different.")
    return fit_event(study_inputs(prices[[ticker, benchmark]], event_date, lookback, gap, window),
                     ticker, benchmark)
