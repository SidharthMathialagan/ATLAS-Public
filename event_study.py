
from pathlib import Path
import pandas as pd
import yfinance as yf

# ATLAS | Statistical Event Study
# Step 1: Build a historical estimation dataset

tickers = ["NVDA", "QQQ", "SOXX"]

start_date = "2025-10-01"
end_date = "2026-11-22"

print("ATLAS: Building historical market dataset...")

series = []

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
    series.append(close)

prices = pd.concat(series, axis=1).dropna()

if len(prices) < 200:
    raise SystemExit("Insufficient historical observations.")

Path("data").mkdir(exist_ok=True)

prices.to_csv("data/event_study_prices.csv")

print("\nATLAS | HISTORICAL DATASET READY")
print(f"First date: {prices.index[0]}")
print(f"Last date: {prices.index[-1]}")
print(f"Trading days: {len(prices)}")
print(f"Companies/benchmarks: {', '.join(tickers)}")
print("Saved: data/event_study_prices.csv")
