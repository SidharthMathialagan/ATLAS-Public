"""Bounded debt-note extraction for reviewed USD-million senior note tables."""
import re
from calendar import monthrange
from datetime import date

SOURCE = "https://www.sec.gov/Archives/edgar/data/354950/000162828026019436/hd-20260201.htm"
MONTHS = ("January February March April May June July August September October November December").split()
ROW = re.compile(r"(\d+(?:\.\d+)?%|Floating rate) Senior notes due ([A-Za-z]+) (\d{4})")

# Note 5, current outstanding tranches. Coupon, maturity month, principal, carrying.
TERMS = """3.00 Apr26 1300 1299
5.15 Jun26 1500 1499
2.125 Sep26 1000 999
4.95 Sep26 750 749
2.875 Apr27 750 748
2.50 Apr27 750 749
4.875 Jun27 1000 997
2.80 Sep27 1000 993
0.90 Mar28 500 498
1.50 Sep28 1000 997
3.75 Sep28 500 498
3.90 Dec28 1000 987
4.90 Apr29 750 745
2.95 Jun29 1750 1704
4.75 Jun29 1250 1241
2.70 Apr30 1500 1401
3.95 Sep30 500 496
1.375 Mar31 1250 1192
4.85 Jun31 1000 991
1.875 Sep31 1000 955
3.25 Apr32 1250 1241
4.50 Sep32 1250 1244
4.95 Jun34 1750 1727
4.65 Sep35 1000 993
5.875 Dec36 3000 2901
3.30 Apr40 1250 1111
5.40 Sep40 500 496
5.95 Apr41 1000 991
4.20 Apr43 1000 953
4.875 Feb44 1000 983
4.40 Mar45 1000 981
4.25 Apr46 1600 1587
3.90 Jun47 1150 1145
4.50 Dec48 1500 1467
3.125 Dec49 1250 1191
3.35 Apr50 1500 1473
2.375 Mar51 1250 1171
2.75 Sep51 1000 984
3.625 Apr52 1500 1460
4.95 Sep52 1000 981
5.30 Jun54 1500 1467
3.50 Sep56 1000 975
5.40 Jun64 500 488"""
OFFERING_2016 = "https://www.sec.gov/Archives/edgar/data/354950/000119312516703362/d237853d424b2.htm"
OFFERING_2023 = "https://www.sec.gov/Archives/edgar/data/354950/000119312523284420/d459566d424b2.htm"
OFFERING_2024 = "https://www.sec.gov/Archives/edgar/data/354950/000110465924072914/tm2416003-3_424b2.htm"

# Match coupon and maturity month together. Coupons repeat across the ledger.
EXACT_MATURITIES = {
    ("2.125", "Sep26"): (15, OFFERING_2016),
    ("3.50", "Sep56"): (15, OFFERING_2016),
    ("4.95", "Sep26"): (30, OFFERING_2023),
    ("4.90", "Apr29"): (15, OFFERING_2023),
    ("5.15", "Jun26"): (25, OFFERING_2024),
    ("4.875", "Jun27"): (25, OFFERING_2024),
    ("4.75", "Jun29"): (25, OFFERING_2024),
    ("4.85", "Jun31"): (25, OFFERING_2024),
    ("4.95", "Jun34"): (25, OFFERING_2024),
    ("5.30", "Jun54"): (25, OFFERING_2024),
    ("5.40", "Jun64"): (25, OFFERING_2024),
    ("3.75", "Sep28"): (15, SOURCE),
    ("3.95", "Sep30"): (15, SOURCE),
    ("4.65", "Sep35"): (15, SOURCE),
}


def extract_note(label, principal, carrying):
    """Parse a source row after the analyst verifies period, units and columns."""
    match = ROW.fullmatch(" ".join(label.split()))
    if not match or match[2] not in MONTHS or principal <= 0 or carrying < 0:
        return None
    month = date(int(match[3]), MONTHS.index(match[2]) + 1, 1).isoformat()[:7]
    return {"Instrument": label, "Contractual rate": "Floating" if match[1] == "Floating rate" else "Fixed",
            "Coupon (%)": None if match[1] == "Floating rate" else float(match[1][:-1]),
            "Maturity month": month, "Principal (USDm)": principal, "Carrying value (USDm)": carrying}


def home_depot_notes():
    result = []
    for line in TERMS.splitlines():
        coupon, maturity, principal, carrying = line.split()
        month = next(name for name in MONTHS if name.startswith(maturity[:3]))
        row = extract_note(f"{coupon}% Senior notes due {month} 20{maturity[3:]}", int(principal), int(carrying))
        day, term_source = EXACT_MATURITIES.get((coupon, maturity), (None, None))
        row.update({"Exact maturity date": f"{row['Maturity month']}-{day}" if day else None,
                    "Reporting date": "2026-02-01", "Filed": "2026-03-18",
                    "Evidence": "Reviewed · Form 10-K Note 5", "Source": SOURCE,
                    "Exact maturity source": term_source})
        result.append(row)
    return result

def note_maturity_bounds(notes, reporting_date):
    """Principal-weighted lower/upper years to maturity using disclosed month bounds."""
    if not notes:
        return None
    principal = weighted_low = weighted_high = 0.
    for note in notes:
        month = note["Maturity month"]
        amount = note["Principal (USDm)"]
        if not month or amount is None or amount <= 0:
            return None
        first = date.fromisoformat(month + "-01")
        last = first.replace(day=monthrange(first.year, first.month)[1])
        if note["Exact maturity date"]:
            exact = date.fromisoformat(note["Exact maturity date"])
            if not first <= exact <= last:
                return None
            first = last = exact
        if first < reporting_date:
            return None
        principal += amount
        weighted_low += amount * (first - reporting_date).days
        weighted_high += amount * (last - reporting_date).days
    return weighted_low / principal / 365.25, weighted_high / principal / 365.25
