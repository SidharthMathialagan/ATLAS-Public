"""ATLAS report presentation layer (standard library only).

Converts a generated ATLAS Markdown report to readable Markdown tables and
creates a shorter executive brief. It never recomputes or changes the model.

Usage:
    python atlas_report_formatter.py /path/to/ATLAS_report.md

Outputs are written next to the input as *_polished.md and *_brief.md.
"""

from __future__ import annotations

import argparse
import math
import re
from pathlib import Path


MONEY_FIELDS = {
    'Revenue', 'Gross profit', 'Operating income', 'Net income',
    'Operating cash flow', 'Capital expenditure', 'Interest expense',
    'Cash and equivalents', 'Current assets', 'Current liabilities',
    'Equity', 'Current long-term debt', 'Noncurrent long-term debt',
    'Short-term borrowings', 'Free cash flow',
    'Long-term debt (current + noncurrent)', 'Debt (three reported components)',
    'Net debt (three reported components)',
    'Purchases of PP&E and intangibles',
    'Cash flow after PP&E and intangible purchases', 'Operating expenses',
}
PERCENT_FIELDS = {
    'Gross margin (%)', 'Operating margin (%)', 'Net margin (%)',
    'Revenue growth (%)', 'Net income growth (%)',
    'Revenue decline (%)', 'Variable opex (%)',
}
RATIO_FIELDS = {
    'Current ratio (x)', 'Interest coverage (x)', 'Debt / equity (x)',
}
EPS_FIELDS = {'Diluted EPS'}


def split_sections(md: str, depth: int = 2) -> list[tuple[str, str]]:
    """Extract Markdown sections at one heading depth without losing bodies."""
    marker = '#' * depth + ' '
    matches = list(re.finditer(r'(?m)^' + re.escape(marker) + r'([^\n]+)\s*$', md))
    return [(m.group(1).strip(), md[m.end():(matches[i+1].start() if i+1 < len(matches) else len(md))].strip())
            for i, m in enumerate(matches)]


def sections_dict(md: str, depth: int = 2) -> dict[str, str]:
    return dict(split_sections(md, depth))


def float_or_none(raw: str | None) -> float | None:
    if raw is None or str(raw).strip().lower() in ('none', 'unavailable', 'nan', ''):
        return None
    try:
        value = float(str(raw).strip())
        return value if math.isfinite(value) else None
    except ValueError:
        return None


def money(value: float | None) -> str:
    if value is None:
        return '—'
    # USD amounts remain in the original period, with no currency conversion.
    prefix = '-$' if value < 0 else '$'
    magnitude = abs(value)
    if magnitude >= 1e9:
        return f'{prefix}{magnitude / 1e9:,.2f}bn'
    if magnitude >= 1e6:
        return f'{prefix}{magnitude / 1e6:,.2f}m'
    return f'{prefix}{magnitude:,.2f}'


def display(label: str, raw: str | None) -> str:
    value = float_or_none(raw)
    if value is None:
        return '—'
    if label in MONEY_FIELDS or label in {'Net interest income', 'Noninterest revenue', 'Managed net revenue', 'Noninterest expense', 'Provision for credit losses', 'Net charge-offs', 'Incremental interest (USD)'}:
        return money(value)
    if label in EPS_FIELDS:
        return f'${value:,.2f}/share'
    if label in PERCENT_FIELDS or label.endswith(' (%)'):
        return f'{value:,.2f}%'
    if label in RATIO_FIELDS:
        return f'{value:,.2f}x'
    if label == 'Margin compression (pp)':
        return f'{value:,.2f} pp'
    return f'{value:,.2f}'


def markdown_table(headers: list[str], rows: list[list[str]]) -> str:
    def clean(v):
        return str(v).replace('|', '\\|').replace('\n', ' ')
    table = ['| ' + ' | '.join(map(clean, headers)) + ' |',
             '| ' + ' | '.join(['---'] * len(headers)) + ' |']
    table += ['| ' + ' | '.join(map(clean, row)) + ' |' for row in rows]
    return '\n'.join(table)


