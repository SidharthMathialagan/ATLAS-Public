"""ATLAS | SEC US-GAAP financial extraction (v0.9).

All figures are point-in-time to the supplied *filing-date* cutoff. A standalone
cash-flow quarter may be recovered as YTD(this quarter) minus YTD(prior quarter)
within the same fiscal year. The component filings are retained in the source
trail. Diluted EPS is NEVER reconstructed by subtracting YTD EPS.
"""
from datetime import date, timedelta
import math
import threading
import time

import pandas as pd
import requests

TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
# Verified SEC successor filing. Ticker continuity does not imply identical legal borrower scope.
XOM_SUCCESSOR_DATE = date(2026, 7, 1)
XOM_SUCCESSOR_CIK = 2115436
XOM_PREDECESSOR_CIK = 34088
XOM_SUCCESSOR_FILING = ("https://www.sec.gov/Archives/edgar/data/2115436/"
                        "000119312526291990/d71068d8k12b.htm")
FACTS_URL = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json"

TAGS = {
    "Revenue": ("RevenueFromContractWithCustomerExcludingAssessedTax", "Revenues", "SalesRevenueNet"),
    "Gross profit": ("GrossProfit",),
    "Operating income": ("OperatingIncomeLoss",),
    "Net income": ("NetIncomeLoss",),
    "Diluted EPS": ("EarningsPerShareDiluted",),
    "Operating cash flow": ("NetCashProvidedByUsedInOperatingActivities",),
    "Capital expenditure": ("PaymentsToAcquirePropertyPlantAndEquipment",),
    "Interest expense": ("InterestExpense", "InterestAndDebtExpense"),
    "Cash and equivalents": ("CashAndCashEquivalentsAtCarryingValue",),
    "Current assets": ("AssetsCurrent",),
    "Current liabilities": ("LiabilitiesCurrent",),
    "Equity": ("StockholdersEquity",),
    "Current long-term debt": ("LongTermDebtCurrent",),
    "Noncurrent long-term debt": ("LongTermDebtNoncurrent",),
    "Short-term borrowings": ("ShortTermBorrowings",),
}
BALANCE = {
    "Cash and equivalents", "Current assets", "Current liabilities", "Equity",
    "Current long-term debt", "Noncurrent long-term debt", "Short-term borrowings",
}
YTD_DIFFERENCE = {"Operating cash flow", "Capital expenditure"}
ELIGIBLE_FORMS = {"10-K", "10-K/A", "10-Q", "10-Q/A"}


_SEC_LOCK = threading.Lock()
_SEC_CACHE = {}
_SEC_LAST_REQUEST = 0.0


def get_json(url, email, *, fresh=False, provenance=None):
    return _get_sec(url, email, fresh=fresh, provenance=provenance)


def get_filing_html(url, email):
    return _get_sec(url, email, as_html=True)


def _get_sec(url, email, *, fresh=False, provenance=None, as_html=False):
    if not email or "@" not in email or any(c.isspace() for c in email):
        raise ValueError("Configure a valid SEC operator email locally, or enter it for this session.")
    global _SEC_LAST_REQUEST
    ttl = 21600 if url == TICKERS_URL or as_html else 900
    cache_key = (url, "html") if as_html else url
    with _SEC_LOCK:
        now = time.monotonic()
        cached = _SEC_CACHE.get(cache_key)
        if cached and not fresh and now - cached[0] < ttl:
            if provenance is not None:
                provenance[url] = "Recent cache"
            return cached[1]
        for attempt in range(2):
            time.sleep(max(0, .25 - (time.monotonic() - _SEC_LAST_REQUEST)))
            _SEC_LAST_REQUEST = time.monotonic()
            try:
                response = requests.get(
                    url, headers={"User-Agent": f"ATLAS Research {email}"},
                    timeout=(5, 15),
                )
            except (requests.Timeout, requests.ConnectionError):
                if attempt:
                    raise
                time.sleep(.5)
                continue
            if response.status_code in {500, 502, 503, 504} and not attempt:
                time.sleep(.5)
                continue
            response.raise_for_status()
            result = response.text if as_html else response.json()
            if len(_SEC_CACHE) >= 16:
                _SEC_CACHE.pop(next(iter(_SEC_CACHE)))
            _SEC_CACHE[cache_key] = (time.monotonic(), result)
            if provenance is not None:
                provenance[url] = "Fresh SEC response"
            return result


