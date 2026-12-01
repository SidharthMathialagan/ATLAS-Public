"""Deterministic executive synthesis of already calculated ATLAS results."""
from datetime import date

from bank_financials import bank_interpretation, issuer_type

from financial_insights import number, prior_quarter, statement_diagnostics


def usd(value):
    return f"${value/1e9:,.2f}bn"


def study_window(study):
    """Recover the horizon from computed rows when older results lack metadata."""
    daily = study.get("daily_results")
    return len(daily) if daily is not None else study.get("window", 3)


def market_explanation(ticker, benchmark, returns, study):
    stock, market = float(returns[ticker]), float(returns[benchmark])
    spread = stock - market
    if round(spread, 2) == 0:
        comparison = f"{ticker} and {benchmark} finished with nearly the same return."
    elif spread < 0:
        comparison = (f"{ticker} fell more than {benchmark}." if stock < market < 0 else
                      f"{ticker} gained less than {benchmark}." if 0 < stock < market else
                      f"{ticker} finished behind {benchmark}.")
    else:
        comparison = (f"{ticker} fell less than {benchmark}." if market < stock < 0 else
                      f"{ticker} gained more than {benchmark}." if 0 < market < stock else
                      f"{ticker} finished ahead of {benchmark}.")

    window = study_window(study)
    car = study["car_pp"]
    if round(car, 2) == 0:
        outcome = "the stock finished close to the model's estimate"
    elif car < 0:
        outcome = f"the stock did worse than the model estimated by {abs(car):.2f} percentage points"
    else:
        outcome = f"the stock did better than the model estimated by {car:.2f} percentage points"
    model = (
        f"ATLAS uses {ticker}'s past relationship with {benchmark} to estimate how "
        f"the stock might typically respond to the benchmark's move. This time, "
        f"{outcome} ({window}-session CAR {car:+.2f} pp)."
    )

    count, total = study["lower_count"], study["historical_windows"]
    period = "days" if window == 1 else f"{window}-session windows"
    if total == 0:
        context = "The fitting sample has no uninterrupted periods of this length, so the historical ranking is unavailable."
    elif count == 0:
        context = f"Every one of the {total} historical {period} had a higher model-adjusted return."
    elif count == total:
        context = f"All {total} historical {period} had a model-adjusted return at or below this result."
    else:
        context = (f"{count} of {total} historical {period} in the model's fitting sample "
                   "had a model-adjusted return at or below the event result.")
    if total and 0.10 < count / total < 0.90:
        context += " The result sits away from the extremes of this fitting sample."
    context += " This describes the historical sample. Formal significance and event attribution require separate evidence."
    return "\n\n".join((
        f"**How the stock traded.** {comparison}",
        f"**What the model adds.** {model}",
        f"**How it compares with history.** {context}",
        "**What to check next.** See whether the result holds against another relevant benchmark. "
        "Then check whether company or industry news was already public during the window.",
    ))


def fundamentals_explanation(row, prior):
    revenue = number(row.get("Revenue"))
    previous_revenue = number(prior.get("Revenue"))
    margin = number(row.get("Operating margin (%)"))
    previous_margin = number(prior.get("Operating margin (%)"))
    parts = []
    if revenue is not None and previous_revenue is not None:
        sales = ("grew" if revenue > previous_revenue else
                 "fell" if revenue < previous_revenue else "were unchanged")
        parts.append(f"Sales {sales} versus the comparable period a year earlier.")
    if margin is not None:
        if margin >= 0:
            parts.append(f"The company earned about ${margin:.2f} in operating profit for every $100 in sales, before interest and taxes.")
        else:
            parts.append(f"The company lost about ${abs(margin):.2f} from operations for every $100 in sales, before interest and taxes.")
    if margin is not None and previous_margin is not None:
        if round(margin - previous_margin, 2) > 0:
            parts.append("More of each sales dollar became operating profit than a year earlier.")
        elif round(margin - previous_margin, 2) < 0:
            parts.append("Less of each sales dollar became operating profit than a year earlier.")
    cash_flow = number(row.get("Operating cash flow"))
    capex = number(row.get("Capital expenditure"))
    if cash_flow is not None and capex is not None:
        parts.append("Operating cash flow shows the cash generated or used by the business. Compare it with capital spending to see how much cash investment absorbed.")
    else:
        parts.append("Cash flow and capital spending are both needed to see how reported profits translated into cash after investment. This period has incomplete coverage.")
    return " ".join(parts)


