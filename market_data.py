
import yfinance as yf
from pathlib import Path

# ATLAS Market Data Engine
ticker = "NVDA"
start_date = "2026-10-01"
end_date = "2026-11-22"

print(f"ATLAS: Retrieving market data for {ticker}...")

stock = yf.Ticker(ticker)

prices = stock.history(
    start=start_date,
    end=end_date,
    auto_adjust=False
)

if prices.empty:
    raise SystemExit("No market data returned.")

# Identify the first and last available closing prices
first_price = float(prices["Close"].iloc[0])
last_price = float(prices["Close"].iloc[-1])

price_change = (
    (last_price - first_price) / first_price
) * 100

print("\nATLAS | MARKET DATA ANALYSIS")
print("-" * 45)
print(f"Company ticker: {ticker}")
print(f"First trading day: {prices.index[0].date()}")
print(f"Last trading day: {prices.index[-1].date()}")
print(f"First closing price: ${first_price:.2f}")
print(f"Last closing price: ${last_price:.2f}")
print(f"Price change: {price_change:+.2f}%")
print("-" * 45)

# Save the retrieved data for future analysis
Path("data").mkdir(exist_ok=True)

prices.to_csv("data/nvda_prices.csv")

print("Market data saved to data/nvda_prices.csv")
