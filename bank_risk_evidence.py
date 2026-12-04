"""Reviewed Q3 2026 10-Q extracts. All figures are holding-company scope unless labeled."""
import math

USB_CET1_REQUIREMENT_SOURCE = "https://www.sec.gov/Archives/edgar/data/36104/000003610426000035/exhibit991-ccar2026relea.htm"

JPM = "https://www.sec.gov/Archives/edgar/data/19617/000162828026069523/jpm-20260930.htm"
PEERS = (
    ("JPMorgan Chase & Co.", 14.0, 11.5, JPM),
    ("Bank of America Corporation", 10.9, 10.0, "https://www.sec.gov/Archives/edgar/data/70858/000007085826000548/bac-20260930.htm"),
    ("Citigroup Inc.", 12.77, 11.6, "https://www.sec.gov/Archives/edgar/data/831001/000083100126000056/c-20260930.htm"),
    ("Wells Fargo & Company", 10.03, 8.50, "https://www.sec.gov/Archives/edgar/data/72971/000007297126000327/wfc-20260930.htm"),
    ("U.S. Bancorp", 10.8, 7.1, "https://www.sec.gov/Archives/edgar/data/36104/000003610426000058/usb-20260930.htm"),
)

JPM_FACTS = (
    ("Asset quality", "Retained loans", 1497159, "USDm", "Allowance for credit losses"),
    ("Asset quality", "Consumer retained loans excluding card", 367206, "USDm", "Allowance for credit losses"),
    ("Asset quality", "Card retained loans", 252697, "USDm", "Allowance for credit losses"),
    ("Asset quality", "Wholesale retained loans", 877256, "USDm", "Allowance for credit losses"),
    ("Asset quality", "Retained loan loss allowance", 26272, "USDm", "Allowance for credit losses"),
    ("Asset quality", "Allowance / retained loans", 1.75, "%", "Allowance for credit losses"),
    ("Asset quality", "Quarterly annualized net charge-off rate", .64, "%", "Allowance for credit losses"),
    ("Asset quality", "Nonperforming assets (rounded)", 10000, "USDm", "Selected financial results"),
    ("Funding", "Total loans", 1584641, "USDm", "Selected balance sheet data"),
    ("Funding", "Deposits", 2780793, "USDm", "Note 15"),
    ("Funding", "Noninterest-bearing deposits, U.S.", 636070, "USDm", "Note 15"),
    ("Funding", "Noninterest-bearing deposits, non-U.S.", 39945, "USDm", "Note 15"),
    ("Funding", "Interest-bearing deposits, U.S.", 1535474, "USDm", "Note 15"),
    ("Funding", "Interest-bearing deposits, non-U.S.", 569304, "USDm", "Note 15"),
    ("Funding", "Investment securities, net of allowance", 821755, "USDm", "Selected balance sheet data"),
    ("Funding", "Long-term debt", 460160, "USDm", "Selected balance sheet data"),
    ("Liquidity", "Average eligible HQLA", 995108, "USDm", "Liquidity Risk Management"),
    ("Liquidity", "Average regulatory net outflows", 879872, "USDm", "Liquidity Risk Management"),
    ("Liquidity", "Average holding company LCR", 113, "%", "Liquidity Risk Management"),
    ("Liquidity", "Average JPMorgan Chase Bank, N.A. LCR", 119, "%", "Liquidity Risk Management"),
    ("Capital", "CET1 capital", 304146, "USDm", "Capital Risk Management"),
    ("Capital", "Standardized risk-weighted assets", 2177516, "USDm", "Capital Risk Management"),
    ("Capital", "Standardized CET1 ratio", 14.0, "%", "Capital Risk Management"),
    ("Capital", "Standardized CET1 requirement including buffers", 11.5, "%", "Capital Risk Management"),
    ("Capital", "Tier 1 capital", 324229, "USDm", "Capital Risk Management"),
    ("Capital", "Standardized total capital", 367011, "USDm", "Capital Risk Management"),
    ("Capital", "Supplementary leverage ratio", 5.5, "%", "Capital Risk Management"),
)


def conditional_cet1(retained_earnings, distributions, regulatory_adjustments, rwa_change):
    """Analyst-entered incremental amounts, all USDm. No tax or capital mapping is inferred."""
    rwa = 2177516 + rwa_change
    if rwa <= 0:
        raise ValueError("Projected risk-weighted assets must remain positive.")
    capital = 304146 + retained_earnings - distributions + regulatory_adjustments
    return capital, rwa, 100 * capital / rwa


