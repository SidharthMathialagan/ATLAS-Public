# Kroger FY2025 credit audit

**Borrower and date.** The Kroger Co., January 31, 2026. Statements and covenant calculations use the consolidated group. The 10-K identifies the revolving facility as unsecured and unguaranteed by subsidiaries at that date. The financial data freeze uses disclosures through March 31, 2026. The August interim snapshot and October financing are separate overlays. Figures are USD millions unless indicated.

To reproduce, run `python3 audit.py > audit_schedule.csv` from this directory. Run `python3 -m unittest discover -s . -v` to check the calculation. The ledger marks reported values, calculations, proxies and unavailable values. `facts.csv` and `maturities.csv` preserve normalized filing inputs. `sources.csv` maps source IDs to the filing, filing date and link. Cash outflows appear as positive amounts on standalone input rows and as signed amounts inside the operating cash-flow bridge.

## Cash generation and servicing

| Measure | FY2023 | FY2024 | FY2025 | TTM to Aug. 15, 2026 |
|---|---:|---:|---:|---:|
| Operating cash flow | 6,788 | 5,794 | 7,311 | 6,708 |
| Cash PP&E payments including lease buyouts | 3,904 | 4,017 | 3,855 | 4,324 |
| Cash left after those payments | 2,884 | 1,777 | 3,456 | 2,384 |