def fetch_company(ticker, email, *, fresh=False, cutoff=None):
    provenance = {}
    mapping = get_json(TICKERS_URL, email, provenance=provenance)
    entry = next((x for x in mapping.values() if x["ticker"].upper() == ticker.upper()), None)
    if entry is None:
        raise ValueError(f"{ticker} is not in the SEC ticker directory.")
    cik = int(entry["cik_str"])
    registrant_note = None
    if ticker.upper() == "XOM" and cik in (XOM_PREDECESSOR_CIK, XOM_SUCCESSOR_CIK):
        before_merger = cutoff is not None and pd.Timestamp(cutoff).date() < XOM_SUCCESSOR_DATE
        cik = XOM_PREDECESSOR_CIK if before_merger else XOM_SUCCESSOR_CIK
        registrant_note = ("Predecessor registrant before 1 July 2026" if before_merger
                           else "Successor holding company from 1 July 2026")
    facts_url = FACTS_URL.format(cik=cik)
    facts = dict(get_json(facts_url, email, fresh=fresh, provenance=provenance))
    if int(facts.get("cik", -1)) != cik:
        raise ValueError("SEC Company Facts did not match the ticker directory CIK.")
    submissions = f"https://data.sec.gov/submissions/CIK{cik:010d}.json"
    try:
        facts["sic"] = get_json(submissions, email, provenance=provenance).get("sic")
    except (requests.RequestException, ValueError):
        provenance[submissions] = "Unavailable"
    facts["retrieval"] = {"Company Facts": provenance[facts_url], "Ticker directory": provenance[TICKERS_URL],
                          "Issuer classification": provenance[submissions]}
    if registrant_note:
        facts["registrant_note"] = registrant_note
        facts["registrant_source"] = XOM_SUCCESSOR_FILING
    return facts


def _duration(r):
    if not r.get("start"):
        return None
    try:
        return (date.fromisoformat(r["end"]) - date.fromisoformat(r["start"])).days
    except (ValueError, KeyError):
        return None


def _filing_url(cik, r):
    accn = r["accn"]
    # The successor's Company Facts carries this predecessor filing as a YTD component.
    # EDGAR accession prefixes are generally not a reliable substitute for filer CIK.
    if cik == XOM_SUCCESSOR_CIK and accn == "0000034088-26-000093":
        cik = XOM_PREDECESSOR_CIK
    # SEC archive index name retains hyphens; directory omits them.
    return (f"https://www.sec.gov/Archives/edgar/data/{cik}/"
            f"{accn.replace('-', '')}/{accn}-index.html")


def _choose(pool, tags):
    """Select an unambiguous fact, preferring the newest filing and tag order."""
    if not pool:
        return None
    filed = max(r["filed"] for r in pool)
    pool = [r for r in pool if r["filed"] == filed]
    for tag in tags:
        same = [r for r in pool if r["tag"] == tag]
        if not same:
            continue
        # Multiple contexts with different values are intentionally rejected.
        return same[0] if len({r["val"] for r in same}) == 1 else None
    return None