def conditional_deposit_runoff(deposits, runoff_pct, cash, asset_value, haircut_pct):
    """Analyst liquidity bridge. Inputs are USDm and percentage points."""
    if any(not math.isfinite(value) or value < 0 for value in (deposits, cash, asset_value)):
        raise ValueError("Deposit, cash and asset balances must be finite and nonnegative.")
    if not (0 <= runoff_pct <= 100 and 0 <= haircut_pct <= 100):
        raise ValueError("Runoff and haircut must be between 0% and 100%.")
    runoff = deposits * runoff_pct / 100
    proceeds = asset_value * (1 - haircut_pct / 100)
    available = cash + proceeds
    return {
        "Accessible cash (USDm)": cash,
        "Asset proceeds after haircut (USDm)": proceeds,
        "Total available liquidity (USDm)": available,
        "Deposit runoff (USDm)": runoff,
        "Liquidity after runoff (USDm)": available - runoff,
        "Unmet funding (USDm)": max(0., runoff - available),
    }


# Quarterly consolidated GAAP income statement and period-end deposits, USDm.
# Citi credit provision excludes 83 of policyholder benefits and claims.
PEER_OPERATIONS = (
    (27036, 23136, 27295, 2743, 2780793),
    (16449, 13509, 19722, 1269, 2038758),
    (16982, 6863, 13952, 2416 + 6 - 53 + 134, 1505322),
    (12517, 9353, 13743, 1029, 1502652),
    (4468, 3480, 4493, 654, 531705),
)


# September 30 balances, domestic and foreign office categories combined.
PEER_DEPOSIT_MIX = (
    (1535474 + 569304, 636070 + 39945),
    (1357525 + 132559, 534129 + 14545),
    (684500 + 614335, 120816 + 85671),
    (1136986, 365666),
    (446109, 85596),
)


def bank_peer_deposit_rows():
    """Period-end funding mix, in consolidated holding-company scope."""
    return [
        {"Holding company": name, "Reporting date": "2026-09-30",
         "Interest-bearing deposits (USDm)": bearing,
         "Noninterest-bearing deposits (USDm)": nonbearing,
         "Reported total deposits (USDm)": total,
         "Unexplained deposit difference (USDm)": total - bearing - nonbearing,
         "Noninterest-bearing share (%)": 100 * nonbearing / total, "SEC filing": source}
        for (name, _, _, source), (_, _, _, _, total), (bearing, nonbearing)
        in zip(PEERS, PEER_OPERATIONS, PEER_DEPOSIT_MIX, strict=True)
    ]


def bank_peer_operating_rows():
    """Q3 and September-end holding-company observations; efficiency is an ATLAS proxy."""
    rows = []
    for (name, _, _, source), (nii, other, expense, provision, deposits) in zip(PEERS, PEER_OPERATIONS, strict=True):
        revenue = nii + other
        rows.append({"Holding company": name, "Quarter ended": "2026-09-30",
                     "Net interest income (USDm)": nii, "Noninterest revenue (USDm)": other,
                     "Operating expense before provisions (USDm)": expense,
                     "Pre-provision earnings proxy (USDm)": revenue - expense,
                     "Expense / revenue proxy (%)": 100 * expense / revenue,
                     "Credit provision (USDm)": provision, "Period-end deposits (USDm)": deposits,
                     "SEC filing": source})
    return rows

def deposit_cost_sensitivity(interest_bearing, noninterest_bearing, repricing_share_pct,
                             rate_increase_bp, migration_pct, migrated_rate_pct, year_fraction):
    """Funding cost on repriced existing deposits and a separate noninterest-bearing migration cohort."""
    if (not all(math.isfinite(x) for x in (interest_bearing, noninterest_bearing, repricing_share_pct,
                                          rate_increase_bp, migration_pct, migrated_rate_pct, year_fraction))
            or min(interest_bearing, noninterest_bearing, rate_increase_bp, migrated_rate_pct) < 0
            or not 0 <= repricing_share_pct <= 100 or not 0 <= migration_pct <= 100
            or not 0 < year_fraction <= 1):
        raise ValueError("Use nonnegative balances and rates with valid shares and time fraction.")
    repriced = interest_bearing * repricing_share_pct / 100
    migrated = noninterest_bearing * migration_pct / 100
    existing_cost = repriced * rate_increase_bp / 10000 * year_fraction
    migration_cost = migrated * migrated_rate_pct / 100 * year_fraction
    return {"Repriced balances (USDm)": repriced, "Migrated balances (USDm)": migrated,
            "Incremental cost from repricing (USDm)": existing_cost,
            "Incremental cost from migration (USDm)": migration_cost,
            "Total incremental funding cost (USDm)": existing_cost + migration_cost}