FY2023 had 53 weeks. The August column rolls the audited year forward by replacing the first two quarters of FY2025 with their FY2026 counterparts. The cash-flow bridge reconciles FY2025 consolidated net earnings of $1,024m to $7,311m with zero residual. The $2,497m fulfillment-network charge was a major reconciling item. Note 9 separately identifies the roughly $350m Ocado termination cash payment split between operating activities ($104m) and financing activities ($246m). The latter sits within $540m of combined debt and finance-lease payments. The three main operating balance movements contributed $415m to cash flow, mostly through accounts payable. Receivables, LIFO carrying inventory and accounts payable imply a $513m release on the balance sheet. The $98m gap remains unallocated across differences in the two presentations. The cash-flow release could reverse in later periods. [10-K statements and Note 9](https://www.sec.gov/Archives/edgar/data/56873/000110465926037723/kr-20260131x10k.htm) · [August 10-Q](https://www.sec.gov/Archives/edgar/data/56873/000110465926108926/kr-20260815x10q.htm)

The $3,855m of cash PP&E payments includes $33m of lease buyouts. Excluding those payments leaves $3,822m. Adding the $40m construction-payable adjustment reconciles to Kroger's $3,862m capital-investment measure. The filings reviewed did not establish a maintenance capex split. After cash dividends of $885m and share repurchases of $2,699m, the $3,456m figure falls to negative $128m before other cash flows. Keep discretionary distributions separate when assessing contractual debt service. [10-K cash-flow statement](https://www.sec.gov/Archives/edgar/data/56873/000110465926037723/kr-20260131x10k.htm)

Reported net interest expense was $639m. EBIT covered that expense 2.96× and ATLAS EBITDA covered it 8.17×. The gross cash interest disclosure of $832m covers long-term debt including finance leases, of which $89m is finance-lease interest. The gap to $633m of cash paid for net interest equals the approximately $199m reported as accrued interest income. This is an arithmetic check. Cash receipts and all borrowing-only accrual components were not independently identified. The schedule uses CFO plus reported net cash interest as a pre-interest CFO proxy. Dividing $7,944m by $832m gives **9.55× historical long-term cash interest coverage** on that assumption, before capex and principal. Matched principal, interest and cash available for debt service are needed for DSCR. [10-K statements and Notes 5 and 9](https://www.sec.gov/Archives/edgar/data/56873/000110465926037723/kr-20260131x10k.htm)

## Funded debt, maturities and liquidity

Audited gross funded debt is **$17,566m**, comprising $15,875m of non-lease debt and $1,691m of finance leases. Note 9 reconciles finance-lease payments of $2,198m less $507m of imputed interest to that liability. Operating lease liabilities of $7,126m sit separately, with rent retained in earnings and operating cash flow. The March earnings release reported $17,554m gross debt. Audited current debt is $23m higher and audited noncurrent debt is $11m lower, leaving a $12m difference in total. The 10-K's Notes 5 and 9 tie to the audited balance sheet. The source of the difference from the earnings release remains unresolved. [10-K balance sheet and Notes 5 and 9](https://www.sec.gov/Archives/edgar/data/56873/000110465926037723/kr-20260131x10k.htm) · [Earnings release Table 5](https://www.sec.gov/Archives/edgar/data/56873/000110465926023800/tm267907d1_ex99-1.htm)

| Fiscal bucket | Non-lease debt principal | Non-lease debt interest | Finance lease gross payments | Operating lease gross payments |
|---|---:|---:|---:|---:|
| 2026 | 1,366 | 735 | 482 | 962 |
| 2027 | 606 | 705 | 165 | 914 |
| 2028 | 665 | 693 | 165 | 852 |
| 2029 | 557 | 661 | 157 | 792 |
| 2030 | 1,035 | 636 | 149 | 742 |
| Thereafter | 11,646 | 10,160 | 1,080 | 5,859 |
| Total | 15,875 | 13,590 | 2,198 | 10,121 |

FY2026 funded cash payments total $2,583m, including the principal and interest embedded in the $482m finance-lease line once. Interest uses the issuer's January 31 rate assumptions for the disclosed schedule, with fixed and swapped rates where applicable. The fiscal buckets do not establish exact rolling 12- and 24-month obligations. October financing is kept out of this table. [10-K contractual obligations and Notes 5 and 9](https://www.sec.gov/Archives/edgar/data/56873/000110465926037723/kr-20260131x10k.htm)

| Snapshot | Consolidated cash and temporary investments | Revolver commitment | Capacity-reducing letters of credit | Draws / backed commercial paper | Indicated undrawn |
|---|---:|---:|---:|---:|---:|
| Jan. 31, 2026 | 3,334 | 2,750 | 3 | 0 / 0 | 2,747 |
| Aug. 15, 2026 | 1,676 | 2,750 | 4 | 0 / 0 | 2,746 |

The facility matures September 13, 2029 absent an extension. The indicated commitment is subject to borrowing conditions. The schedule excludes the conditional accordion. Consolidated cash disclosure does not establish usable cash at each obligor. ATLAS eligible cash and net leverage therefore remain blank. The October 5 8-K records issuance of $650m at 5.80% due 2032 and $850m at 6.20% due 2036. The prospectus says proceeds were intended to refinance October maturities and fund general corporate purposes. The repayment amount and settlement remain unverified in this schedule. [10-K Note 5](https://www.sec.gov/Archives/edgar/data/56873/000110465926037723/kr-20260131x10k.htm) · [August 10-Q](https://www.sec.gov/Archives/edgar/data/56873/000110465926108926/kr-20260815x10q.htm) · [Prospectus](https://www.sec.gov/Archives/edgar/data/56873/000110465926111923/tm2625941-2_424b5.htm) · [October 8-K](https://www.sec.gov/Archives/edgar/data/56873/000110465926113599/tm2626754d1_8k.htm)

## Leverage and the revolver covenant

| View | Debt basis | EBITDA basis | Ratio |
|---|---:|---:|---:|
| ATLAS historical gross | 17,566 | 5,222 | 3.36× |
| Issuer investor presentation | 14,448 | 8,224 | 1.76× |
| Contractual as reported in the 10-K | Unavailable independently | Unavailable independently | 1.54× |
| Independent contractual reconstruction | Unavailable | Unavailable | Unavailable |

ATLAS EBITDA is the audited $1,890m operating profit plus overlapping operating-statement D&A of $3,332m, with no discretionary addbacks. Kroger's disclosed $5,379m retail segment FIFO EBITDA ties to that sum plus the $157m LIFO charge. The issuer's separate $8,224m Table 5 denominator is reproduced from attributable earnings and its signed adjustments, including $2,497m of network impairment and related charges. Table 5 describes adjusted EBITDA by reference to the agreement and pairs it with its own $14,448m investor net debt, which subtracts $3,106m of temporary investments from $17,554m of reported debt. The earnings release does not supply the signed lender schedule. [10-K statements and segment note](https://www.sec.gov/Archives/edgar/data/56873/000110465926037723/kr-20260131x10k.htm) · [Earnings release Table 5](https://www.sec.gov/Archives/edgar/data/56873/000110465926023800/tm267907d1_ex99-1.htm)

Sections 1.01 and 5.03 require quarter-end agreement-defined net debt divided by rolling four-quarter consolidated EBITDA. Net debt starts with contractual Debt and deducts qualifying real-estate debt investments, Permitted Investments and capped Ocado exclusions. Ocado sites require written designation, no more than 20 sites, a five-year inclusion limit and a ten-year straight-line amortization basis for eligible amounts. The cap is $130m per site and $2,600m in total. The EBITDA definition uses contractual consolidated net income, D&A, net interest excluding estimated interest on designated Ocado sites, federal and state income taxes, qualifying unusual items and LIFO charges or credits. Acquisitions and dispositions during the rolling period require first-day pro forma treatment. The signed amendment adjusts Acorn-related timing and leaves these definitions and the January threshold intact. Albertsons did not close. The separate temporary 4.00× acquisition reset requires qualifying cash consideration of at least $1bn and written notice. Kroger disclosed 3.50× as applicable and compliance at January 31. Ratio headroom on the issuer-reported result is **1.96×**. [Executed credit agreement](https://www.sec.gov/Archives/edgar/data/56873/000110465924099745/tm2423778d2_ex10-1.htm) · [Executed amendment](https://www.sec.gov/Archives/edgar/data/56873/000110465924107383/tm2425919d1_ex10-1.htm) · [10-K MD&A and Note 5](https://www.sec.gov/Archives/edgar/data/56873/000110465926037723/kr-20260131x10k.htm)

The 1.54× is a reported observation. As a diagnostic only, assuming the lender denominator equals $8,224m, 1.54× implies $12,665m of net debt at the displayed ratio, or approximately $12,624m–$12,706m given conventional rounding. The midpoint diagnostic is $1,783m below the investor presentation. The difference is unallocated. Actual permitted investment and real-estate schedules, lender debt balances, Ocado designation and lease calculations, and exact lender EBITDA adjustments are required to reproduce the contractual ratio. The $2,600m exclusion cap supplies a maximum under the agreement. It supplies no evidence of amount used.

## Next milestone

Build a dated 12-month sources-and-uses model with and without refinancing before building the UI. Prioritize the maturity-by-instrument ledger, mandatory finance-lease cash payments, interest and October debt settlement, then match opening borrower-usable cash and facility availability against cash-generation downside and committed uses. Use a clearly labelled total-capex proxy if maintenance data remains unavailable. Keep contractual covenant sensitivity pending lender-calculation inputs, and surface unverified inputs as gaps in the debt-service and liquidity outputs.