def field_lines(section: str) -> dict[str, str]:
    values = {}
    for line in section.splitlines():
        m = re.match(r'^- ([^:]+):\s*(.+)\s*$', line.strip())
        if m:
            values[m.group(1).strip()] = m.group(2).strip()
    return values


def format_market(section: str) -> str:
    rows, caveats = [], []
    for line in section.splitlines():
        if not line.strip():
            continue
        if ':' in line and not line.startswith('Model:'):
            k, v = line.split(':', 1)
            rows.append([k.strip(), v.strip()])
        else:
            caveats.append(line.strip())
    return markdown_table(['Indicator', 'Reported result'], rows) + ('\n\n' + '\n\n'.join(caveats) if caveats else '')


def format_financials(section: str) -> str:
    parts = split_sections(section, 3)
    prefix = section.split('### ', 1)[0].strip()
    if not parts:
        return section
    groups = {}
    appendix = []
    for heading, body in parts:
        if heading.startswith('Filing URLs'):
            appendix.append('### Filing URLs\n\n' + body)
            continue
        base = heading.split(' · ', 1)[0]
        if ' / ' not in base:
            appendix.append('### ' + heading + '\n\n' + body)
            continue
        category, period = base.split(' / ', 1)
        groups.setdefault(category, {})[period] = (heading, field_lines(body))
    result = [prefix]
    for category, periods in groups.items():
        result.append('### ' + category)
        latest = periods.get('Latest')
        prior = periods.get('Prior year')
        for which, entry in [('Latest', latest), ('Prior year', prior)]:
            if entry:
                result.append(f'**{which}:** {entry[0].split(" · ", 1)[-1]}')
        columns = [(which, periods[which]) for which in ("Latest", "Prior year", "Previous", "Previous prior year")
                   if which in periods]
        for which, entry in columns[2:]:
            result.append(f'**{which}:** {entry[0].split(" · ", 1)[-1]}')
        keys = list(dict.fromkeys(key for _, entry in columns for key in entry[1]))
        rows = [[key, *(display(key, entry[1].get(key)) for _, entry in columns)] for key in keys]
        result.append(markdown_table(['Metric', *(which for which, _ in columns)], rows))
    result.append('**Data note:** USD unless otherwise shown. An em dash (—) means unavailable, not zero. Reported values are rounded for presentation; underlying CSV exports retain their original precision.')
    result.extend(appendix)
    return '\n\n'.join(filter(None, result))


def format_valuation(section: str) -> str:
    if section.startswith(("Unavailable", "Not available")):
        return section
    before, provenance = section.split('Symmetric exact price-identity decomposition', 1) if 'Symmetric exact price-identity decomposition' in section else (section, '')
    fields = field_lines(before)
    lookup = [
        ('Closing share price', 'price_before', 'price_after', 'USD'),
        ('Approx. trailing diluted EPS', 'eps_before', 'eps_after', 'EPS'),
        ('Approx. trailing P/E', 'pe_before', 'pe_after', 'multiple'),
    ]
    rows = []
    for title, b, a, unit in lookup:
        bv, av = float_or_none(fields.get(b)), float_or_none(fields.get(a))
        def fmt(v):
            if v is None: return '—'
            if unit in ('USD', 'EPS'): return f'${v:,.2f}'
            return f'{v:,.2f}x'
        rows.append([title, fmt(bv), fmt(av)])
    change_fields = [
        ('EPS change', 'eps_change_pct', '%'),
        ('P/E change', 'multiple_change_pct', '%'),
        ('Price change', 'price_change_pct', '%'),
        ('Earnings contribution', 'earnings_effect_pp', ' pp'),
        ('Multiple contribution', 'multiple_effect_pp', ' pp'),
    ]
    changes = []
    for label, key, suffix in change_fields:
        v = float_or_none(fields.get(key))
        changes.append([label, f'{v:+,.2f}{suffix}' if v is not None else '—'])
    intro = before.split('- price_before:', 1)[0].strip()
    tail = 'Symmetric exact price-identity decomposition' + provenance if provenance else ''
    notes = re.findall(r'(?m)^- (Before event EPS.+|After event EPS.+)$', tail)
    post = tail.split('\n', 1)[0]
    return '\n\n'.join(filter(None, [
        intro,
        '### Price and trailing earnings',
        markdown_table(['Measure', 'Before event', 'After event'], rows),
        '### Exact symmetric price attribution',
        markdown_table(['Component', 'Reported change'], changes),
        '**Dollar contribution:** earnings ' + money(float_or_none(fields.get('earnings_effect_usd'))) +
        '; valuation multiple ' + money(float_or_none(fields.get('multiple_effect_usd'))) + '.',
        post + ' This is descriptive, not proof of fair value or market participants\' motives.',
        ('### Trailing EPS source trail\n' + '\n'.join('- ' + n for n in notes)) if notes else '',
    ]))