# Q3 2026 Form 10-Qs. Allowances cover funded loans. Charge-offs are quarterly USDm.
PEER_LOAN_LOSS = (
    (26272, 2200, 1.75, "Retained loans; charge-offs rounded per filing"),
    (13005, 1349, 100 * 13005 / 1251260, "Loans and leases before loan allowance"),
    (20091, 2217, 100 * 20091 / 819705, "Reported loans net of unearned income, before loan allowance"),
    (13819, 983, 1.32, "Issuer-reported ratio of loan allowance to total loans"),
    (7815, 523, 100 * 7815 / 415247, "Loans before funded loan allowance"),
)


def bank_peer_loan_loss_rows():
    """Comparable funded allowance and quarterly loss observations with disclosed denominator scope."""
    return [
        {"Holding company": name, "As of and quarter ended": "2026-09-30",
         "Funded loan loss allowance (USDm)": allowance, "Quarterly net loan charge-offs (USDm)": chargeoffs,
         "Funded loan allowance / loan basis (%)": ratio, "Loan basis and precision": scope,
         "SEC filing": source}
        for (name, _, _, source), (allowance, chargeoffs, ratio, scope)
        in zip(PEERS, PEER_LOAN_LOSS, strict=True)
    ]


# Q3 2026 consolidated holding-company filing disclosures. Return percentages
# retain issuer annualization conventions and reported precision.
PEER_REPORTED_RETURNS = (
    (15305, 2.48, "Managed net yield on average interest-earning assets", 1.21, 17., 20.),
    (6933, 2.16, "Fully taxable-equivalent net interest yield", .79, 9.41, 12.60),
    (5245, 2.43, "Taxable-equivalent net interest margin", .69, 10.1, 11.5),
    (5951, 2.43, "Taxable-equivalent net interest margin", 1.05, 13.8, 16.3),
    (2202, 2.84, "Taxable-equivalent net interest margin", 1.25, 13.6, 18.5),
)


def bank_peer_return_rows():
    return [
        {"Holding company": name, "Quarter ended": "2026-09-30",
         "Reported net income (USDm)": income,
         "Reported net interest margin or yield (%)": margin, "Margin basis": basis,
         "Reported ROA (%)": roa, "Reported common ROE (%)": roe, "Reported ROTCE (%)": rotce,
         "SEC filing": source}
        for (name, _, _, source), (income, margin, basis, roa, roe, rotce)
        in zip(PEERS, PEER_REPORTED_RETURNS, strict=True)
    ]


# Standardized Basel III amounts in USDm. BAC publishes RWA rounded to USDb.
PEER_STANDARDIZED_CAPITAL = (
    (304146, 324229, 367011, 2177516, 1, "Capital Risk Management"),
    (198407, 223370, 259252, 1821000, 1000, "Table 8"),
    (157415, 179445, 214326, 1232261, 1, "Capital Resources"),
    (134561, 151246, 182170, 1341319, 1, "Table 29"),
    (55023, 62267, 72844, 508174, 1, "Table 10"),
)


def bank_peer_capital_rows():
    return [
        {"Holding company": name, "Reporting date": "2026-09-30",
         "Reported CET1 capital (USDm)": cet1, "Reported Tier 1 capital (USDm)": tier1,
         "Reported total capital (USDm)": total, "Reported standardized RWA (USDm)": rwa,
         "RWA reporting increment (USDm)": precision,
         "Reported standardized CET1 (%)": ratio,
         "Calculated standardized CET1 (%)": round(100 * cet1 / rwa, 4),
         "Source section": section, "SEC filing": source}
        for (name, ratio, _, source), (cet1, tier1, total, rwa, precision, section)
        in zip(PEERS, PEER_STANDARDIZED_CAPITAL, strict=True)
    ]


# Loan balances exclude foreclosed assets. Keep the lender's classification.
PEER_PROBLEM_LOANS = (
    (4550 + 4966, "Calculated nonaccrual loans",
     "Consumer and wholesale disclosures. Includes wholesale held-for-sale and fair-value loans."),
    (2610 + 2934, "Calculated nonperforming loans and leases",
     "Consumer and commercial rollforwards, Tables 25 and 31. Excludes foreclosed properties."),
    (1732 + 1522, "Calculated nonaccrual loans",
     "Corporate and consumer delinquency disclosures. Excludes corporate fair-value loans."),
    (7060, "Reported nonaccrual loans", "Table 17. Excludes $299m of foreclosed assets."),
    (1284, "Reported nonperforming loans", "Table 6. Excludes other real estate and other assets."),
)


