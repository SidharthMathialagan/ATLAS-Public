
from pathlib import Path
import pandas as pd

# ATLAS | Corporate Event Analysis Engine

data_path = Path("data/market_comparison.csv")

if not data_path.exists():
    raise SystemExit("Run compare_markets.py first.")

# Load the market performance data
prices = pd.read_csv(
    data_path,
    index_col=0,
    parse_dates=True
)

prices = prices.sort_index()

events = [
    {
        "name": "NVIDIA Leadership Transition",
        "date": "2026-11-12"
    },
    {
        "name": "NVIDIA Q3 Earnings Reaction",
        "date": "2026-11-18"
    }
]

results = []

for event in events:
    event_date = pd.Timestamp(event["date"])

    if event_date not in prices.index:
        raise SystemExit(
            f"No trading data for {event_date.date()}"
        )

    i = prices.index.get_loc(event_date)

    # Measure the event day plus two trading days
    # Start from the previous trading day's close
    if i < 1 or i + 2 >= len(prices):
        raise SystemExit("Insufficient event-window data.")

    before = prices.iloc[i - 1]
    after = prices.iloc[i + 2]

    # Data was saved as percentage change from day 1
    # Convert it back to a normalised price index
    returns = (
        (100 + after) / (100 + before) - 1
    ) * 100

    nvda = returns["NVDA"]
    qqq = returns["QQQ"]
    soxx = returns["SOXX"]

    vs_qqq = nvda - qqq
    vs_soxx = nvda - soxx

    print("\n" + "=" * 48)
    print(event["name"])
    print("=" * 48)

    print(f"Event date: {event_date.date()}")
    print(f"Window ends: {prices.index[i + 2].date()}")
    print(f"NVDA return: {nvda:+.2f}%")
    print(f"QQQ return: {qqq:+.2f}%")
    print(f"SOXX return: {soxx:+.2f}%")

    print("\nBENCHMARK-RELATIVE RETURNS")
    print(f"NVDA vs QQQ: {vs_qqq:+.2f} pp")
    print(f"NVDA vs SOXX: {vs_soxx:+.2f} pp")

    results.append({
        "event": event["name"],
        "event_date": event["date"],
        "nvda_return": nvda,
        "qqq_return": qqq,
        "soxx_return": soxx,
        "vs_qqq_pp": vs_qqq,
        "vs_soxx_pp": vs_soxx
    })

# Export results for future analysis
output = Path("data/event_window_results.csv")

pd.DataFrame(results).to_csv(output, index=False)

print(f"\nATLAS: Results saved to {output}")
