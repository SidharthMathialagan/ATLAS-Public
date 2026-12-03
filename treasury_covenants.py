"""Reviewed executed-covenant evidence and bounded Caterpillar case."""
import math

CAT_FILING = "https://www.sec.gov/Archives/edgar/data/18230/000001823026000008/cat-20251231.htm"
CAT_AGREEMENT = "https://www.sec.gov/Archives/edgar/data/18230/000110465925087011/tm2524597d2_ex10-9.htm"
CAT_EQUITY = 21318
CAT_PENSION_AOCI = -70
CAT_REPORTED_NET_WORTH = 21388
CAT_NET_WORTH_FLOOR = 9000
CFSC_REPORTED_COVERAGE = 1.53
CFSC_COVERAGE_FLOOR = 1.15
CFSC_LEVERAGE_CEILING = 10.0


def cat_net_worth(equity, pension_aoci):
    """Executed facility definition, USDm. Pension AOCI is signed."""
    return equity - pension_aoci


def covenant_headroom(value, limit, direction):
    """Positive headroom means the metric is within the specified bound."""
    if direction == "minimum":
        return value - limit
    if direction == "maximum":
        return limit - value
    raise ValueError("Specify a minimum or maximum covenant.")


def cat_covenant_evidence():
    calculated = cat_net_worth(CAT_EQUITY, CAT_PENSION_AOCI)
    rows = (
        ("Caterpillar Inc.", "Consolidated net worth", "5.03", "At all times", "USDm", "minimum",
         CAT_NET_WORTH_FLOOR, CAT_REPORTED_NET_WORTH, calculated),
        ("Cat Financial", "Interest coverage", "5.04(b)", "Quarter-end, trailing four quarters", "×", "minimum",
         CFSC_COVERAGE_FLOOR, CFSC_REPORTED_COVERAGE, None),
        ("Cat Financial", "Debt / net worth, six-month average", "5.04(a)(i)", "At all times, six prior month ends", "×",
         "maximum", CFSC_LEVERAGE_CEILING, 7.65, None),
        ("Cat Financial", "Debt / net worth, year-end", "5.04(a)(ii)", "December 31", "×",
         "maximum", CFSC_LEVERAGE_CEILING, 8.21, None),
    )
    return [
        {"Borrower": borrower, "Maintenance test": test, "Agreement section": section, "Test cadence": cadence,
         "Observed date": "2025-12-31", "Unit": unit, "Direction": direction, "Threshold": limit,
         "Issuer reported": reported, "Independently reconciled": reconciled,
         "Headroom on reported value": covenant_headroom(reported, limit, direction),
         "Executed agreement": CAT_AGREEMENT, "Issuer filing": CAT_FILING}
        for borrower, test, section, cadence, unit, direction, limit, reported, reconciled in rows
    ]


def conditional_cfsc_coverage(numerator_change_pct, interest_change_pct):
    """Scale the rounded issuer ratio under independent percentage-change assumptions."""
    if (not all(math.isfinite(x) for x in (numerator_change_pct, interest_change_pct))
            or numerator_change_pct < -100 or interest_change_pct <= -100):
        raise ValueError("Use a nonnegative numerator and strictly positive modeled interest.")
    return CFSC_REPORTED_COVERAGE * (1 + numerator_change_pct / 100) / (1 + interest_change_pct / 100)