def bank_peer_problem_loan_rows():
    return [
        {"Holding company": name, "Reporting date": "2026-09-30", "Loan balance (USDm)": balance,
         "Disclosure basis": basis, "Scope and reconciliation": scope, "SEC filing": source}
        for (name, _, _, source), (balance, basis, scope)
        in zip(PEERS, PEER_PROBLEM_LOANS, strict=True)
    ]


# Consolidated holding-company disclosures for the same fiscal quarter.
PEER_LIQUIDITY = (
    (113, "Compliant during the quarter", "Liquidity Risk Management"),
    (113, "Compliant at quarter-end", "Liquidity Risk"),
    (114, "Compliant for the quarter", "Liquidity Risk"),
    (122, "Compliant at quarter-end", "Table 24 and Liquidity Risk Management"),
    (109.1, "Compliant at quarter-end", "Liquidity Risk Management"),
)


def bank_peer_liquidity_rows():
    return [
        {"Holding company": name, "Quarter ended": "2026-09-30",
         "Reported quarterly average LCR (%)": lcr,
         "Reported NSFR compliance": nsfr, "Source section": section, "SEC filing": source}
        for (name, _, _, source), (lcr, nsfr, section) in zip(PEERS, PEER_LIQUIDITY, strict=True)
    ]


# Period-end consolidated loan balances before credit allowances, USDm.
PEER_FUNDING_BALANCE_SHEET = (
    (1584641, 821755, 460160, 71339, 703392, "Investment securities net of allowance"),
    (1251260, 842034, 318687, 62230, 315418, "Total debt securities"),
    (819705, 472766, 345785, 61518, 410174, "Total investments including equity securities"),
    (1048113, 255772 + 192584, 182851, 38192, 220519, "AFS and HTM debt securities at carrying value"),
    (415247, 153151, 51996, 21044, None, "Reported investment securities"),
)


def bank_peer_wholesale_funding_rows():
    return [
        {"Holding company": name, "Reporting date": "2026-09-30",
         "Loans before credit allowance (USDm)": loans, "Reported deposits (USDm)": deposits,
         "Calculated loans / deposits (%)": round(100 * loans / deposits, 2),
         "Reported long-term debt (USDm)": debt, "Reported short-term borrowings (USDm)": short_term,
         "Separate securities financing line (USDm)": secured, "Reported securities or investments (USDm)": securities,
         "Investment scope": scope, "SEC filing": source}
        for (name, _, _, source), (_, _, _, _, deposits), (loans, securities, debt, short_term, secured, scope)
        in zip(PEERS, PEER_OPERATIONS, PEER_FUNDING_BALANCE_SHEET, strict=True)
    ]


# Quarter-average interest-bearing balances, quarterly expense and annualized issuer rate.
PEER_DEPOSIT_COST = (
    (2078869, 11398, 2.18),
    (1485388, 7605, 2.03),
    (1323057, 9210, 2.76),
    (1131748, 5845, 2.05),
    (445636, 2491, 2.22),
)


def bank_peer_nsfr_rows():
    """June 2026 consolidated holding-company regulatory disclosures."""
    disclosures = {
        0: (2600532, 2328992, 112.0, "https://jpmorganchaseco.gcs-web.com/static-files/ed41e264-ff8b-4fb7-ac04-362871839f5c"),
        1: (1973940, 1685468, 117.1, "https://d1io3yog0oux5.cloudfront.net/_b490940a6bf32fa6249f5bfc0a2513eb/bankofamerica/db/879/10597/pdf/1Q+and+2Q+2026+Pillar+3+U.S.+Net+Stable+Funding+Ratio+Disclosure+-+++Final_ADA.pdf"),
        2: (1351857, 1217967, 111.0, "https://www.citigroup.com/rcs/citigpa/storage/public/q2-2026-nsfr-public-disclosure.pdf"),
        3: (1345141, 1105236, 122.0, "https://www.wellsfargo.com/assets/pdf/about/investor-relations/basel-disclosures/2026-q1-q2-nsfr-disclosure.pdf"),
    }
    return [
        {"Holding company": name, "Quarter ended": "2026-06-30",
         "Weighted available stable funding (USDm)": available,
         "Weighted required stable funding (USDm)": required,
         "Reported NSFR (%)": rate, "Regulatory disclosure": source}
        for index, (available, required, rate, source) in disclosures.items()
        for name in (PEERS[index][0],)
    ]


