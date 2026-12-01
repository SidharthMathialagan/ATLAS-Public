
from pathlib import Path
import pandas as pd

# ATLAS | Market Model Estimation

data_path = Path("data/event_study_prices.csv")

if not data_path.exists():
    raise SystemExit("Run event_study.py first.")

prices = pd.read_csv(
    data_path,
    index_col=0,
    parse_dates=True
).sort_index()

# Calculate daily stock and benchmark returns
returns = prices[["NVDA", "QQQ"]].pct_change(
    fill_method=None
).dropna()

# Events to investigate
events = {
    "Leadership Transition": "2026-11-12",
    "Q3 Earnings Reaction": "2026-11-18"
}

# 150 trading days for estimation
# 20-trading-day gap before each event
LOOKBACK = 150
GAP = 20

print("\nATLAS | MARKET MODEL ESTIMATION")
print("=" * 50)

for name, date in events.items():

    event_date = pd.Timestamp(date)

    if event_date not in returns.index:
        raise SystemExit(f"Missing date: {date}")

    i = returns.index.get_loc(event_date)

    start = i - GAP - LOOKBACK
    end = i - GAP

    if start < 0:
        raise SystemExit("Insufficient estimation data.")

    sample = returns.iloc[start:end]

    stock = sample["NVDA"]
    market = sample["QQQ"]

    # Estimate market beta
    beta = stock.cov(market) / market.var()

    # Estimate daily alpha
    alpha = stock.mean() - beta * market.mean()

    # Measure explanatory power
    correlation = stock.corr(market)
    r_squared = correlation ** 2

    print(f"\nEvent: {name}")
    print(f"Event date: {date}")
    print(f"Estimation start: {sample.index[0].date()}")
    print(f"Estimation end: {sample.index[-1].date()}")
    print(f"Observations: {len(sample)}")

    print(f"\nBeta: {beta:.4f}")
    print(f"Daily alpha: {alpha * 100:.4f}%")
    print(f"R-squared: {r_squared:.4f}")

    print("-" * 50)

print("\nATLAS: Market model estimation complete.")