def valuation_explanation(val):
    eps_move = val["eps_change_pct"]
    multiple_move = val["multiple_change_pct"]
    eps = "rose" if eps_move > 0 else "fell" if eps_move < 0 else "held steady"
    multiple = "more" if multiple_move > 0 else "less" if multiple_move < 0 else "the same amount"
    sentence = (f"Earnings per share over the latest four reported quarters {eps} between the two snapshots. "
                f"At the end, the stock traded at {multiple} per dollar of those earnings.")
    if eps_move * multiple_move < 0:
        larger = ("the change in earnings per share"
                  if abs(val["earnings_effect_pp"]) > abs(val["multiple_effect_pp"])
                  else "the change in price paid per dollar of earnings")
        if round(abs(val["earnings_effect_pp"]) - abs(val["multiple_effect_pp"]), 2) == 0:
            sentence += " The two effects approximately cancelled out."
        else:
            sentence += f" The two effects pulled in opposite directions, and {larger} had the larger effect in the price breakdown."
    if eps_move * multiple_move > 0:
        sentence += " The changes in trailing earnings and the price paid per dollar of those earnings reinforced each other."
    return sentence + (" The contributions split the interaction between earnings and the multiple evenly. "
                       "Trailing EPS measures reported profits. Changes in forward earnings expectations and required returns need separate evidence.")


def operating_explanation(risk, coverage):
    operating_income = risk["shocked"]["Operating income"]
    if operating_income > 0:
        outcome = "The selected shock leaves the business with an operating profit."
    elif operating_income < 0:
        outcome = "Under the selected shock, gross profit no longer covers operating expenses."
    else:
        outcome = "Under the selected shock, gross profit just covers operating expenses."
    detail = (" When expenses stay fixed while sales fall, operating profit can shrink faster than sales. This is operating leverage. The variable-expense setting controls how much of operating expenses can fall as sales drop. "
              "The break-even result shows how far sales can fall with the other settings held fixed.")
    if coverage is not None:
        detail += " Interest coverage compares operating earnings with interest expense for the same period."
        if coverage < 1:
            detail += " In this scenario, operating earnings fall short of interest expense."
        elif coverage == 1:
            detail += " In this scenario, operating earnings are just enough to cover interest expense."
        else:
            detail += " In this scenario, operating earnings exceed interest expense."
    else:
        detail += " Interest coverage is unavailable for this period and scenario."
    base = risk["base"]["Operating income"]
    if base > 0:
        decline = (1 - operating_income/base) * 100
        detail += f" Operating profit changes {(-decline):+.1f}% against a {risk['decline']:g}% sales decline."
    detail += (f" The model removes {risk['compression']:g} percentage points of gross margin and treats "
               f"{100-risk['variable']:g}% of operating expense as fixed. Break-even solves for zero operating profit "
               "at that margin and cost split. A large sales shock could change both. Actual payment capacity also "
               "depends on cash flows, available liquidity and debt service.")
    stressed_sales = number(risk["shocked"].get("Revenue"))
    if stressed_sales is not None and stressed_sales > 0:
        detail += f" At the selected sales level, each additional one-point margin reduction would lower operating income by {usd(stressed_sales/100)} with expenses held constant."
    return outcome + detail


def latest_financial_label(financials):
    if financials is None:
        return None
    candidates = [label for label in ("Earnings release / Latest", "Quarterly / Latest", "Annual / Latest")
                  if label in financials["table"].index]
    return max(candidates, default=None,
               key=lambda label: (financials["periods"][label]["end"], label != "Annual / Latest"))


