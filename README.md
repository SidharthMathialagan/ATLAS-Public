# ATLAS · Financial research and corporate credit intelligence

ATLAS is an independent financial research workstation that connects market performance, financial statements, valuation and borrower repayment capacity. It shows the inputs behind each result and where the available evidence ends.

## Kroger · Why repayment timing matters

Kroger reported **$7.311bn in FY2025 operating cash flow**. ATLAS calculates **$3.456bn after cash PP&E**, **$5.222bn in EBITDA** and **3.36× gross leverage** on **$17.566bn of funded debt**. [Kroger Form 10-K](https://www.sec.gov/Archives/edgar/data/56873/000110465926037723/kr-20260131x10k.htm)

| Base scenario | Equal allocation | FY2025 cash-flow timing |
| --- | ---: | ---: |
| Annual debt-service coverage proxy | 1.61× | 1.61× |
| October-period coverage proxy | 0.72× | 0.09× |
| October cash available for debt service | $1,048.36m | $126.84m |
| October scheduled debt service | $1,465.35m | $1,465.35m |
| Modeled unmet funding | $0m | $0m |

The historical timing case changes when modeled operating cash and cash PP&E land. Annual amounts and financing assumptions stay fixed. October cash generation covers less of the scheduled payments in the seasonal case. Accumulated cash and assumed financing cover the modeled uses at period end. The financing proceeds, access to revolving credit and payment timing are analyst assumptions. The coverage proxy does not establish definitive DSCR, covenant compliance or a lending decision. [Kroger source and audit methodology](credit/kroger_fy2025/README.md) · [Liquidity methodology](credit/kroger_fy2025/LIQUIDITY_BRIDGE.md)

[Credit overview](docs/screenshots/01-kroger-credit-overview.png) · [Equal timing](docs/screenshots/02-kroger-equal-allocation.png) · [Historical timing](docs/screenshots/03-kroger-historical-seasonality.png) · [Seasonal liquidity](docs/screenshots/04-kroger-seasonal-liquidity.png)

![ATLAS Kroger debt-service coverage with historical cash-flow timing](docs/screenshots/03-kroger-historical-seasonality.png)

## What you can explore

| Access | Scope |
| --- | --- |
| Local workstation | One- and three-session market studies, peer comparisons, SEC financial statements, EPS and valuation attribution, operating stress, credit analysis and reports. Local live-data use is subject to provider terms and SEC access requirements. |
| Public source | Application code, financial methodology, selected filing extracts, synthetic market tests and Kroger screenshots. Public viewing does not grant a general software licence. |
| Public Preview entry point | Reviewed corporate credit, Treasury and bank cases with conditional scenarios and source-linked exports. Live SEC, live market retrieval and arbitrary ticker lookup are disabled. |

Market-model residuals and observed peer spreads answer different questions. Valuation attribution reconciles historical price changes mathematically. Union Pacific illustrates a balance-sheet and financing reconciliation where the evidence is insufficient for timed debt-service projections. ATLAS supports research and education, with no investment recommendations, credit ratings or automated lending decisions.

## ATLAS 2.4 · Treasury, refinancing and Bank Risk

Open the [hosted Public Preview](https://atlas-credit.streamlit.app/) and expand **Find a case by company or analysis**.

- **Treasury & Debt Intelligence** shows five reviewed borrower schedules, cumulative maturity buckets and a cross-borrower comparison. Home Depot’s instrument ledger distinguishes carrying value, contractual principal and sourced dates. The shared funding model shows how operating cash, refinancing costs and facility access affect annual liquidity.
- **FX and covenants** covers gross currency scenarios for Verizon, Walmart and the historical ExxonMobil predecessor. Caterpillar’s parent net worth is reconciled to the executed credit agreement. Cat Financial’s observations use a separate borrower perimeter.
- **Credit Intelligence** retains Kroger’s timing and reverse stress cases, the Walmart–Verizon cash comparison, and Home Depot. JPMorgan’s Bank Risk case compares five holding companies across profitability, portfolio mix, credit losses, funding, capital and regulatory liquidity.

Check each case’s reporting date and debt scope before comparing. Conditional scenarios depend on analyst assumptions about cash, funding and refinancing availability. See the [Treasury preview notes](TREASURY_PREVIEW.md) for the published scope.

## Run locally

Use Python 3.13.

```sh
python3.13 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m streamlit run public_preview.py --server.address=127.0.0.1
```

To open the full workstation locally, run `python -m streamlit run app.py --server.address=127.0.0.1 --server.port=8502`. Local SEC access requires an operator contact. Use the empty example in `settings.example.toml` for private configuration. Offline use requires no contact.

```sh
python -m unittest discover -p '*_qa.py' -q
python -m unittest discover -s credit/kroger_fy2025 -q
```

The offline suite uses synthetic prices and selected public filing extracts. Optional private archive checks skip when those files are absent. [Release workflow and hosting](DEVELOPING.md)

## Reverse stress testing · 2.2.0

In **Credit Stress Testing**, select **Open reverse stress testing**. Choose the starting scenario, timing assumption and analytical coverage target. The view finds sampled crossings for coverage, cash reserves, revolving credit exhaustion and unmet funding. It also shows how the result changes without modeled refinancing.

In the Kroger equal-timing case, removing refinancing brings modeled unmet funding forward from about **4.42 pp** to **3.60 pp** of additional EBITDA margin compression, even as the annual coverage breach moves slightly later. These are conditional model results. [Methodology and reproduction](credit/kroger_fy2025/REVERSE_STRESS.md)

## ATLAS 2.3 · Borrower evidence and historical cases

The offline preview adds **Walmart**, **Verizon** and a cash-investment comparison. Their evidence supports historical financial analysis. Kroger remains the documented funding and reverse stress case. [Historical case reconciliation](credit/HISTORICAL_CASES.md)

The full local workstation includes expanded borrower evidence, an analyst-defined Kroger fixed-cost alternative and a separate JPMorgan holding-company earnings sensitivity. Live SEC validation requires a privately configured operator contact. The hosted entry point continues using reviewed offline data. [Borrower methodology](credit/SEC_BORROWER_EVIDENCE.md) · [Operating costs](credit/kroger_fy2025/OPERATING_COSTS.md) · [Bank risk](credit/BANK_RISK.md)

## ATLAS 2.3.2 · Live validation and expanded offline cases

The offline preview adds Home Depot's debt structure, JPMorgan holding-company evidence and a standardized CET1 peer comparison. Kroger's fixed-cost controls are available alongside its original scenario model. The local workstation adds source-reviewed instrument and facility evidence, borrower operating models, and verified SEC registrant routing. Live retrieval remains disabled in the hosted entry point. [Validation and scope](credit/COMPLETION_231.md)
