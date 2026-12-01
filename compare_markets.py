
from pathlib import Path
import pandas as pd
import yfinance as yf

# ATLAS | Market Comparison Engine

tickers = ["NVDA", "QQQ", "SOXX"]

start_date = "2026-10-01"
end_date = "2026-11-22"

price_series = []

print("ATLAS: Retrieving benchmark data...")

for ticker in tickers:
    data = yf.Ticker(ticker).history(
        start=start_date,
        end=end_date,
        auto_adjust=True
    )

    if data.empty:
        raise SystemExit(f"No data returned for {ticker}")

    close = data["Close"].rename(ticker)
    close.index = close.index.date

    price_series.append(close)

# Align all assets to the same trading dates
prices = pd.concat(price_series, axis=1).dropna()

if len(prices) < 2:
    raise SystemExit("Insufficient matching trading dates.")

# Calculate percentage returns
returns = (prices.iloc[-1] / prices.iloc[0] - 1) * 100

print("\nATLAS | CROSS-MARKET COMPARISON")
print("-" * 45)

print(f"Start: {prices.index[0]}")
print(f"End:   {prices.index[-1]}")

for ticker in tickers:
    print(f"{ticker} return: {returns[ticker]:+.2f}%")

print("\nNVIDIA RELATIVE PERFORMANCE")

for benchmark in ["QQQ", "SOXX"]:
    difference = returns["NVDA"] - returns[benchmark]
    print(f"NVDA vs {benchmark}: {difference:+.2f} percentage points")

# Save normalised performance series
performance = (prices / prices.iloc[0] - 1) * 100

Path("data").mkdir(exist_ok=True)
performance.to_csv("data/market_comparison.csv")

print("\nSaved: data/market_comparison.csv")
