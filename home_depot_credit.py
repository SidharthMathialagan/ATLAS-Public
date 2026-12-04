"""Home Depot fiscal 2025 annual disclosure reconciliation and conditional funding."""
from datetime import date

import pandas as pd
import streamlit as st

from borrower_scenarios import carrying_reconciliation, funding_bridge, integrated_refinancing, refinancing_terms
from credit_reverse import scan
from treasury_debt import home_depot_notes, note_maturity_bounds
from report_pdf import build_research_pdf

RATE_EXPOSURE_GUIDE_TITLE = "Understand the Metrics · Principal, carrying value and rate exposure"
SOURCE = "https://www.sec.gov/Archives/edgar/data/354950/000035495026000092/thd2025ars.pdf"
COMMERCIAL_PAPER_BACKSTOP_NOTE = (
    "At 1 February 2026, Home Depot reported $11.0bn of backup facilities supporting "
    "its $11.0bn commercial paper programme. Outstanding commercial paper was $4.5bn. "
    "The company reported no backup facility draws and compliance with its facility covenants."
)
BACKUP_FACILITIES = (
    ("Five-year", 3500, "May 2030"),
    ("Amended and restated 364-day", 3500, "July 2026"),
    ("Three-year", 3000, "July 2028"),
    ("Additional 364-day", 1000, "July 2026"),
)
MATURITY = (4684, 3625, 3115, 3852, 2072, 32049)
LEASES = (391, 386, 346, 318, 294, 1856)
SENIOR_NOTES = (("3.00% · April 2026", 1300, 1299), ("5.15% · June 2026", 1500, 1499),
                ("2.125% · September 2026", 1000, 999), ("4.95% · September 2026", 750, 749))
POST_SWAP_FLOATING_PRINCIPAL = 5400  # Item 7A · rounded USDm
REFERENCE_SHOCKS_BP = (50, 100, 200, 300)
NONLEASE_PRINCIPAL = MATURITY[0]
SENIOR_INTEREST = 2000  # issuer rounded near-term amount, includes active swaps
GROSS_FINANCE_LEASE = LEASES[0]
HISTORICAL_CFO = 16325
HISTORICAL_CAPEX = 3679
HISTORICAL_CFADS = HISTORICAL_CFO + 2405 - HISTORICAL_CAPEX


def debt_totals():
    carrying = 47748 + 597 + 2963
    return {
        "Senior note principal (USDm)": 48800, "Senior note carrying value (USDm)": 47748,
        "Principal less carrying adjustments, net (USDm)": 48800 - 47748,
        "Other long-term debt carrying value (USDm)": 597, "Finance leases included in debt (USDm)": 2963,
        "Reconciled long-term carrying total (USDm)": carrying, "Current + noncurrent carrying (USDm)": 4967 + 46341,
        "Contractual nonlease principal across maturity buckets (USDm)": sum(MATURITY),
        "Commercial paper (USDm, outside long-term debt)": 4464,
        "Disclosed backup facilities (USDm, backs commercial paper)": 11000,
        "Post-swap floating principal (USDm, rounded)": POST_SWAP_FLOATING_PRINCIPAL,
    }


def annual_floating_interest_change(shock_bp):
    """USDm under full-year pass-through and constant post-swap principal."""
    return POST_SWAP_FLOATING_PRINCIPAL * shock_bp / 10_000


def home_depot_comparison_row():
    totals = debt_totals()
    return {
        "Borrower": "Home Depot", "Reporting date": "2026-02-01",
        "Debt carrying value (USDm)": totals["Reconciled long-term carrying total (USDm)"],
        "Reported maturity total (USDm)": sum(MATURITY), "First-year maturities (USDm)": MATURITY[0],
        "First-year share (%)": 100 * MATURITY[0] / sum(MATURITY),
        "Operating cash flow (USDm)": HISTORICAL_CFO, "Cash investment (USDm)": HISTORICAL_CAPEX,
        "Operating cash less cash investment (USDm)": HISTORICAL_CFO - HISTORICAL_CAPEX,
        "Reported undrawn revolver (USDm)": None,
        "Reported annual interest increase at +100 bp (USDm)": None,
        "Maturity scope": "Nonlease long-term principal. Carrying debt includes finance leases. "
                          "Commercial paper is outside both amounts.",
        "Source": SOURCE,
    }


def reference_rate_sensitivity():
    return pd.DataFrame({
        "Rate increase (bp)": REFERENCE_SHOCKS_BP,
        "Additional annual interest (USDm)": [
            annual_floating_interest_change(shock) for shock in REFERENCE_SHOCKS_BP
        ],
    })