def extract_financials(data, cutoff, *, additional_tags=None, additional_balance=(), additional_ytd=(), period_end=None):
    cutoff = pd.Timestamp(cutoff).date().isoformat()
    facts = data.get("facts", {}).get("us-gaap", {})
    if not facts:
        raise ValueError("No standard US-GAAP facts available. IFRS and custom tags are not supported yet.")
    cik = int(data["cik"])
    metric_tags = {**TAGS, **(additional_tags or {})}
    balances = BALANCE | set(additional_balance)
    ytd_metrics = YTD_DIFFERENCE | set(additional_ytd)
    period_end = pd.Timestamp(period_end).date().isoformat() if period_end else None

    def records(metric):
        unit = "USD/shares" if metric == "Diluted EPS" else "USD"
        for tag in metric_tags[metric]:
            for r in facts.get(tag, {}).get("units", {}).get(unit, []):
                if (r.get("form") in ELIGIBLE_FORMS and r.get("filed")
                    and r["filed"] <= cutoff and r.get("end") and r["end"] <= cutoff
                    and r.get("accn") and isinstance(r.get("val"), (float, int))
                    and math.isfinite(r["val"])):
                    yield {**r, "tag": tag, "unit": unit}

    # Materialise once rather than repeatedly scanning every fact for every row.
    by_metric = {metric: list(records(metric)) for metric in metric_tags}
    rows, sources, periods = [], [], {}

    def provenance(label, metric, r, role="Reported", derived=None, formula=""):
        sources.append({
            "Period": label, "Metric": metric, "Value": r["val"],
            "Unit": r["unit"], "Start": r.get("start", ""), "End": r["end"],
            "Filed": r["filed"], "Form": r["form"], "XBRL tag": r["tag"],
            "Accession": r["accn"], "Filing URL": _filing_url(cik, r),
            "Source role": role, "Derived result": derived,
            "Derivation": formula,
        })

    def recover_quarterly_cash_flow(metric, anchor, label):
        """Recover Q2/Q3 flows from comparable current- and prior-quarter YTDs.

        Require matching fiscal-year start and XBRL concept. Never subtract
        cross-tag values or annual observations or use later-filed revisions.
        """
        current_pool = [
            r for r in by_metric[metric]
            if r["accn"] == anchor["accn"] and r["end"] == anchor["end"]
            and r.get("start") and r["start"] < anchor["start"]
            and 140 <= _duration(r) <= 310
        ]
        for tag in metric_tags[metric]:
            current = _choose([r for r in current_pool if r["tag"] == tag], (tag,))
            if current is None:
                continue
            prior_pool = [
                r for r in by_metric[metric]
                if r["tag"] == tag and r.get("start") == current["start"]
                and r["filed"] <= anchor["filed"]
                and abs((date.fromisoformat(r["end"]) -
                         (date.fromisoformat(anchor["start"]) - timedelta(days=1))).days) <= 3
                and 60 <= _duration(r) < _duration(current)
                and r["end"] < current["end"]
            ]
            prior = _choose(prior_pool, (tag,))
            if prior is None:
                continue
            derived = current["val"] - prior["val"]
            expression = "Current FY-to-date less previous FY-to-date (same US-GAAP tag)"
            provenance(label, metric, current, "Current YTD component", derived, expression)
            provenance(label, metric, prior, "Previous YTD component", derived, expression)
            return derived
        return None

    def anchors(kind):
        return [r for r in by_metric["Revenue"] if _duration(r) is not None
                and ((kind == "Annual" and r["form"].startswith("10-K") and 330 <= _duration(r) <= 380)
                     or (kind == "Quarterly" and r["form"].startswith("10-Q") and 70 <= _duration(r) <= 110))]

    for kind in ("Annual", "Quarterly"):
        pool = anchors(kind)
        if not pool:
            continue
        newest = period_end or max(r["end"] for r in pool)
        if not any(r["end"] == newest for r in pool):
            continue
        anchor = _choose([r for r in pool if r["end"] == newest], TAGS["Revenue"])
        if anchor is None:
            continue
        prior_pool = [r for r in pool if 350 <=
                      (date.fromisoformat(newest) - date.fromisoformat(r["end"])).days <= 380]
        prior = (_choose([r for r in prior_pool if r["end"] == max(x["end"] for x in prior_pool)],
                         TAGS["Revenue"]) if prior_pool else None)
        slots = [("Latest", anchor), ("Prior year", prior)]
        if kind == "Quarterly":
            # Show sequential comparisons only for contiguous, comparable quarters.
            preceding = [r for r in pool if r["tag"] == anchor["tag"]
                         and (date.fromisoformat(anchor["start"]) - date.fromisoformat(r["end"])).days == 1
                         and abs(_duration(r) - _duration(anchor)) <= 8]
            previous = _choose(preceding, (anchor["tag"],))
            if previous is not None:
                slots.append(("Previous", previous))
                candidates = [r for r in pool if r["tag"] == previous["tag"]
                              and 350 <= (date.fromisoformat(previous["end"]) - date.fromisoformat(r["end"])).days <= 380
                              and abs(_duration(r) - _duration(previous)) <= 8]
                slots.append(("Previous prior year", _choose(candidates, (previous["tag"],))))
        for slot, a in slots:
            if a is None:
                continue
            label = f"{kind} / {slot}"
            vals = {}
            for metric, tags in metric_tags.items():
                # Income statement values: exact standalone quarter or fiscal year.
                # Balance sheet values: point-in-time on the anchor's end date.
                candidates = [
                    r for r in by_metric[metric]
                    if r["accn"] == a["accn"] and r["end"] == a["end"]
                    and (not r.get("start") if metric in balances else r.get("start") == a["start"])
                ]
                rec = a if metric == "Revenue" else _choose(candidates, tags)
                if rec is not None:
                    vals[metric] = rec["val"]
                    provenance(label, metric, rec)
                elif kind == "Quarterly" and metric in ytd_metrics:
                    vals[metric] = recover_quarterly_cash_flow(metric, a, label)
                else:
                    vals[metric] = None
            periods[label] = {"start": a["start"], "end": a["end"],
                              "filed": a["filed"], "form": a["form"]}

            def ratio(numer, denom, scale=1):
                return numer / denom * scale if numer is not None and denom is not None and denom > 0 else None

            def subtract(a_, b_):
                return a_ - b_ if a_ is not None and b_ is not None else None

            vals["Gross margin (%)"] = ratio(vals["Gross profit"], vals["Revenue"], 100)
            vals["Operating margin (%)"] = ratio(vals["Operating income"], vals["Revenue"], 100)
            vals["Net margin (%)"] = ratio(vals["Net income"], vals["Revenue"], 100)
            vals["Free cash flow"] = subtract(vals["Operating cash flow"], vals["Capital expenditure"])
            vals["Current ratio (x)"] = ratio(vals["Current assets"], vals["Current liabilities"])
            vals["Interest coverage (x)"] = ratio(vals["Operating income"], vals["Interest expense"])
            long_debt = [vals["Current long-term debt"], vals["Noncurrent long-term debt"]]
            vals["Long-term debt (current + noncurrent)"] = sum(long_debt) if all(x is not None for x in long_debt) else None
            debt = long_debt + [vals["Short-term borrowings"]]
            vals["Debt (three reported components)"] = sum(debt) if all(x is not None for x in debt) else None
            vals["Net debt (three reported components)"] = subtract(vals["Debt (three reported components)"], vals["Cash and equivalents"])
            vals["Debt / equity (x)"] = ratio(vals["Debt (three reported components)"], vals["Equity"])
            rows.append({"Period": label, **vals})

    if not rows:
        raise ValueError("No unambiguous comparable revenue periods in eligible filings.")
    table = pd.DataFrame(rows).set_index("Period")
    for kind in ("Annual", "Quarterly"):
        curr, prev = f"{kind} / Latest", f"{kind} / Prior year"
        if curr in table.index and prev in table.index:
            for metric in ("Revenue", "Net income"):
                a, b = table.loc[curr, metric], table.loc[prev, metric]
                if pd.notna(a) and pd.notna(b) and b > 0:
                    table.loc[curr, metric + " growth (%)"] = (a / b - 1) * 100
    return {"name": data.get("entityName", str(cik)), "cik": cik, "cutoff": cutoff, "sic": data.get("sic"),
            "table": table, "sources": pd.DataFrame(sources), "periods": periods,
            "registrant_note": data.get("registrant_note"), "registrant_source": data.get("registrant_source")}
