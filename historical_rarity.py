
from pathlib import Path
import pandas as pd

# ATLAS | Historical Event Rarity Analysis

prices = pd.read_csv(
    "data/event_study_prices.csv",
    index_col=0,
    parse_dates=True
).sort_index()

returns = prices[["NVDA", "QQQ"]].pct_change(
    fill_method=None
).dropna()

events = {
    "Leadership Transition": "2026-11-12",
    "Q3 Earnings Reaction": "2026-11-18"
}

LOOKBACK = 150
GAP = 20
WINDOW = 3

results = []

print("\nATLAS | HISTORICAL RARITY ANALYSIS")
print("=" * 50)

for name, date in events.items():
    event_date = pd.Timestamp(date)

    if event_date not in returns.index:
        raise SystemExit(f"Missing event date: {date}")

    i = returns.index.get_loc(event_date)
    start = i - GAP - LOOKBACK
    end = i - GAP

    if start < 0 or i + WINDOW > len(returns):
        raise SystemExit("Insufficient historical data.")

    estimation = returns.iloc[start:end]

    stock = estimation["NVDA"]
    market = estimation["QQQ"]

    beta = stock.cov(market) / market.var()
    alpha = stock.mean() - beta * market.mean()

    # Historical abnormal returns
    residuals = stock - (alpha + beta * market)

    # Historical rolling three-day CARs
    historical_cars = (
        residuals.rolling(WINDOW)
        .sum()
        .dropna() * 100
    )

    # Actual event-window abnormal returns
    event_window = returns.iloc[i:i + WINDOW]

    expected = alpha + beta * event_window["QQQ"]
    abnormal = event_window["NVDA"] - expected

    event_car = abnormal.sum() * 100

    # Historical comparisons
    total = len(historical_cars)

    less_or_equal = (
        historical_cars <= event_car
    ).sum()

    more_extreme = (
        historical_cars.abs() >= abs(event_car)
    ).sum()

    lower_tail_pct = less_or_equal / total * 100
    extreme_pct = more_extreme / total * 100

    print(f"\nEVENT: {name}")
    print("-" * 50)
    print(f"Event CAR: {event_car:+.2f} pp")
    print(f"Historical windows: {total}")

    print(
        f"Historical median CAR: "
        f"{historical_cars.median():+.2f} pp"
    )

    print(
        f"Historical minimum CAR: "
        f"{historical_cars.min():+.2f} pp"
    )

    print(
        f"Historical maximum CAR: "
        f"{historical_cars.max():+.2f} pp"
    )

    print(
        f"Historical windows <= event CAR: "
        f"{lower_tail_pct:.2f}%"
    )

    print(
        f"Historical windows equally or more "
        f"extreme in magnitude: {extreme_pct:.2f}%"
    )

    results.append({
        "event": name,
        "event_date": date,
        "car_pp": event_car,
        "historical_windows": total,
        "lower_tail_pct": lower_tail_pct,
        "absolute_extreme_pct": extreme_pct
    })

Path("data").mkdir(exist_ok=True)

pd.DataFrame(results).to_csv(
    "data/event_rarity_summary.csv",
    index=False
)

print("\nATLAS | RARITY ANALYSIS COMPLETE")
print("Saved: data/event_rarity_summary.csv")
