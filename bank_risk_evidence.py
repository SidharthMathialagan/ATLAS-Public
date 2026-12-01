"""Reviewed Q3 2026 10-Q extracts. All figures are holding-company scope unless labeled."""
JPM = "https://www.sec.gov/Archives/edgar/data/19617/000162828026069523/jpm-20260930.htm"
PEERS = (
    ("JPMorgan Chase & Co.", 14.0, 11.5, JPM),
    ("Bank of America Corporation", 10.9, 10.0, "https://www.sec.gov/Archives/edgar/data/70858/000007085826000548/bac-20260930.htm"),
    ("Citigroup Inc.", 12.77, 11.6, "https://www.sec.gov/Archives/edgar/data/831001/000083100126000056/c-20260930.htm"),
    ("Wells Fargo & Company", 10.03, 8.50, "https://www.sec.gov/Archives/edgar/data/72971/000007297126000327/wfc-20260930.htm"),
    ("U.S. Bancorp", 10.8, None, "https://www.sec.gov/Archives/edgar/data/36104/000003610426000058/usb-20260930.htm"),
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