HOME_DEPOT_PROSPECTUS_MATURITIES = True


def render_home_depot(table_md, *, preview=False, treasury=False):
    st.subheader("Home Depot · Debt structure and annual funding")
    st.caption("Fiscal 2025 Form 10-K · financial position 1 February 2026 · USD millions")
    debt = pd.DataFrame(debt_totals().items(), columns=["Reported or reconciled measure", "USDm"])
    schedule = pd.DataFrame({"Fiscal bucket": ["2026", "2027", "2028", "2029", "2030", "Thereafter"],
                             "Nonlease principal (USDm)": MATURITY, "Gross finance leases (USDm)": LEASES})
    schedule["Cumulative nonlease principal (USDm)"] = schedule["Nonlease principal (USDm)"].cumsum()
    schedule["Cumulative finance lease payments (USDm)"] = schedule["Gross finance leases (USDm)"].cumsum()
    short = pd.DataFrame(SENIOR_NOTES, columns=["Near-term senior note · coupon and maturity month",
                                              "Principal (USDm)", "Carrying value (USDm)"])
    st.dataframe(debt, hide_index=True)
    st.dataframe(short, hide_index=True)
    st.dataframe(schedule, hide_index=True)
    st.caption("Cumulative figures add each fiscal bucket to all earlier buckets. Nonlease principal and "
               "gross finance lease payments have separate totals. Thereafter includes the full remaining schedule.")
    maturity_range_text = ""
    if treasury or not preview:
        notes = home_depot_notes()
        note_frame = pd.DataFrame(notes)
        reviewed = carrying_reconciliation(47748, notes)
        reviewed_carrying = reviewed["Recorded carrying value (USDm)"]
        reviewed_principal = note_frame["Principal (USDm)"].sum()
        st.subheader("Senior note evidence")
        st.metric("Senior note principal reviewed", f"${reviewed_principal:,.0f}m")
        st.write(f"The reviewed tranches cover {reviewed_carrying / 51308:.2%} of long-term carrying value "
                 f"and {reviewed_principal / sum(MATURITY):.2%} of nonlease maturity principal. "
                 "The remaining carrying balance includes finance leases and other long-term debt. "
                 "Whole-portfolio average maturity remains unavailable.")
        bounds = note_maturity_bounds(notes, date(2026, 2, 1))
        if bounds:
            low, high = bounds
            maturity_range_text = (f"Reviewed senior-note principal-weighted maturity: {low:.2f}–{high:.2f} years "
                                   "from 1 February 2026. Bounds use the first and last day of each disclosed month "
                                   "where the exact day is unavailable. The range excludes other debt and leases.")
            st.write(maturity_range_text)
        st.caption(f"Fiscal 2026 principal is ${MATURITY[0]:,}m, or {MATURITY[0] / sum(MATURITY):.2%} of reported nonlease principal.")
        st.dataframe(pd.DataFrame([reviewed]), hide_index=True)
        st.dataframe(note_frame, hide_index=True, column_config={"Source": st.column_config.LinkColumn(),
                                    "Exact maturity source": st.column_config.LinkColumn()})
        st.download_button("Download reviewed notes (CSV)", note_frame.to_csv(index=False),
                           "ATLAS_HD_reviewed_notes.csv", "text/csv")
        if not preview:
            with st.expander("Check outstanding notes against the SEC filing"):
                from requests import RequestException
                from atlas_config import sec_contact
                from financial_engine import get_filing_html
                from treasury_debt import SOURCE as DEBT_HTML
                from treasury_filing import senior_note_ledger_candidates

                key = "hd_senior_note_candidates"
                if st.button("Find outstanding note tables"):
                    st.session_state.pop(key, None)
                    try:
                        st.session_state[key] = senior_note_ledger_candidates(
                            get_filing_html(DEBT_HTML, sec_contact()), date(2026, 2, 1))
                    except (RequestException, ValueError):
                        st.warning("SEC filing retrieval failed. The reviewed ledger remains available above.")
                if key in st.session_state:
                    if not st.session_state[key]:
                        st.info("No supported outstanding-note table was found for the reporting date.")
                    for candidate in st.session_state[key]:
                        table_number = candidate["Filing table"]
                        principal_gap, carrying_gap = candidate["Unexplained differences"]
                        st.write(f"Filing table {table_number}. Unexplained principal difference ${principal_gap:,}m "
                                 f"and carrying difference ${carrying_gap:,}m.")
                        candidate_frame = pd.DataFrame(candidate["Notes"]).assign(Source=DEBT_HTML)
                        st.dataframe(candidate_frame, hide_index=True)
                        st.markdown(f"[Review Home Depot Form 10-K Note 5]({DEBT_HTML})")
                        if st.checkbox("I checked these rows and units against Note 5",
                                       key=f"hd_confirm_notes_{table_number}"):
                            st.download_button("Download locally confirmed notes (CSV)",
                                               candidate_frame.assign(Evidence="Session analyst review").to_csv(index=False),
                                               "ATLAS_HD_candidate_notes.csv", key=f"hd_export_notes_{table_number}")
        with st.expander("Understand the Metrics · Debt and hedge coverage"):
            st.write("The maturity share divides the first fiscal bucket by total nonlease principal. "
                     "For example, $10m due this year out of $100m total is a 10% concentration. "
                     "The contractual senior notes carry fixed coupons. Item 7A separately reports about $5.4bn "
                     "of floating exposure after swaps. The filing identifies the aggregate hedge direction "
                     "and accounting treatment. The reviewed evidence leaves individual swap maturities and reset terms open.")

    st.bar_chart(schedule.set_index("Fiscal bucket")[["Nonlease principal (USDm)", "Gross finance leases (USDm)"]],
                 stack=False, y_label="USD millions")
    st.write("Senior note principal and carrying values differ by $1,052m. The note identifies discounts, premiums, issuance costs and hedge accounting as carrying adjustments. "
             "Finance leases are already included in the carrying total. Commercial paper and its backup facilities overlap as funding sources.")
    rate = st.slider("Shock to post-swap floating rates (pp)", 0., 5., 1., .25)
    extra = annual_floating_interest_change(rate * 100)
    st.metric("Annual interest cost increase", f"${extra:,.1f}m")
    st.caption("The interest shock applies to disclosed post-swap floating principal. It assumes a full year and fixed principal. "
               "The issuer estimates roughly $54m per 1 pp. Backup facilities are disclosed commitments for the statement date.")
    sensitivity = reference_rate_sensitivity()
    st.dataframe(sensitivity, hide_index=True)
    st.caption("The $5.4bn is about 11% of senior-note principal after swaps. The swap notional is tied to existing debt. "
               "The $558m derivative liability is its reported fair value. Future refinancing rates require a separate scenario.")
    st.markdown(f"[Form 10-K · Notes 3 and 5 and Liquidity and Capital Resources]({SOURCE})")
    service = NONLEASE_PRINCIPAL + SENIOR_INTEREST + GROSS_FINANCE_LEASE + extra
    st.markdown("### Conditional annual coverage")
    st.metric("Historical cash benchmark / selected annual obligations", f"{HISTORICAL_CFADS / service:.2f}×")
    st.caption("Historical $16,325m operating cash plus $2,405m cash interest less $3,679m capex is a $15,051m benchmark. "
               "The denominator includes disclosed nonlease principal, rounded senior-note interest and gross finance lease payments. "
               "Commercial paper rollover and interest on other debt must be assessed separately. Operating lease cash is embedded in historical CFO.")
    facilities = pd.DataFrame(BACKUP_FACILITIES, columns=["Backup credit facility", "Commitment (USDm)", "Reported expiry"])
    facility_scope = (
        "At 1 February 2026, Home Depot reported $11.0bn of backstop commitments, $4.5bn of commercial "
        "paper outstanding, no facility draws and compliance with facility covenants. Two facilities totaling "
        "$4.5bn had July 2026 expiries in this snapshot. Commitments support commercial paper, so funding "
        "scenarios require a separate input after allowing for that overlap and draw conditions. Independent "
        "covenant headroom requires applicable executed terms and borrower inputs."
    )
    with st.expander("Commercial paper backstop and covenant evidence"):
        st.write(facility_scope)
        st.dataframe(facilities, hide_index=True)
        st.markdown(f"[Home Depot FY2025 annual report]({SOURCE})")
    funding = None
    if treasury or not preview:
        with st.expander("Analyst-defined fiscal-year funding scenario"):
            labels = ["Opening usable cash", "Projected cash available before debt service", "Other cash uses including any CP repayment and interest", "Accessible financing net of CP support", "Minimum cash reserve"]
            vals = [st.number_input(f"{label} (USDm)", min_value=0. if i != 1 else None, value=None, key=f"hd_funding_{i}")
                    for i, label in enumerate(labels)]
            if all(v is not None for v in vals):
                opening, cfads, other, capacity, reserve = vals
                funding = pd.DataFrame([funding_bridge(opening, cfads, service, other, capacity, 0, reserve)])
                st.dataframe(funding.round(2), hide_index=True)
            st.caption("No intrayear payment schedule is inferred. Check draw conditions, commercial-paper rollovers, eligible cash and omitted obligations before use.")
    refinancing = None
    if treasury or not preview:
        with st.expander("Compare replacement borrowing costs"):
            st.write("Illustration for the June 2026 notes. Replacement terms are analyst assumptions.")
            proceeds = st.number_input("Replacement principal (USDm)", 0., 1500., 1500.)
            replacement_rate = st.number_input("Replacement coupon (%)", 0., 100., 6.)
            fee_rate = st.number_input("Upfront fee (% of proceeds)", 0., 100., 0.)
            refinancing = pd.DataFrame([refinancing_terms(
                maturing=1500, proceeds=proceeds, old_rate_pct=5.15,
                new_rate_pct=replacement_rate, fee_pct=fee_rate,
            )])
            st.dataframe(refinancing.round(2), hide_index=True)
            st.caption("Interest compares full-year run rates before and after repayment. As an example, "
                       "$100m at 6% costs $6m per year. Partial refinancing reduces the new interest bill "
                       "and leaves more of the maturity to fund from other sources. Fees reduce proceeds once. "
                       "The integrated panel below uses the annual funding inputs when they are supplied.")
    integrated = repayments = thresholds = assumptions = None
    if refinancing is not None and funding is not None:
        with st.expander("Integrated refinancing and annual liquidity"):
            fraction = st.number_input("Replacement borrowing outstanding during transition (fraction of year)", 0., 1., 0.5)
            term = st.number_input("Replacement term (annual payments starting after transition)", 1, 40, 5)
            amortization = st.selectbox("Replacement principal schedule", ["Bullet", "Equal principal"])
            target = st.number_input("Analytical annual coverage threshold", 0.01, 10., 1.)
            rate_limit = st.number_input("Maximum replacement rate to test (%)", float(replacement_rate), 100.,
                                         max(20., float(replacement_rate)))
            assumptions = dict(opening=opening, cfads=cfads, contractual_service=service, other_uses=other,
                               capacity=capacity, minimum_cash=reserve, maturing=1500, proceeds=proceeds,
                               old_rate_pct=5.15, new_rate_pct=replacement_rate, fee_pct=fee_rate,
                               replacement_year_fraction=fraction, term_years=term,
                               equal_principal=amortization == "Equal principal")
            def run_case(**changes):
                return integrated_refinancing(**(assumptions | changes))

            rows = []
            for label, amount in (("Full replacement", 1500), ("Half replacement", 750),
                                  ("No replacement", 0), ("Selected replacement", proceeds)):
                result, future = run_case(proceeds=amount)
                rows.append({"Scenario": label, **result})
            integrated = pd.DataFrame(rows)
            repayments = pd.DataFrame({"Annual payment after transition": range(1, term + 1),
                                       "Selected replacement principal due (USDm)": future})
            st.dataframe(integrated.round(3), hide_index=True)
            st.dataframe(repayments.round(3), hide_index=True)
            st.caption("Existing interest remains in the reported annual service base. New interest is coupon "
                       "times proceeds times the assumed fraction outstanding. Fees reduce proceeds once. "
                       "Replacement principal starts after the transition. Period-end balances cannot show an intrayear cash low.")

            def coverage_clearance(increase):
                coverage = run_case(new_rate_pct=replacement_rate + increase)[0]["Coverage proxy (×)"]
                return None if coverage is None else coverage - target

            def funding_clearance(**changes):
                return -run_case(**changes)[0]["Unmet funding (USDm)"]

            searches = (
                ("Increase in coupon before coverage breach (pp)", coverage_clearance, rate_limit - replacement_rate),
                ("Increase in coupon before unmet funding (pp)",
                 lambda increase: funding_clearance(new_rate_pct=replacement_rate + increase),
                 rate_limit - replacement_rate),
                ("Increase in upfront fee before unmet funding (pp)",
                 lambda increase: funding_clearance(fee_pct=fee_rate + increase), 100 - fee_rate),
                ("Reduction in proceeds before unmet funding (USDm)",
                 lambda reduction: funding_clearance(proceeds=proceeds - reduction), proceeds),
                ("Reduction in opening cash before unmet funding (USDm)",
                 lambda reduction: funding_clearance(opening=opening - reduction), opening),
                ("Reduction in accessible financing before unmet funding (USDm)",
                 lambda reduction: funding_clearance(capacity=capacity - reduction), capacity),
            )
            findings = []
            starts = (replacement_rate, replacement_rate, fee_rate, proceeds, opening, capacity)
            for index, ((label, check, upper), start_value) in enumerate(zip(searches, starts, strict=True)):
                result = scan(check, upper)
                lower = result["low"]
                limit = None if lower is None else start_value + lower * (1 if index < 3 else -1)
                if result["status"] == "Outside tested range" and check(upper) >= 0:
                    limit = start_value + upper * (1 if index < 3 else -1)
                findings.append({"Test": label, "Starting assumption": start_value,
                                 "Tested increase or reduction": upper,
                                 "Passing boundary or tested endpoint": limit, **result})
            thresholds = pd.DataFrame(findings)
            st.dataframe(thresholds, hide_index=True)
            st.caption("A bracketed passing boundary is the last passing value found. Outside the tested range, "
                       "the displayed endpoint is a tested value. Coverage and unmet funding are evaluated separately.")
            st.download_button("Download integrated refinancing scenarios (CSV)", integrated.to_csv(index=False),
                               "ATLAS_HD_integrated_refinancing.csv", "text/csv")
    with st.expander(RATE_EXPOSURE_GUIDE_TITLE):
        st.write("Principal is what the issuer owes at maturity. Carrying value is the accounting balance. "
                 "If $100m face value carries at $98m after costs, the maturity schedule still uses $100m. "
                 "A fixed coupon stays constant under the instrument terms. A floating coupon resets with "
                 "a reference rate. A receive-fixed, pay-floating interest-rate swap can turn fixed-rate debt "
                 "into effective floating-rate exposure while the swap is in place.")
        st.write("Home Depot reported about $5.4bn of post-swap floating-rate principal. A one-percentage-point "
                 "increase on that balance implies about $54m of additional annual interest if the balance "
                 "and hedge exposure stay constant for the year. Timing, rate floors and hedge expiry can "
                 "change the actual cash interest.")
    report = ("# ATLAS | Home Depot credit evidence\n\n" + table_md(debt) + "\n\n" + table_md(short)
              + "\n\n" + table_md(schedule) + ("\n\n" + maturity_range_text if maturity_range_text else "")
              + "\n\n## Commercial paper and backup facilities\n\n" + facility_scope
              + "\n\n" + table_md(facilities)
              + "\n\n## Reference rate sensitivities\n\n" + table_md(sensitivity)
              + f"\n\nRate shock {rate:.2f} pp adds {extra:,.2f} USDm. Historical CFADS benchmark {HISTORICAL_CFADS:,} USDm "
              f"against selected annual obligations {service:,.2f} USDm. Coverage proxy {HISTORICAL_CFADS/service:.2f}×. "
              "Includes gross finance lease payments and excludes commercial paper rollovers and separately unverified interest. "
              + (f"\n\n## Analyst funding assumptions\n\n{dict(zip(labels, vals))}\n\n" + table_md(funding.round(2)) if funding is not None else "")
              + (f"\n\n## Conditional replacement borrowing\n\n"
                 f"Replacement principal {proceeds:,.2f} USDm at {replacement_rate:.2f}% with a {fee_rate:.2f}% upfront fee. "
                 "Standalone annual run rates and issuance cash effects.\n\n"
                 + table_md(refinancing.round(2)) if refinancing is not None else "")
              + (f"\n\n## Integrated annual refinancing\n\n{assumptions}\n\n"
                 + table_md(integrated.round(3)) + "\n\n" + table_md(repayments.round(3))
                 + "\n\n" + table_md(thresholds) if integrated is not None else "")
              + f"\n\n[SEC Form 10-K]({SOURCE})")
    st.download_button("Home Depot credit evidence (Markdown)", report, "ATLAS_HD_debt_evidence.md", "text/markdown")
    st.download_button("Home Depot maturity schedule (CSV)", schedule.to_csv(index=False), "ATLAS_HD_maturities.csv", "text/csv")
    try:
        pdf = build_research_pdf(report, company="The Home Depot, Inc.", ticker="HD", source="Form 10-K",
                                 latest_session="2026-02-01", report_title="Debt and Funding Evidence")
    except ImportError:
        return
    st.download_button("Home Depot credit evidence (PDF)", pdf, "ATLAS_HD_debt_evidence.pdf", "application/pdf")