def stress_inputs(section: str) -> tuple[float | None, float | None]:
    """Extract the selected revenue shock and additional interest *input*.

    The latter is an assumption, not reported interest expense.
    """
    decline = re.search(r"(?m)^Shock:\s*([\d.]+)% revenue reduction", section)
    interest = re.search(r"(?m)^Additional period interest:\s*USD\s*([\d,]+(?:\.\d+)?)", section)
    return (float_or_none(decline.group(1) if decline else None),
            float_or_none(interest.group(1).replace(',', '') if interest else None))


def threshold_readout(percent: float | None, selected: float | None, name: str) -> str:
    """Describe solver crossings relative to the user's *selected* scenario."""
    if percent is None:
        return f'**{name}:** No crossing found within the modelled range.'
    result = f'**{name}:** {percent:.2f}% decline from baseline revenue.'
    if selected is None:
        return result + ' This is a modelled threshold, not the current stress result.'
    gap = percent - selected
    if gap > 1e-8:
        return (result + f' The selected {selected:g}% revenue decline is {gap:.2f} '
                'percentage points BELOW this threshold; it has not been reached in the selected scenario.')
    if gap < -1e-8:
        return (result + f' The selected {selected:g}% revenue decline is {-gap:.2f} '
                'percentage points BEYOND the modelled threshold.')
    return result + ' The selected stress is at this threshold.'


def clarify_old_summary(text: str, stress_section: str) -> str:
    """Clarify a legacy raw-report sentence without altering any model inputs."""
    selected, _ = stress_inputs(stress_section)
    pattern = (r'Operating threshold:\s*([\d.]+)% decline from baseline revenue '
               r'at the selected margin and cost assumptions \(Threshold reached\)\.')

    def replacement(match: re.Match[str]) -> str:
        n = float(match.group(1))
        if selected is None:
            return (f'Modelled operating break-even occurs at a revenue decline of {n:.2f}% '
                    'under the stated assumptions.')
        delta = n - selected
        if delta > 1e-8:
            return (f'Modelled operating break-even occurs at a revenue decline of {n:.2f}%; '
                    f'the selected {selected:g}% scenario remains {delta:.2f} '
                    'percentage points below that threshold.')
        if delta < -1e-8:
            return (f'Modelled operating break-even occurs at a revenue decline of {n:.2f}%; '
                    f'the selected {selected:g}% scenario is {-delta:.2f} '
                    'percentage points beyond that threshold.')
        return (f'The selected {selected:g}% scenario is at the modelled '
                f'operating break-even threshold of {n:.2f}%.')

    return re.sub(pattern, replacement, text)


