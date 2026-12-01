"""ATLAS operating stress tests and explicitly curated SEC supplements."""
from pathlib import Path
import math
import pandas as pd


def apply_supplements(financials, csv_path):
    """Use only matching company/period, known-by-cutoff verified source rows."""
    path = Path(csv_path)
    if not path.exists():
        return financials
    supplements = pd.read_csv(path, dtype={'CIK': int, 'Start': str, 'End': str, 'Filed': str})
    cutoff = financials['cutoff']
    eligible = supplements[(supplements.CIK == financials['cik']) &
                           (supplements.Filed <= cutoff) & (supplements.End <= cutoff)]
    table = financials['table'].copy().astype(float)
    periods = dict(financials['periods'])
    sources = financials['sources'].copy()
    added = []
    for (kind, start, end, filed, form), group in eligible.groupby(['Kind','Start','End','Filed','Form']):
        if kind == 'Annual supplement':
            matches = [k for k,p in periods.items() if k.startswith('Annual /') and p['start']==start and p['end']==end]
            if len(matches) != 1:
                continue
            label = matches[0]
        elif kind in ('Earnings release / Latest','Earnings release / Prior year'):
            latest = periods.get('Quarterly / Latest', {})
            # Do not replace a currently available full filing with an older release.
            newest_release = eligible[eligible.Kind == 'Earnings release / Latest']
            if newest_release.empty or latest.get('end','') >= newest_release.End.max():
                continue
            label = kind
            if label not in table.index:
                table.loc[label] = float('nan')
            periods[label] = {'start':start,'end':end,'filed':filed,'form':form}
        elif kind in ("Quarterly / Previous", "Quarterly / Previous prior year"):
            anchor = periods.get("Quarterly / Latest" if kind.endswith("Previous") else "Quarterly / Previous", {})
            if not anchor or kind in periods:
                continue
            duration = (pd.Timestamp(end) - pd.Timestamp(start)).days
            anchor_duration = (pd.Timestamp(anchor["end"]) - pd.Timestamp(anchor["start"])).days
            if not 70 <= duration <= 110 or abs(duration - anchor_duration) > 8:
                continue
            distance = (pd.Timestamp(anchor["start"] if kind.endswith("Previous") else anchor["end"]) - pd.Timestamp(end)).days
            if kind.endswith("Previous") and distance != 1:
                continue
            if kind.endswith("prior year") and not 350 <= distance <= 380:
                continue
            label = kind
            table.loc[label] = float("nan")
            periods[label] = {"start": start, "end": end, "filed": filed, "form": form}
        else:
            continue
        for _, r in group.iterrows():
            metric = r['Metric']
            if metric not in table.columns:
                table[metric] = float('nan')
            if pd.notna(table.loc[label, metric]):
                continue
            table.loc[label,metric] = float(r['Value'])
            added.append({'Period':label,'Metric':metric,'Value':r['Value'],'Unit':r['Unit'],
                          'Start':start,'End':end,'Filed':filed,'Form':form,'XBRL tag':'Manual verified supplement (not XBRL)',
                          'Accession':r['Accession'],'Filing URL':r['Filing URL']})
    def safe_ratio(a,b,scale=1):
        return a/b*scale if pd.notna(a) and pd.notna(b) and b>0 else float('nan')
    for label,row in table.iterrows():
        for metric,numerator in [('Gross margin (%)','Gross profit'),('Operating margin (%)','Operating income'),('Net margin (%)','Net income')]:
            table.loc[label,metric] = safe_ratio(row.get(numerator),row.get('Revenue'),100)
        table.loc[label,'Interest coverage (x)'] = safe_ratio(row.get('Operating income'),row.get('Interest expense'))
        table.loc[label,'Current ratio (x)'] = safe_ratio(row.get('Current assets'),row.get('Current liabilities'))
        a,b = row.get('Operating cash flow'),row.get('Purchases of PP&E and intangibles')
        if pd.notna(a) and pd.notna(b):
            table.loc[label,'Cash flow after PP&E and intangible purchases'] = a-b
    a,b='Earnings release / Latest','Earnings release / Prior year'
    if a in table.index and b in table.index:
        for metric in ('Revenue','Net income'):
            ratio = safe_ratio(table.loc[a,metric],table.loc[b,metric])
            table.loc[a,metric+' growth (%)'] = (ratio-1)*100
    if added:
        sources = pd.concat([sources,pd.DataFrame(added)],ignore_index=True)
    return {**financials,'table':table,'periods':periods,'sources':sources}


def make_baseline(row):
    def valid(key):
        value = row.get(key)
        return float(value) if pd.notna(value) and math.isfinite(float(value)) else None
    revenue,gross,ebit = [valid(k) for k in ('Revenue','Gross profit','Operating income')]
    if any(x is None for x in (revenue,gross,ebit)) or revenue<=0 or gross<0 or gross>revenue or gross-ebit<0:
        raise ValueError('Operating stress requires positive revenue, valid gross profit and nonnegative operating expenses.')
    interest=valid('Interest expense')
    if interest is not None and interest<0:
        interest=None
    return {'revenue':revenue,'gross_margin':gross/revenue,'opex':gross-ebit,'interest':interest}


def stress(b, decline_pct, compression_pp, variable_opex_pct, incremental_interest=0):
    """Same-period, static scenario; currency inputs in original USD."""
    if not (0<=decline_pct<=100 and 0<=compression_pp<=100 and 0<=variable_opex_pct<=100 and incremental_interest>=0):
        raise ValueError('Scenario assumptions out of range.')
    r=b['revenue']*(1-decline_pct/100)
    margin=b['gross_margin']-compression_pp/100
    v=variable_opex_pct/100
    opex=b['opex']*((1-v)+v*r/b['revenue'])
    gross=r*margin
    ebit=gross-opex
    interest=None if b['interest'] is None else b['interest']+incremental_interest
    coverage=ebit/interest if interest is not None and interest>0 else None
    return {'Revenue':r,'Gross profit':gross,'Operating expenses':opex,'Operating income':ebit,'Operating margin (%)':ebit/r*100 if r>0 else None,'Interest expense':interest,'Interest coverage (x)':coverage}


def reverse_stress(b, compression_pp, variable_opex_pct, target_ebit=0):
    """Revenue decline needed to reach target EBIT, conditional on shocked margin."""
    margin=b['gross_margin']-compression_pp/100
    v=variable_opex_pct/100
    fixed=b['opex']*(1-v)
    contribution=margin-b['opex']*v/b['revenue']
    at_zero_decline=b['revenue']*contribution-fixed
    if at_zero_decline<=target_ebit:
        return {'status':'Already at or below threshold under selected margin','decline_pct':0.0}
    if contribution<=0:
        return {'status':'No crossing in the model','decline_pct':None}
    threshold=(fixed+target_ebit)/contribution
    if not 0<=threshold<=b['revenue']:
        return {'status':'No crossing in the model','decline_pct':None}
    return {'status':'Threshold reached','decline_pct':(1-threshold/b['revenue'])*100}
