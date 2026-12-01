
from pathlib import Path
import pandas as pd
import yfinance as yf

# ATLAS | Reusable Corporate Event Study Engine

print("\nATLAS | CORPORATE EVENT RESEARCH")
print("=" * 45)

ticker = input("Enter stock ticker (e.g. NVDA): ").strip().upper()
date_text = input("Enter first event trading day (YYYY-MM-DD): ").strip()

try:
    event_date = pd.Timestamp(date_text)
except (ValueError, TypeError):
    raise SystemExit("Invalid date. Use YYYY-MM-DD.")

if not ticker or ticker == "QQQ":
    raise SystemExit("Please enter a valid non-QQQ ticker.")

benchmark = "QQQ"
lookback = 150
gap = 20
window_length = 3

# Retrieve enough history for the estimation period
start_date = (event_date - pd.Timedelta(days=600)).strftime("%Y-%m-%d")
end_date = (event_date + pd.Timedelta(days=10)).strftime("%Y-%m-%d")

series = []

print("\nRetrieving historical market data...")

for symbol in [ticker, benchmark]:
    history = yf.Ticker(symbol).history(
        start=start_date,
        end=end_date,
        auto_adjust=True
    )

    if history.empty:
        raise SystemExit(f"No market data for {symbol}")

    close = history["Close"].rename(symbol)
    close.index = pd.DatetimeIndex(
        close.index
    ).tz_localize(None).normalize()

    series.append(close)

prices = pd.concat(series, axis=1).dropna()

returns = prices.pct_change(
    fill_method=None
).dropna()

if event_date not in returns.index:
    raise SystemExit(
        "Event date is not an available trading day."
    )

i = returns.index.get_loc(event_date)

start = i - gap - lookback
end = i - gap

if start < 0 or i + window_length > len(returns):
    raise SystemExit(
        "Insufficient historical or post-event data."
    )

# Estimate market model
sample = returns.iloc[start:end]

stock = sample[ticker]
market = sample[benchmark]

if market.var() <= 0:
    raise SystemExit("Invalid benchmark variance.")

beta = stock.cov(market) / market.var()
alpha = stock.mean() - beta * market.mean()

# Calculate actual vs expected returns
event = returns.iloc[i:i + window_length].copy()

event["expected"] = alpha + beta * event[benchmark]
event["abnormal"] = event[ticker] - event["expected"]
event["CAR_pp"] = event["abnormal"].cumsum() * 100

car = float(event["CAR_pp"].iloc[-1])

# Compare against historical abnormal-return windows
residuals = stock - (alpha + beta * market)

historical_cars = (
    residuals.rolling(window_length)
    .sum().dropna() * 100
)

total = len(historical_cars)
lower_count = int((historical_cars <= car).sum())
lower_pct = lower_count / total * 100

print("\nATLAS | RESEARCH RESULTS")
print("=" * 45)
print(f"Company: {ticker}")
print(f"Benchmark: {benchmark}")
print(f"Event date: {event_date.date()}")
print(f"Beta: {beta:.4f}")
print(f"Daily alpha: {alpha * 100:.4f}%")
print(f"Three-day CAR: {car:+.2f} pp")
print(f"Historical comparison windows: {total}")
print(f"Windows <= event CAR: {lower_count}/{total}")
print(f"Historical lower-tail share: {lower_pct:.2f}%")

# Export reproducible outputs
Path("reports").mkdir(exist_ok=True)

file_id = f"{ticker}_{event_date:%Y%m%d}"

event.to_csv(f"reports/{file_id}_returns.csv")

report = [
    f"# ATLAS | {ticker} Event Study",
    "",
    f"**Event trading date:** {event_date.date()}",
    f"**Benchmark:** {benchmark}",
    f"**Beta:** {beta:.4f}",
    f"**Daily alpha:** {alpha * 100:.4f}%",
    f"**Three-day CAR:** {car:+.2f} percentage points",
    f"**Historical lower-tail share:** {lower_pct:.2f}%",
    f"**Historical windows:** {lower_count}/{total}",
    "",
    "## Methodology",
    "150-day estimation window, 20-trading-day gap, "
    "three-day event window.",
    "",
    "## Limitations",
    "- Historical rarity is not a formal p-value.",
    "- The event's cause is not established.",
    "- Market data and event timing require verification.",
    "- This is a preliminary market-model analysis.",
]

Path(f"reports/{file_id}_brief.md").write_text(
    "\n".join(report),
    encoding="utf-8"
)

print("\nATLAS: Report generated successfully.")