def plain_english_readouts(ticker, benchmark, returns, study, financials, valuation, risk):
    market = (
        "**Return and spreads.** A stock return compares adjusted closes. A benchmark or peer spread subtracts "
        "the comparator’s return over the same dates. Spreads measure observed relative performance.\n\n"
        "**Market model.** Alpha is the estimated daily intercept and beta measures historical sensitivity to the benchmark. "
        "R² is the share of historical return variation explained by the fit. Expected return is alpha plus beta times "
        "the day’s benchmark return. Abnormal return subtracts that estimate from actual return. CAR adds daily gaps.\n\n"
        "**Historical context.** Compare CAR with equally long windows from the fitting sample. Benchmark choice changes "
        "the reference exposure. Overlapping windows provide descriptive context for the move."
    )
    kind = issuer_type(ticker, financials)
    if kind in ("Bank", "Other financial institution"):
        fundamentals = (
            "**Bank earnings.** Net interest income subtracts interest paid from interest earned. Net interest margin "
            "relates annualized net interest income to average earning assets. Noninterest revenue captures activities "
            "such as fees and trading. Compare expenses with revenue on the same reporting basis.\n\n"
            "**Credit and funding.** Provisions change the allowance for expected losses. Net charge-offs deduct "
            "recoveries from write-offs. CET1 divides qualifying common equity capital by risk-weighted assets. "
            "Read deposits and regulatory liquidity disclosures alongside capital because these describe different risks."
        )
    else:
        fundamentals = (
            "**Profitability.** Compare revenue or profit with comparable prior periods. Gross, operating and net margins "
            "divide each profit subtotal by revenue. EBITDA adds depreciation and amortization back to earnings before interest and taxes.\n\n"
            "**Cash and funding.** Working capital ties up or releases cash through inventory, receivables and payables. "
            "Operating cash flow reflects those movements. Subtracting cash PP&E purchases gives a simple free-cash-flow measure. "
            "Liquidity depends on usable cash, available financing and dated obligations. Leverage ratios depend on the debt and earnings definitions."
        )
    valuation_guide = (
        "**EPS and multiples.** EPS allocates earnings to each share. Trailing EPS uses the past four quarters. "
        "Forward EPS relies on forecasts. P/E divides price by EPS and becomes hard to interpret when earnings are low or negative.\n\n"
        "**Price bridge.** Price equals EPS times P/E. Multiple expansion means a higher price per dollar of earnings. "
        "The bridge splits the interaction between EPS and P/E changes evenly. It shows the arithmetic behind the price move."
    )
    operating = (
        "**Operating leverage.** Fixed expenses stay constant in a scenario, while variable expenses move with sales. "
        "A lower gross margin leaves less gross profit to cover those costs.\n\n"
        "**Sensitivity and headroom.** Operating break-even is the sales level where EBIT reaches zero under the selected assumptions. "
        "Revenue headroom measures the distance to that level. EBIT divided by interest is an accrual coverage measure. "
        "Cash and scheduled principal require a separate debt-service analysis."
    ) if kind not in ("Bank", "Other financial institution") else (
        "A financial institution’s funding costs and balance sheet are part of its operating model. "
        "Read deposit or funding mix, liquidity buffers, and capital against the institution’s own disclosures."
    )
    return {"Market reaction": market, "Corporate fundamentals": fundamentals,
            "Valuation": valuation_guide, "Operating resilience": operating}


def _period_days(period):
    return (date.fromisoformat(str(period["end"])) - date.fromisoformat(str(period["start"]))).days + 1


