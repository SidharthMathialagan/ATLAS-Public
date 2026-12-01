"""Bounded reverse stress studies over the existing Kroger liquidity bridge."""
import math

from credit.kroger_fy2025.liquidity_bridge import project

CASH_TOL = 0.01  # USD millions
GRID_STEPS = 200
REFINEMENTS = 12
MATRIX_STEPS = 7
VARIABLES = {
    "revenue": ("Reduction in revenue growth (pp)", "revenue_change", 100, -1),
    "margin": ("EBITDA margin compression (pp)", "margin_change_pp", 1, -1),
    "wc": ("Additional working-capital use (USDm)", "wc_use", 1, 1),
    "capex": ("Additional cash PP&E (USDm)", "capex", 1, 1),
    "capacity": ("Reduction in accessible revolver (USDm)", "accessible_revolver", 1, -1),
    "rate": ("Increase in financing coupons (pp)", "draw_coupon", 100, 1),
    "fees": ("Additional upfront refinancing fees (USDm)", "refinance_cost", 1, 1),
    "proceeds": ("Reduction in refinancing proceeds (USDm)", "refinance", 1, -1),
}
THRESHOLDS = {
    "annual": "Annual coverage below target",
    "period": "Period coverage below target",
    "buffer": "Minimum cash buffer breached",
    "capacity": "Accessible revolver exhausted by draws",
    "funding": "Modelled unmet funding",
}


def limit(case, variable):
    """Policy bounds for additional stress. Currency amounts are USD millions."""
    return {
        "revenue": min(100, max(0, (1 + case["revenue_change"]) * 100)),
        "margin": 20,
        "wc": 12000,
        "capex": 12000,
        "capacity": case["accessible_revolver"] or 0,
        "rate": max(0, min(20, 100 * (1 - max(case["draw_coupon"], case["refinance_coupon"])))),
        "fees": max(0, case["refinance"] - case.get("refinance_cost", 0)),
        "proceeds": max(0, case["refinance"] - case.get("refinance_cost", 0)),
    }[variable]


def stressed(case, variable, amount):
    if not math.isfinite(amount) or not 0 <= amount <= limit(case, variable) + 1e-9:
        raise ValueError("Shock is outside the documented stress range.")
    _, key, scale, direction = VARIABLES[variable]
    result = {**case, key: case.get(key, 0) + direction * amount / scale}
    if variable == "rate":
        result["refinance_coupon"] += amount / scale
    return result


def without_refinancing(case):
    return {**case, "refinance": 0, "refinance_cost": 0}


def calculate(case, facts, schedule):
    rows = project(case, facts, schedule)
    if not rows:
        return None
    cfads = sum(r["cfads_proxy"] for r in rows)
    service = sum(r["scheduled_service_including_draw_interest"] for r in rows)
    return {
        "rows": rows, "cfads": cfads, "service": service,
        "annual": cfads / service if service > 0 else None,
        "cash": max(0, min(r["closing_cash"] for r in rows)),
        "capacity": rows[-1]["remaining_accessible_commitment"],
        "funding": max(r["funding_shortfall"] for r in rows),
        "sales": rows[0]["annual_assumed_sales"],
        "ebitda": rows[0]["annual_assumed_ebitda"],
    }


def clearance(result, case, threshold, target, period):
    """Signed distance to threshold, with negative values classified as breaches."""
    if result is None:
        return None, None
    rows = result["rows"]
    if threshold == "annual":
        value = result["annual"]
        return (value - target if value is not None else None), None
    if threshold == "period":
        selected = [r for r in rows if period in ("Weakest period", "First affected period", r["period_end"])]
        values = [(r["coverage_proxy"] - target, r["period_end"]) for r in selected
                  if r["coverage_proxy"] is not None]
        if not values:
            return None, None
        if period == "First affected period":
            return next((item for item in values if item[0] < 0), min(values))
        return min(values)
    if threshold == "capacity" and case["accessible_revolver"] <= CASH_TOL:
        return None, None
    distances = {
        "buffer": lambda r: CASH_TOL - r["buffer_deficit"],
        "capacity": lambda r: (r["remaining_accessible_commitment"] - CASH_TOL
                               if r["revolver_used"] > CASH_TOL else case["accessible_revolver"]),
        "funding": lambda r: CASH_TOL - r["funding_shortfall"],
    }
    values = [(distances[threshold](r), r["period_end"]) for r in rows]
    return next((item for item in values if item[0] < 0), min(values))