def bank_peer_short_term_cost_rows():
    """Original Q3 average-balance lines with issuer-specific funding perimeters."""
    lines = (
        (58618, 590, 4.00, "Short-term borrowings", "Federal funds and securities financing appear separately."),
        (204194, 2239, 4.35, "Short-term borrowings and other interest-bearing liabilities",
         "Includes other interest-bearing liabilities. Federal funds and securities financing appear separately."),
        (174829, 2267, 5.14, "Short-term borrowings and other interest-bearing liabilities",
         "Total of U.S. and non-U.S. offices. Securities financing appears separately."),
        (37444, 385, 4.08, "Short-term borrowings", "Federal funds and securities financing appear separately."),
        (17158, 198, 4.58, "Total short-term borrowings",
         "Includes federal funds purchased, repos, commercial paper and other short-term borrowings."),
    )
    return [
        {"Holding company": name, "Quarter ended": "2026-09-30",
         "Reported average balance (USDm)": balance, "Quarterly interest expense (USDm)": expense,
         "Reported annualized rate (%)": rate, "Issuer line": label, "Funding scope": scope, "SEC filing": source}
        for (name, _, _, source), (balance, expense, rate, label, scope) in zip(PEERS, lines, strict=True)
    ]


def bank_peer_long_term_debt_cost_rows():
    """Reported debt cost from each issuer's Q3 average balance and rate schedule."""
    inputs = (
        (380063, 4660, 4.86, "Consolidated average balance sheets, interest and rates, p. 191",
         "VIE beneficial interests and trading liabilities appear separately."),
        (247313, 3075, 4.95, "Table 6, Quarterly Average Balances and Interest Rates",
         "Interest includes risk-management contracts. Certain structured notes appear separately."),
        (177347, 2431, 5.44, "Average Balances and Interest Rates, long-term debt total",
         "Excludes specified hybrid instruments and VIE beneficial interests."),
        (179806, 2427, 5.40, "Table 2, Average Balances, Yields and Rates Paid",
         "Long-term debt line. Short-term borrowing and securities financing appear separately."),
        (56133, 617, 4.37, "Consolidated Daily Average Balance Sheet and Related Yields and Rates",
         "Long-term debt line. Commercial paper and repurchase agreements are in short-term borrowing."),
    )
    return [
        {"Holding company": name, "Quarter ended": "2026-09-30",
         "Average long-term debt (USDm)": balance, "Quarterly interest expense (USDm)": expense,
         "Reported annualized rate (%)": rate, "Source section": section,
         "Issuer scope": scope, "SEC filing": source}
        for (name, _, _, source), (balance, expense, rate, section, scope) in zip(PEERS, inputs, strict=True)
    ]


def bank_peer_deposit_cost_rows():
    return [
        {"Holding company": name, "Quarter ended": "2026-09-30",
         "Average interest-bearing deposits (USDm)": balance,
         "Quarterly deposit interest expense (USDm)": expense,
         "Reported annualized deposit rate (%)": rate, "SEC filing": source}
        for (name, _, _, source), (balance, expense, rate)
        in zip(PEERS, PEER_DEPOSIT_COST, strict=True)
    ]


# Q3 2026 Form 10-Q portfolio components, before credit allowances, USDm.
PEER_LOAN_MIX = (
    (393102 + 252697, 938842, "Note 12", "Consumer plus cards versus wholesale. Includes held-for-sale and fair-value loans in the Note 12 total."),
    (490949, 760311, "Note 5", "Consumer versus commercial loans and leases, including the fair-value option."),
    (418417, 401288, "Allowance for credit losses on loans", "Consumer versus corporate loans, net of unearned income and before allowance."),
    (400968, 647145, "Table 10", "Consumer versus commercial loans, as classified by Wells Fargo."),
    (116806 + 41587 + 44589, 158814 + 53451, "Loans and allowance for credit losses", "Retail combines residential mortgages, credit cards and other retail. Commercial includes leases and CRE."),
)


def bank_peer_loan_mix_rows():
    return [
        {"Holding company": name, "Reporting date": "2026-09-30",
         "Consumer or retail (USDm)": retail, "Other portfolio (USDm)": other,
         "Loans before credit allowance (USDm)": total, "Consumer or retail share (%)": 100 * retail / total,
         "Issuer portfolio scope": scope, "Source section": section, "SEC filing": source}
        for (name, _, _, source), (retail, other, section, scope), (total, *_) in
        zip(PEERS, PEER_LOAN_MIX, PEER_FUNDING_BALANCE_SHEET, strict=True)
    ]
