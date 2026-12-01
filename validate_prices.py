
import pandas as pd

# ATLAS | Market Data Validation
# Independent reference prices checked against
# published Financial Times historical records.

reference_prices = {
    "2026-11-18": 150.96,
    "2026-11-20": 125.53
}

data = pd.read_csv("data/nvda_prices.csv")

# Extract the trading date from the saved timestamps
data["trading_date"] = data["Date"].astype(str).str[:10]

print("\nATLAS | MARKET DATA VALIDATION")
print("=" * 45)

for date, reference in reference_prices.items():

    matching = data[data["trading_date"] == date]

    if matching.empty:
        print(f"{date}: MISSING DATA")
        continue

    atlas_close = float(matching.iloc[0]["Close"])
    difference = atlas_close - reference

    print(f"\nDate: {date}")
    print(f"ATLAS close:    ${atlas_close:.2f}")
    print(f"Reference:      ${reference:.2f}")
    print(f"Difference:     ${difference:+.2f}")

    if abs(difference) <= 0.01:
        print("Status: MATCH")
    else:
        print("Status: MISMATCH - INVESTIGATE")

print("\nValidation completed.")