def format_stress(section: str) -> str:
    """Readable scenarios, distinguishing user inputs from unavailable disclosures."""
    line_re = re.compile(r'^- ([^:]+): baseline (.+?); selected stress (.+)$')
    headline, _, remaining = section.partition('### Baseline vs selected stress')
    baseline_block, sep, after = remaining.partition('### Scenarios')
    selected_decline, interest_input = stress_inputs(section)

    baseline = []
    missing_reported_interest = False
    for line in baseline_block.splitlines():
        m = line_re.match(line.strip())
        if not m:
            continue
        name, base, stressed = m.groups()
        if name == 'Interest expense' and float_or_none(base) is None:
            missing_reported_interest = True
        baseline.append([name, display(name, base), display(name, stressed)])

    # Replace raw solver status with a comparison against the chosen shock.
    operating = next((line.strip() for line in baseline_block.splitlines()
                      if line.startswith('Operating break-even reverse test:')), '')
    threshold = ''
    if 'Already at or below threshold' in operating:
        threshold = '**Modelled operating break-even:** At the selected margin, operating income is already at or below zero before sales fall.'
    elif operating:
        t = re.search(r"'decline_pct':\s*([-\d.]+|None)", operating)
        threshold = threshold_readout(
            float_or_none(t.group(1) if t else None), selected_decline,
            'Modelled operating break-even')

    coverage = next((line.strip() for line in baseline_block.splitlines()
                     if line.startswith('Coverage threshold ')), '')
    coverage_text = ''
    if 'Already at or below threshold' in coverage:
        coverage_text = '**Modelled interest coverage:** At the selected margin, coverage is already at or below the chosen target before sales fall.'
    elif coverage:
        label, _, payload = coverage.partition(':')
        c_pct = re.search(r"'decline_pct':\s*([-\d.]+|None)", payload)
        coverage_text = threshold_readout(
            float_or_none(c_pct.group(1) if c_pct else None),
            selected_decline, 'Modelled ' + label.lower())

    # Rewrite the headline without implying the baseline interest expense is zero.
    headline = re.sub(
        r'(?m)^Additional period interest:\s*USD\s*[\d,.]+\.?$',
        ('**Additional interest assumption (selected period):** '
         + (money(interest_input) if interest_input is not None else 'Unavailable')
         + '. This is an input, NOT reported interest expense.'),
        headline.strip())

    scenarios, cost_rows = [], []
    tail = after.split('Download scenario and sensitivity CSVs', 1)[0] if sep else ''
    for line in tail.splitlines():
        m = re.match(r'^- (.+?):\s*(.+)', line.strip())
        if not m:
            continue
        label, rest = m.groups()
        vals = dict(piece.split('=', 1) for piece in rest.split('; ') if '=' in piece)
        if not vals:
            continue
        reported_incremental = float_or_none(vals.get('Incremental interest (USD)'))
        if reported_incremental is not None:
            incremental_display = money(reported_incremental)
        elif interest_input is not None:
            # Not a model output when baseline interest information is missing.
            incremental_display = money(interest_input) + ' (input only)'
        else:
            incremental_display = '—'
        cost_rows.append([
            label, display('Gross profit', vals.get('Gross profit')),
            display('Operating expenses', vals.get('Operating expenses')),
            incremental_display,
            display('Interest expense', vals.get('Interest expense')),
        ])
        scenarios.append([
            label,
            display('Revenue decline (%)', vals.get('Revenue decline (%)')),
            display('Margin compression (pp)', vals.get('Margin compression (pp)')),
            display('Revenue', vals.get('Revenue')),
            display('Operating income', vals.get('Operating income')),
            display('Operating margin (%)', vals.get('Operating margin (%)')),
            display('Interest coverage (x)', vals.get('Interest coverage (x)')),
        ])
    text = [headline]
    if baseline:
        text += ['### Selected stress versus reported baseline',
                 markdown_table(['Metric', 'Reported baseline', 'Selected stress'], baseline)]
    if threshold:
        text.append(threshold)
    if coverage_text:
        text.append(coverage_text)
    if scenarios:
        text += ['### Scenario comparisons', markdown_table(
            ['Scenario', 'Revenue decline', 'Margin compression', 'Revenue',
             'Operating income', 'Operating margin', 'Interest coverage'], scenarios)]
        text += ['### Scenario cost components', markdown_table(
            ['Scenario', 'Gross profit', 'Operating expenses',
             'Incremental interest input / model output', 'Reported interest expense'], cost_rows)]
    if missing_reported_interest:
        text.append('**Interest-data distinction:** The additional interest input is '
                    'a scenario assumption; the company’s actual interest expense for '
                    'this period was unavailable. Total interest expense and coverage '
                    'remain unavailable, not zero. An “input only” entry is NOT a '
                    'calculated expense or a source filing value.')
    text.append('Model scope: same-period operating sensitivities only. No liquidity '
                'forecast, debt maturities, covenants, default probability or causal attribution.')
    text.append('Download scenario and sensitivity CSVs from ATLAS for complete '
                'matrices and original-precision figures.')
    return '\n\n'.join(filter(None, text))


