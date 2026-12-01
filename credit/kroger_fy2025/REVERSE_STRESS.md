# Kroger reverse stress methodology

Use Credit Intelligence → Credit Stress Testing → Open reverse stress testing. Choose a starting scenario and Cash timing at the top of Credit Intelligence. The default focus uses reductions in the assumed revenue growth rate, measured in percentage points from the selected starting case. A 10 pp shock to +2% growth gives −8% growth, equivalent to roughly 9.8% less projected revenue than the starting projection. Margin compression is an additional change in percentage points. Cash stresses are in USD millions. Financing-rate shocks increase both the new borrowing and draw coupons. A discrete comparison separately removes all modeled refinancing proceeds and associated fees and interest.

The existing liquidity bridge generates each trial. EBITDA changes flow dollar-for-dollar into pre-interest operating cash as an explicit model assumption. Incremental working capital reduces cash without changing EBITDA. Cash PP&E includes lease buyouts and a maintenance split is unavailable. Accessible revolver inputs represent usable opening headroom after any pre-existing constraints reflected by the analyst. Incremental draws start at zero, accrue interest from the next model period and can be repaid when modeled. Usable cash and finance access are scenario assumptions.

| Threshold | Definition |
| --- | --- |
| Annual coverage | Annual cash available for service divided by annual scheduled principal, interest and gross finance leases falls strictly below the chosen analytical target. |
| Period coverage | The same ratio for a chosen bucket, the weakest bucket or the first chronological bucket below target. A nonpositive denominator is unavailable. |
| Minimum cash | Closing cash after permitted financing is more than $0.01m below the selected buffer in any bucket. |
| Revolver exhaustion | Incremental borrowing exceeds $0.01m and remaining accessible headroom is below $0.01m in any bucket. Zero opening access is unavailable for draw-based exhaustion. |
| Unmet funding | The first modeled period with more than $0.01m unmet after available cash and permitted financing. |
| Contractual covenant | Unavailable. Independently verified contract-defined leverage inputs are incomplete. |

The full-range scan uses 200 equal intervals and refines the first sampled pass-to-breach transition with up to 12 bisections. Verify the safe and breaching endpoints. The interface also shows sampled recoveries and non-monotonic clearance changes. Narrow or discontinuous crossings between samples can go undetected. An out-of-range finding applies only to the tested range. Numeric brackets are solver precision, conditional on projections. The sensitivity matrix uses at most 49 trials, with overlapping findings rather than risk classes.

The search covers up to 100 pp of revenue growth deterioration with a nonnegative sales floor, 20 pp of margin compression, $12bn of additional working capital or cash PP&E, all accessible facility headroom, up to 20 pp of extra financing coupon within a 100% coupon ceiling, and refinancing proceeds or fees within the starting feasible amount. Fees and proceeds are not paired because their bounds are coupled. No external provider requests are needed.

## Base-case reproduction

For a 1.0× annual target, equal allocation gives a revenue shock of about 30.48 pp, margin compression about 1.057 pp, or $1,591.70m of additional working-capital use. October already breaches the period target at the starting point with either cash timing. The model does not exhaust the base-case revolver or show unmet funding across the tested revenue-only range. Margin compression exhausts accessible credit around 3.929 pp and reaches modeled unmet funding around 4.418 pp under equal timing. Without refinancing those points move to 3.114 pp and 3.603 pp while the annual coverage trigger moves to 1.069 pp. Historical timing with refinancing gives about 3.926 pp and 4.416 pp. Its impact is larger on the October coverage ratio than on the eventual modeled January payment gap.

The scenario measures conditional liquidity, not legal default or insolvency. Model periods can miss intra-period shortages. Reconcile borrowing conditions, usable cash, actual instrument dates and refinance commitments separately.
