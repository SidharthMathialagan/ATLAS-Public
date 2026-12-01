
from pathlib import Path
import pandas as pd

# ATLAS | Abnormal Return & CAR Engine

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

daily_results = []
summary_results = []

print("\nATLAS | STATISTICAL EVENT ANALYSIS")
print("=" * 55)

for name, date in events.items():

    event_date = pd.Timestamp(date)

    if event_date not in returns.index:
        raise SystemExit(f"Missing event date: {date}")

    i = returns.index.get_loc(event_date)

    start = i - GAP - LOOKBACK
    end = i - GAP

    if start < 0 or i + WINDOW > len(returns):
        raise SystemExit(
            f"Insufficient observations for {name}"
        )

    # Historical data before the event
    estimation = returns.iloc[start:end]

    stock = estimation["NVDA"]
    market = estimation["QQQ"]

    if market.var() == 0:
        raise SystemExit("Benchmark variance is zero.")

    # Estimate the market model
    beta = stock.cov(market) / market.var()
    alpha = stock.mean() - beta * market.mean()

    # Event day and next two trading sessions
    window = returns.iloc[i:i + WINDOW].copy()

    window["expected"] = (
        alpha + beta * window["QQQ"]
    )

    window["abnormal"] = (
        window["NVDA"] - window["expected"]
    )

    window["CAR"] = window["abnormal"].cumsum()

    print(f"\nEVENT: {name}")
    print("-" * 55)
    print(f"Event date: {date}")
    print(f"Beta: {beta:.4f}")
    print(f"Alpha: {alpha * 100:.4f}%")

    for day_number, (day, row) in enumerate(
        window.iterrows(), start=1
    ):
        print(f"\nTrading day {day_number}: {day.date()}")
        print(f"Actual return: {row['NVDA']*100:+.2f}%")
        print(f"Expected return: {row['expected']*100:+.2f}%")
        print(f"Abnormal return: {row['abnormal']*100:+.2f} pp")
        print(f"Cumulative AR: {row['CAR']*100:+.2f} pp")

        daily_results.append({
            "event": name,
            "date": str(day.date()),
            "actual_return_pct": row["NVDA"] * 100,
            "expected_return_pct": row["expected"] * 100,
            "abnormal_return_pp": row["abnormal"] * 100,
            "car_pp": row["CAR"] * 100
        })

    final_car = window["CAR"].iloc[-1] * 100

    summary_results.append({
        "event": name,
        "event_date": date,
        "beta": beta,
        "alpha_daily_pct": alpha * 100,
        "three_day_car_pp": final_car
    })

    print(f"\n3-DAY CAR: {final_car:+.2f} pp")
    print("=" * 55)

# Save results for automated reporting
Path("data").mkdir(exist_ok=True)

pd.DataFrame(daily_results).to_csv(
    "data/abnormal_returns.csv",
    index=False
)

pd.DataFrame(summary_results).to_csv(
    "data/car_summary.csv",
    index=False
)

print("\nATLAS | ANALYSIS COMPLETE")
print("Saved: data/abnormal_returns.csv")
print("Saved: data/car_summary.csv")
