"""Financial interpretations derived from the current report's disclosed inputs."""
import math

import pandas as pd


def number(value):
    try:
        value = float(value)
    except (TypeError, ValueError):
        return None
    return value if math.isfinite(value) else None


def growth(now, before):
    now, before = number(now), number(before)
    if now is None or before is None or before <= 0:
        return None
    return (now / before - 1) * 100


def prior_quarter(financials, label):
    """Only compare adjacent, comparable-length quarters."""
    periods = financials["periods"]
    current = periods[label]
    if label.startswith("Annual"):
        return None
    start, end = pd.Timestamp(current["start"]), pd.Timestamp(current["end"])
    duration = (end - start).days
    if not 70 <= duration <= 110:
        return None
    for candidate, dates in periods.items():
        if candidate.endswith(" / Prior year"):
            continue
        previous_start, previous_end = pd.Timestamp(dates["start"]), pd.Timestamp(dates["end"])
        if (start - previous_end).days == 1 and abs((previous_end - previous_start).days - duration) <= 8:
            # Multiple views of the same quarter are possible. Prefer the filed quarter.
            if candidate == "Quarterly / Previous":
                return candidate
    return None


def statement_diagnostics(row, prior, previous=None, previous_dates=None, previous_year=None):
    """Report arithmetic relationships and identify questions for filing review."""
    sections = []
    revenue = growth(row.get("Revenue"), prior.get("Revenue"))
    op_growth = growth(row.get("Operating income"), prior.get("Operating income"))
    margin_moves = []
    for key in ("Gross", "Operating", "Net"):
        metric = f"{key} margin (%)"
        now, old = number(row.get(metric)), number(prior.get(metric))
        if now is not None and old is not None:
            margin_moves.append(f"{key.lower()} {now:.2f}% ({now-old:+.2f} pp)")
    if margin_moves:
        sections.append("**Profitability versus a year earlier.** " + ", ".join(margin_moves) + ".")
    if revenue is not None and op_growth is not None:
        if abs(op_growth - revenue) >= .05:
            direction = "faster" if op_growth > revenue else "slower"
            if revenue > 0 and op_growth < 0:
                sections.append("Sales increased while operating profit fell. Costs used up more of each sales dollar.")
            else:
                sections.append(f"Operating profit growth ({op_growth:+.1f}%) was "
                                f"{'higher' if direction == 'faster' else 'lower'} than sales growth ({revenue:+.1f}%). "
                                "That comparison shows whether the company kept more or less operating profit per dollar of sales.")
    elif number(prior.get("Operating income")) is not None and number(prior.get("Operating income")) <= 0:
        now = number(row.get("Operating income"))
        if now is not None:
            old = number(prior.get("Operating income"))
            sections.append(f"Operating income moved from ${old/1e9:,.2f}bn to ${now/1e9:,.2f}bn. "
                            "Dollar changes are more meaningful from a zero or loss-making base.")
    costs = [number(r.get(k)) for r in (row, prior) for k in ("Gross profit", "Operating income")]
    if None not in costs:
        expense_growth = growth(costs[0] - costs[1], costs[2] - costs[3])
        if expense_growth is not None and revenue is not None:
            sections.append(f"Operating expenses after gross profit changed {expense_growth:+.1f}% versus "
                            f"{revenue:+.1f}% sales growth. This measures how costs scaled in the reported period. "
                            "Review segment mix and expense notes before assuming the pattern will persist.")
    net_growth = growth(row.get("Net income"), prior.get("Net income"))
    if net_growth is not None and revenue is not None and abs(net_growth - revenue) >= .05:
        sections.append(f"Net income changed {net_growth:+.1f}% against {revenue:+.1f}% revenue growth. "
                        "The tax and non-operating lines help explain any gap between operating and bottom-line performance.")
    if previous is not None:
        sequential = growth(row.get("Revenue"), previous.get("Revenue"))
        if sequential is not None:
            text = (f"**Previous quarter.** Revenue changed {sequential:+.1f}% from the quarter "
                    f"{previous_dates['start']} to {previous_dates['end']}. Seasonality can affect this comparison.")
            if previous_year is not None:
                previous_growth = growth(previous.get("Revenue"), previous_year.get("Revenue"))
                if previous_growth is not None and revenue is not None:
                    text += (f" Year-on-year sales growth changed from {previous_growth:+.1f}% in that "
                             f"quarter to {revenue:+.1f}% in the latest one.")
            sections.append(text)

    cash, old_cash = number(row.get("Operating cash flow")), number(prior.get("Operating cash flow"))
    income, old_income = number(row.get("Net income")), number(prior.get("Net income"))
    capex = number(row.get("Capital expenditure"))
    if cash is not None:
        cash_text = f"**Cash generation.** Operations {'generated' if cash >= 0 else 'used'} ${abs(cash)/1e9:,.2f}bn in cash."
        if income is not None and income > 0:
            cash_text += f" That is ${cash/income:.2f} of operating cash flow per $1 of reported profit."
        if old_cash is not None and old_income is not None and income is not None and cash < old_cash and income > old_income:
            cash_text += " Reported profit rose while operating cash flow fell. Review receivables, inventory, payables and non-cash items in the filing."
        elif income is not None and income > 0 and cash < income:
            if old_cash is not None and cash > old_cash:
                cash_text += " Cash from operations improved year on year, while trailing this period's reported profit."
            cash_text += " The filing's cash-flow reconciliation can show how working capital and non-cash items contributed to the gap."
        if capex is not None and capex >= 0:
            cash_text += (f" After ${capex/1e9:,.2f}bn of reported PP&E purchases, this measure of free cash flow was "
                          f"${(cash-capex)/1e9:,.2f}bn, before financing uses and other investments.")
        else:
            cash_text += " Comparable PP&E purchases are unavailable, so free cash flow is left open."
        sections.append(cash_text)
    liquidity = number(row.get("Current ratio (x)"))
    debt = number(row.get("Debt (three reported components)"))
    if liquidity is not None or debt is not None:
        points = []
        if liquidity is not None:
            points.append(f"Current assets were {liquidity:.2f} times current liabilities at period end.")
        if debt is not None:
            points.append(f"The three reported borrowing components totalled ${debt/1e9:,.2f}bn.")
        points.append("Check the maturity schedule, access to funding and the makeup of current assets to assess payment capacity.")
        sections.append("**Balance-sheet context.** " + " ".join(points))
    return "\n\n".join(sections)