def executive_brief(md: str) -> str:
    sections = sections_dict(md)
    summary = sections.get('Executive research summary', '')
    summary = clarify_old_summary(summary, sections.get('Operating stress and scenario sensitivities', ''))
    if not summary:
        raise ValueError('ATLAS executive research summary not found. This version of the formatter requires the integrated Markdown report.')
    source_title = md.splitlines()[0].lstrip('# ').strip()
    meta = next((x.strip() for x in md.splitlines()[1:8] if 'Generated for first event' in x), '')
    executive = split_sections(summary, 3)
    key = dict(executive)
    risk = key.get('Operating resilience', '')
    # Original findings remain verbatim, preserving uncertainty and caution.
    selected = [('Market reaction', key.get('Market reaction')),
                ('Corporate fundamentals', key.get('Corporate fundamentals')),
                ('Valuation', key.get('Valuation')),
                ('Connected Financial Insights', key.get('Connected Financial Insights') or key.get('Cross-module observation')),
                ('Operating resilience', risk)]
    lines = [f'# ATLAS | Executive Research Brief', '', f'**Case:** {source_title}',
             f'**Research snapshot:** {meta}', '',
             '> Analytical support only. Calculations and source assertions require independent validation before publication.',
             '', '## Key findings']
    for title, value in selected:
        if value:
            lines += ['', f'### {title}', value.strip()]
    for heading in ('Benchmark sensitivity', 'Automatic peer comparison'):
        section = sections.get(heading, '')
        explanation = next((line for line in section.splitlines()
                            if line.startswith('**Interpretation:**')), '')
        if explanation:
            lines += ['', f'### {heading}', explanation]
    if 'Review before relying on the analysis' in key:
        lines += ['', '## Important data and model limitations', key['Review before relying on the analysis'].strip()]
    lines += ['', '## Sources and detailed methodology',
              'Refer to the accompanying ATLAS integrated research report, filing URLs and downloadable source-trail CSVs. '
              'Figures, data cutoffs and all stress assumptions are case-specific; model outputs are not price targets, forecasts, or proof of causation.', '']
    return '\n'.join(lines)


