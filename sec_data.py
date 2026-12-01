
from datetime import date
from getpass import getpass
import requests

# NVIDIA's unique SEC company identifier
CIK = "0001045810"

# SEC financial data API
URL = f"https://data.sec.gov/api/xbrl/companyfacts/CIK{CIK}.json"

# SEC requests must identify the requester
email = input("Enter your email for SEC access: ")

if "@" not in email:
    raise SystemExit("Please enter a valid contact email.")

headers = {
    "User-Agent": f"ATLAS Student Research {email}"
}

print("ATLAS: Connecting to SEC...")

response = requests.get(URL, headers=headers, timeout=30)
response.raise_for_status()

data = response.json()

print(f"\nCompany: {data['entityName']}")
print(f"SEC CIK: {data['cik']}")

# Find annual revenue information
facts = data["facts"]["us-gaap"]

revenue_tags = [
    "Revenues",
    "RevenueFromContractWithCustomerExcludingAssessedTax",
]

annual_records = []

for tag in revenue_tags:
    if tag not in facts:
        continue

    records = facts[tag]["units"].get("USD", [])

    annual_records = [
        item for item in records
        if item.get("form") == "10-K"
        and item.get("start")
        and item.get("end")
        and 330 <= (
            date.fromisoformat(item["end"])
            - date.fromisoformat(item["start"])
        ).days <= 380
    ]

    if len(annual_records) >= 2:
        break

# Keep the latest filed value for each fiscal year-end
by_year = {}

for item in sorted(
    annual_records,
    key=lambda x: x.get("filed", "")
):
    by_year[item["end"]] = item["val"]

years = sorted(by_year)[-2:]

if len(years) < 2:
    raise SystemExit("Not enough annual revenue data found.")

previous = by_year[years[0]]
current = by_year[years[1]]

growth = (current / previous - 1) * 100

print("\nANNUAL REVENUE ANALYSIS")
print("-" * 40)
print(f"FY ending {years[0]}: ${previous / 1e9:,.2f} billion")
print(f"FY ending {years[1]}: ${current / 1e9:,.2f} billion")
print(f"Revenue growth: {growth:.2f}%")
print("-" * 40)
print("Source: SEC EDGAR Company Facts API")

# ATLAS: Profitability Analysis

def get_annual_value(tag, year_end):
    if tag not in facts:
        return None

    records = facts[tag]["units"].get("USD", [])

    matching = [
        item for item in records
        if item.get("form") == "10-K"
        and item.get("end") == year_end
        and item.get("start")
        and 330 <= (
            date.fromisoformat(item["end"])
            - date.fromisoformat(item["start"])
        ).days <= 380
    ]

    if not matching:
        return None

    latest = max(matching, key=lambda x: x.get("filed", ""))
    return latest["val"]


gross_profit = get_annual_value("GrossProfit", years[1])
net_income = get_annual_value("NetIncomeLoss", years[1])

print("\nATLAS | PROFITABILITY ANALYSIS")
print("-" * 40)

if gross_profit is not None:
    gross_margin = gross_profit / current * 100
    print(f"Gross profit: ${gross_profit / 1e9:,.2f} billion")
    print(f"Gross profit margin: {gross_margin:.2f}%")
else:
    print("Gross profit: Data unavailable")

if net_income is not None:
    net_margin = net_income / current * 100
    print(f"Net income: ${net_income / 1e9:,.2f} billion")
    print(f"Net profit margin: {net_margin:.2f}%")
else:
    print("Net income: Data unavailable")