def scan(sample, upper):
    """Find visible transitions, then refine the first observed pass-to-fail bracket."""
    step = upper / GRID_STEPS
    grid = [(i * step, sample(min(upper, i * step))) for i in range(GRID_STEPS + 1)] if upper else [(0, sample(0))]
    valid = [(x, y) for x, y in grid if y is not None]
    transitions = [(a, b) for (a, v), (b, w) in zip(grid, grid[1:])
                   if v is not None and w is not None and v >= 0 > w]
    recovery = any(v is not None and w is not None and v < 0 <= w
                   for (_, v), (_, w) in zip(grid, grid[1:]))
    margins = [v for _, v in valid]
    non_monotonic = any(b > a + 1e-8 for a, b in zip(margins, margins[1:]))
    status, low, high = "Outside tested range", None, None
    if grid[0][1] is None:
        status = "Unavailable at starting scenario"
    elif grid[0][1] < 0:
        status, high = "Already breached", 0
    elif transitions:
        status = "Crossing bracketed"
        low, high = transitions[0]
        for _ in range(REFINEMENTS):
            mid = (low + high) / 2
            value = sample(mid)
            if value is None:
                status, low, high = "Unresolved near crossing", None, None
                break
            if value < 0:
                high = mid
            else:
                low = mid
    elif len(valid) < len(grid):
        status = "Unresolved in part of range"
    return dict(status=status, low=low, high=high, step=step,
                transitions=len(transitions), recovery=recovery, non_monotonic=non_monotonic)


def study(case, facts, schedule, variable, target=1.0, period="First affected period"):
    upper = limit(case, variable)
    trials = {}

    def trial(x):
        if x not in trials:
            inputs = stressed(case, variable, x)
            trials[x] = inputs, calculate(inputs, facts, schedule)
        return trials[x]

    findings = {}
    for key in THRESHOLDS:
        def measure(x):
            inputs, result = trial(x)
            return clearance(result, inputs, key, target, period)[0]

        finding = scan(measure, upper)
        if finding["high"] is not None:
            inputs, result = trial(finding["high"])
            _, date = clearance(result, inputs, key, target, period)
            finding.update(inputs=inputs, result=result, period=date,
                           passing=trial(finding["low"])[1] if finding["low"] is not None else None)
        findings[key] = finding
    return findings, [(x, trial(x)[1]) for x in (min(upper, i * (upper / GRID_STEPS)) for i in range(GRID_STEPS + 1))]


def matrix(case, facts, schedule, first, second, first_max, second_max, target, period):
    if first == second or {first, second} == {"fees", "proceeds"}:
        raise ValueError("Select two distinct stress variables.")
    cells = []
    for i in range(MATRIX_STEPS):
        x = first_max * i / (MATRIX_STEPS - 1)
        after_first = stressed(case, first, x)
        for j in range(MATRIX_STEPS):
            y = second_max * j / (MATRIX_STEPS - 1)
            inputs = stressed(after_first, second, y)
            result = calculate(inputs, facts, schedule)
            flags = {key: clearance(result, inputs, key, target, period)[0] for key in THRESHOLDS}
            cells.append({"x": x, "y": y, **{k: result[k] if result else None for k in ("annual", "cash", "capacity", "funding")},
                          "flags": " · ".join(THRESHOLDS[k] for k, v in flags.items() if v is not None and v < 0)
                          or ("No measured threshold breached" if result else "Unavailable")})
    return cells