def executive_summary(ticker, benchmark, event_date, cutoff, returns, study,
                      financials=None, valuation=None, risk=None,
                      data_source="", financial_error=None, valuation_error=None, *, peers=None, risk_error=None, benchmark_comparison=None):
    """Return labelled, source-aware findings; do not infer causes or forecasts."""
    sections = []
    def add(title, content):
        sections.append((title, content))
    market_text = market_explanation(ticker, benchmark, returns, study)
    if benchmark_comparison is not None:
        models = benchmark_comparison["table"][benchmark_comparison["car_column"]].dropna()
        if (models > 0).any() and (models < 0).any():
            market_text += "\n\n**Benchmark sensitivity.** The matched models disagree on the direction of abnormal performance. " + ", ".join(
                f"{symbol} {car:+.2f} pp" for symbol, car in models.items()
            ) + ". The choice of benchmark changes the interpretation."
    add('Market reaction', market_text)
    gaps = []
    if 'fallback' in data_source.lower():
        gaps.append('Market analysis used saved local data; independently verify prices and freshness.')
    else:
        gaps.append('Market prices and event announcement/timing still require independent verification.')
    revenue_growth = None
    if financials is None:
        add('Corporate fundamentals', 'Unavailable for this run. ' + (financial_error or 'No eligible financial disclosure data.'))
        gaps.append('No financial baseline; do not infer company financial strength.')
    else:
        table = financials['table']; periods = financials['periods']
        label = latest_financial_label(financials)
        kind = issuer_type(ticker, financials)
        if label is not None and kind in ("Bank", "Other financial institution"):
            p = periods[label]
            prior_label = label.replace(" / Latest", " / Prior year")
            prior = table.loc[prior_label] if prior_label in table.index else {}
            add('Corporate fundamentals',
                f"{kind}. {label}, {p['start']} to {p['end']}. {p['form']} filed {p['filed']}. "
                + ("Unaudited release. " if label.startswith("Earnings release") else "")
                + "\n\n" + bank_interpretation(table.loc[label], prior, kind))
        elif label is not None:
            row = table.loc[label]; p = periods[label]
            prior_label = label.replace(' / Latest',' / Prior year')
            prior = table.loc[prior_label] if prior_label in table.index else {}
            items = []
            for metric in ('Revenue','Operating income','Net income'):
                val = number(row.get(metric)); old = number(prior.get(metric))
                if val is None:
                    continue
                text = f"{metric}: {usd(val)}"
                if old is not None and old > 0:
                    change = (val/old-1)*100
                    text += f" ({change:+.2f}% vs comparable prior-year period)"
                    if metric == 'Revenue': revenue_growth = change
                items.append(text)
            margin = number(row.get('Operating margin (%)'))
            if margin is not None: items.append(f"Operating margin: {margin:.2f}%")
            prev_label = prior_quarter(financials, label)
            prev_year = "Quarterly / Previous prior year"
            diagnostics = statement_diagnostics(
                row, prior, table.loc[prev_label] if prev_label else None,
                periods.get(prev_label), table.loc[prev_year] if prev_year in table.index else None,
            )
            comparison_note = ""
            earlier_period = periods.get(prior_label)
            if earlier_period:
                recent_days, earlier_days = (_period_days(item) for item in (p, earlier_period))
                if abs(recent_days - earlier_days) >= 7:
                    comparison_note = (f" The latest period ran {recent_days} days versus {earlier_days} a year earlier. "
                                       "The growth figures compare reported totals without adjusting for that difference.")
            add('Corporate fundamentals', f"{label}, {p['start']} to {p['end']}, {p['form']} dated {p['filed']}. " + ('; '.join(items) + '.' if items else 'Core financial metrics unavailable.') + (' Earnings-release figures are unaudited.' if label.startswith('Earnings release') else '') + comparison_note + '\n\n' + fundamentals_explanation(row, prior) + ('\n\n' + diagnostics if diagnostics else ''))
            missing = [m for m in ('Operating cash flow','Capital expenditure','Interest expense') if number(row.get(m)) is None]
            if missing: gaps.append('Latest selected financial period lacks: ' + ', '.join(missing) + '. Missing is not zero.')
            sources = financials.get('sources')
            if sources is not None and 'XBRL tag' in sources.columns and sources['XBRL tag'].astype(str).str.contains('Manual',case=False).any():
                gaps.append('Some figures use curated manual supplements; inspect the SEC source trail. Automated earnings-exhibit coverage is incomplete.')
        else:
            add('Corporate fundamentals','No supported comparable financial periods available.')
    if valuation is None:
        add('Valuation', 'Unavailable for this run. ' + (valuation_error or 'Comparable trailing EPS and closing prices required.'))
        gaps.append('No supported valuation bridge; do not infer multiple compression or expansion.')
    else:
        val = valuation[0]
        add('Valuation', valuation_explanation(val) + "\n\n" + f"Approximate trailing EPS changed {val['eps_change_pct']:+.2f}% and trailing P/E changed {val['multiple_change_pct']:+.2f}% ({val['pe_before']:.2f}x to {val['pe_after']:.2f}x). Closing-price return was {val['price_change_pct']:+.2f}%; symmetric attribution: earnings {val['earnings_effect_pp']:+.2f} pp and multiple {val['multiple_effect_pp']:+.2f} pp. This is an accounting identity, not an estimate of fair value or investor motives.")
    if risk is not None:
        base, shocked = risk['base'], risk['shocked']; b = risk['breakeven']; p = risk['period']
        text = f"Baseline: {risk['selected']} ({p['start']} to {p['end']}). Under a {risk['decline']:g}% revenue decline, {risk['compression']:g} pp gross-margin compression and {risk['variable']:g}% variable operating-expense share, operating income moves from {usd(base['Operating income'])} to {usd(shocked['Operating income'])}. "
        extreme = risk['scenarios'].loc['Extreme']
        text += f"The extreme preset (50% revenue decline and 20 pp margin compression) produces {usd(extreme['Operating income'])} operating income. "
        if b['status'].startswith('Already at or below'):
            text += 'At the selected margin, operating profit is already at or below zero before applying a sales decline. '
        elif b['decline_pct'] is not None:
            # A solver's "Threshold reached" means it found a crossing,
            # NOT that the user's selected scenario has breached it.
            threshold = float(b['decline_pct'])
            selected_decline = float(risk['decline'])
            distance = threshold - selected_decline
            if distance > 1e-8:
                text += (f"Modelled operating break-even occurs at a revenue decline of {threshold:.2f}% "
                         f"under these assumptions. The selected {selected_decline:g}% decline is "
                         f"{distance:.2f} percentage points below that threshold. ")
            elif distance < -1e-8:
                text += (f"Modelled operating break-even occurs at a revenue decline of {threshold:.2f}%; "
                         f"the selected {selected_decline:g}% decline is {abs(distance):.2f} percentage "
                         f"points beyond the threshold. ")
            else:
                text += (f"The selected {selected_decline:g}% revenue decline is at the "
                         f"modelled operating break-even threshold of {threshold:.2f}%. ")
        else:
            text += 'No operating break-even crossing within the simulated revenue range. '
        cov = number(shocked['Interest coverage (x)'])
        if cov is not None:
            text += f"Selected scenario interest coverage: {cov:.2f}x, including {usd(risk['incremental_interest'])} incremental period interest. "
            result = risk.get('coverage_result')
            if result is not None and result['decline_pct'] is not None:
                c_threshold = float(result['decline_pct'])
                c_gap = c_threshold - float(risk['decline'])
                text += (f"Illustrative {risk['coverage_target']:g}x interest-coverage threshold "
                         f"occurs at a revenue decline of {c_threshold:.2f}%. ")
                if c_gap > 1e-8:
                    text += f"Selected stress is {c_gap:.2f} percentage points below that threshold. "
                elif c_gap < -1e-8:
                    text += f"Selected stress is {-c_gap:.2f} percentage points beyond that threshold. "
                else:
                    text += 'Selected stress is at that threshold. '
        else: gaps.append('Interest coverage unavailable for the selected risk baseline.')
        add('Operating resilience', operating_explanation(risk, cov) + '\n\n' + text + 'Static same-period sensitivity only; no liquidity, debt maturity, covenant or default assessment.')
    else:
        add('Operating resilience', 'Unavailable. ' + (risk_error or 'No supported operating-stress baseline for this run.'))
    connected = []
    if revenue_growth is not None and revenue_growth > 0 and returns[ticker] < 0:
        connected.append(f"Reported revenue rose {revenue_growth:.1f}% year on year in the latest comparable disclosure. "
                         f"The stock fell {abs(returns[ticker]):.2f}% in the selected market window. "
                         "Check whether that disclosure was new to investors and compare results with the guidance available at the time.")
    if peers is not None:
        table = peers["table"]
        comparable = table.loc[table["Role"] == "Peer", "Return (%)"].dropna()
        if len(comparable) >= 3:
            above = int((comparable.round(2) > round(returns[ticker], 2)).sum())
            all_behind = bool((comparable.round(2) < round(returns[ticker], 2)).all())
            peer_readout = (f"{ticker} outperformed all {len(comparable)} selected peers on the same dates. "
                            if all_behind else f"{above} of {len(comparable)} peers finished ahead of the stock on the same dates. ")
            connected.append(peer_readout +
                             "Their own announcements and business mix matter when interpreting that spread.")
    if valuation is not None:
        val = valuation[0]
        connected.append(f"The trailing valuation bridge assigns {val['earnings_effect_pp']:+.2f} pp to reported EPS "
                         f"and {val['multiple_effect_pp']:+.2f} pp to the P/E multiple. "
                         "Review changes in forward earnings estimates separately.")
    if risk is not None:
        base, shock = risk["base"]["Operating income"], risk["shocked"]["Operating income"]
        connected.append(f"The selected stress moves operating income from {usd(base)} to {usd(shock)} under fixed scenario assumptions. "
                         "Review cash generation and funding obligations before drawing a resilience conclusion.")
    if connected:
        add("Connected Financial Insights", "\n\n".join(connected))
    gaps.append('Single-benchmark event model and in-sample comparisons: alternative benchmarks/windows, formal inference and confounding events require review.')
    gaps.append('Date-level filing cutoffs do not establish intraday availability; check the original documents and share basis.')
    add('Review before relying on the analysis', '\n'.join('- '+x for x in gaps))
    return sections


def summary_markdown(sections):
    return '\n\n'.join(f'### {title}\n{body}' for title,body in sections)