def executive_pdf_record(md: str) -> str:
    """Select the case's principal shared observations and source references."""
    sections = sections_dict(md)
    key = sections_dict(sections.get("Executive research summary", ""), 3)
    meta = next((line for line in md.splitlines() if line.startswith("Generated for first event")), "")
    lines = ["# ATLAS | Executive Research Brief", meta, "## Key findings"]
    metrics = [line for line in sections.get("Market intelligence", "").splitlines()
               if "-session return:" in line or "-session CAR:" in line or "Benchmark-relative return:" in line]
    if metrics:
        lines += ["### Market performance", " · ".join(metrics)]
    for heading, paragraphs in (("Market reaction", 3), ("Corporate fundamentals", 1),
                                ("Valuation", 2), ("Operating resilience", 2)):
        body = key.get(heading, "")
        if not body or body.startswith(("Unavailable", "No supported")):
            continue
        parts = re.split(r"\n\s*\n", body)
        if heading == "Corporate fundamentals":
            more = next((p for p in parts if "**Cash generation.**" in p), None)
            if more:
                parts = [parts[0], more]
                paragraphs = 2
            elif body.startswith("Bank."):
                efficiency = next((p for p in parts if "share of managed revenue" in p or "measure of operating efficiency" in p), None)
                net_interest = next((p for p in parts if p.startswith("**Net interest income.**")), None)
                parts = [parts[0], *(p for p in (net_interest, efficiency) if p)]
                paragraphs = len(parts)
        lines += [f"### {heading}", "\n\n".join(parts[:paragraphs])]
    for heading in ("Automatic peer comparison", "Benchmark sensitivity"):
        interpretation = next((line.removeprefix("**Interpretation:** ") for line in sections.get(heading, "").splitlines()
                               if line.startswith("**Interpretation:**")), None)
        if interpretation:
            lines += [f"### {heading}", interpretation]
    connected = key.get("Connected Financial Insights")
    if connected:
        lines += ["### Connected Financial Insights", connected.split("\n\n")[0]]
    lines += ["## Sources and limitations",
              "Daily adjusted closes and reported filings where available. The full report records the price source, "
              "fitting window, scenario inputs and filing trail. Model-adjusted results measure deviations from historical "
              "relationships. Operating scenarios are conditional on the selected inputs."]
    missing = [f"{title} unavailable." for title in ("Corporate fundamentals", "Valuation", "Operating resilience")
               if key.get(title, "").startswith(("Unavailable", "No supported"))]
    for line in missing:
        lines.append(line)
    urls = list(dict.fromkeys(re.findall(r"https?://[^\s,)]+", sections.get("Corporate financial intelligence", ""))))
    for index, url in enumerate(urls[:4], 1):
        form = "SEC earnings release exhibit" if any(token in url.lower() for token in ("ex99", "narrative")) else "SEC financial filing"
        period = next((line.lstrip("# ") for line in sections.get("Corporate financial intelligence", "").splitlines()
                       if line.startswith("### Earnings release" if form.startswith("SEC earnings") else "### Quarterly")), "")
        lines.append(f"[{form}{' · ' + period if period else ''}]({url})")
    lines.append("[Yahoo Finance historical prices](https://finance.yahoo.com/)")
    if "Event sources" in sections:
        lines.append(sections["Event sources"])
    return "\n\n".join(lines)


def polish_report(md: str) -> str:
    parts = split_sections(md)
    if not parts or not any(x[0] == 'Executive research summary' for x in parts):
        raise ValueError('The supplied file is not a compatible ATLAS integrated research report.')
    source_title = md.splitlines()[0].lstrip('# ').strip()
    meta = next((x.strip() for x in md.splitlines()[1:8] if 'Generated for first event' in x), '')
    lines = ['# ' + source_title, '', meta, '',
             '**Reading note:** Financial figures are rounded for readability; all underlying ATLAS calculations remain unchanged. '
             '“—” means unavailable, not zero. Verify market data, filing dates and event timing before external publication.', '']
    stress_section = dict(parts).get('Operating stress and scenario sensitivities', '')
    for header, content in parts:
        if header == 'Executive research summary':
            body = clarify_old_summary(content, stress_section)
        elif header == 'Market intelligence':
            body = format_market(content)
        elif header == 'Corporate financial intelligence':
            body = format_financials(content)
        elif header == 'Valuation decomposition':
            body = format_valuation(content)
        elif header == 'Operating stress and scenario sensitivities':
            body = format_stress(content)
        else:
            body = content
        lines.extend(['## ' + header, '', body, ''])
    return '\n'.join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description='Polish ATLAS integrated Markdown reports')
    parser.add_argument('input_file', type=Path, help='Path of original ATLAS integrated .md file')
    args = parser.parse_args()
    src = args.input_file.expanduser().resolve()
    raw = src.read_text(encoding='utf-8')
    polished = src.with_name(src.stem + '_polished.md')
    brief = src.with_name(src.stem + '_brief.md')
    polished.write_text(polish_report(raw), encoding='utf-8')
    brief.write_text(executive_brief(raw), encoding='utf-8')
    print(f'Saved polished report: {polished}')
    print(f'Saved executive brief: {brief}')


if __name__ == '__main__':
    main()
