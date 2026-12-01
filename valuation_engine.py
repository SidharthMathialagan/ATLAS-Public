"""ATLAS | point-in-time four-quarter EPS and valuation (v0.9).

Pulls SEC companyfacts first. For a missing fiscal Q4 standalone EPS,
optionally searches the SEC's 8-K Exhibit 99.1 for a clearly-labelled GAAP
quarterly EPS, with a filing-date cutoff and a source URL. Unsupported or
ambiguous releases are rejected rather than approximating EPS from FY - YTD.
"""
from datetime import date, timedelta
from functools import lru_cache
from html.parser import HTMLParser
from pathlib import Path
import math
import re

import pandas as pd
import requests

# Retained compatibility with the already-verified NVIDIA pilot value.
Q4_PILOT = {
    "CIK": 1045810, "Start": "2025-10-27", "End": "2026-01-25",
    "Filed": "2026-02-25", "Value": 1.76, "Form": "Company earnings release",
    "Filing URL": "https://investor.nvidia.com/news/press-release-details/2026/"
                  "NVIDIA-Announces-Financial-Results-for-Fourth-Quarter-and-Fiscal-2026/default.aspx",
}

SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK{cik:010d}.json"
_ARCHIVE = "https://www.sec.gov/Archives/edgar/data/{cik}/{accession}/"
_SAFE_FILE = re.compile(r"^[A-Za-z0-9._-]+\.html?$", flags=re.I)


def _sec_json(url, email):
    from financial_engine import get_json
    return get_json(url, email)


def _sec_text(url, email):
    response = requests.get(url, headers={
        "User-Agent": f"ATLAS Student Research {email}",
        "Accept-Encoding": "gzip, deflate",
    }, timeout=25)
    response.raise_for_status()
    return response.text


class _HtmlToLines(HTMLParser):
    """Extract text with table-cell and table-row boundaries preserved."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tokens = []
        self.in_hidden = 0
        self.cell_depth = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.in_hidden += 1
        elif tag in ("td", "th"):
            self.cell_depth += 1
            self.tokens.append(" | ")
        elif tag in ("tr", "h1", "h2", "h3", "br") or (tag in ("p", "div") and not self.cell_depth):
            self.tokens.append("\n")

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self.in_hidden = max(self.in_hidden - 1, 0)
        elif tag in ("td", "th"):
            self.cell_depth = max(0, self.cell_depth - 1)
        elif tag in ("tr", "h1", "h2", "h3") or (tag in ("p", "div") and not self.cell_depth):
            self.tokens.append("\n")

    def handle_data(self, text):
        if not self.in_hidden:
            self.tokens.append(" " + text + " ")


def _extract_gaap_q4_eps(html, fiscal_year):
    """Conservatively parse a GAAP fourth-quarter disclosure.

    Explicit GAAP quarterly table preferred. Narrative accepted only when
    it agrees with the table and precedes any non-GAAP qualification.
    Failure returns None; it is NOT a reason to estimate EPS by subtraction.
    """
    p = _HtmlToLines()
    p.feed(html)
    text = "".join(p.tokens).replace("\xa0", " ")
    text = re.sub(r"[ \t\r\f]+", " ", text)
    text = re.sub(r"\n[ \t]*\n+", "\n", text)
    if not re.search(rf"(?:fourth\s+quarter|Q4)[\s\S]{{0,100}}?{fiscal_year}\b", text, re.I):
        return None

    heading = re.search(r"(?<!Non-)\bGAAP\s+Quarterly\s+Financial\s+Results\b", text, re.I)
    if not heading:
        return None  # refuse narrative-only and non-GAAP-only documents
    end = re.search(r"\bNon[- ]GAAP\s+Quarterly\s+Financial\s+Results\b", text[heading.end():], re.I)
    block = text[heading.end():heading.end() + end.start()] if end else text[heading.end():heading.end()+4500]
    if not re.search(rf"\bQ4\s*['’]?\s*{str(fiscal_year)[-2:]}\b|\bQ4\s*{fiscal_year}\b", block, re.I):
        return None
    row = re.search(r"(?:^|\n)\s*(?:\|\s*)?Diluted\s+(?:earnings\s+)?(?:earnings\s+per\s+share|per\s+share|EPS)\b([^\n]{0,200})", block, re.I)
    if row is None:
        # Most releases call the row 'Diluted earnings per share'.
        row = re.search(r"(?:^|\n)\s*(?:\|\s*)?Diluted\s+earnings\s+per\s+share\b([^\n]{0,200})", block, re.I)
    if row is None:
        return None
    # Require a decimal EPS value, not a year or a net-income dollar amount.
    values = re.findall(r"(?<![A-Za-z0-9])\(?\s*\$?\s*(-?\d{1,4}\.\d{1,3})\s*\)?", row.group(1))
    if not values:
        return None
    eps = float(values[0])
    if not math.isfinite(eps):
        return None
    return eps


def _exhibit_url(cik, accession, email):
    base = _ARCHIVE.format(cik=cik, accession=accession.replace("-", ""))
    try:
        index = _sec_json(base + "index.json", email)
        items = index.get("directory", {}).get("item", [])
        # 'type' may not be exposed in all SEC directory responses.
        preferred = [item["name"] for item in items
                     if "EX-99.1" in (item.get("type") or "").upper()
                     and _SAFE_FILE.fullmatch(item.get("name", ""))]
        if preferred:
            return base + preferred[0]
    except (requests.RequestException, ValueError, KeyError, TypeError):
        pass
    try:
        # Filing index display has explicit EX-99.1 type in its document rows.
        index_html = _sec_text(base + accession + "-index.html", email)
        for row in re.findall(r"<tr\b[^>]*>[\s\S]*?</tr>", index_html, re.I):
            if not re.search(r"EX[- ]99\.1", row, re.I):
                continue
            for candidate in re.findall(r'href=["\']([^"\']+)["\']', row, re.I):
                name = candidate.rsplit("/", 1)[-1]
                if _SAFE_FILE.fullmatch(name):
                    return base + name
    except (requests.RequestException, ValueError):
        pass
    return None


@lru_cache(maxsize=128)
def _fetch_fourth_quarter_eps(cik, q4_end, cutoff, email):
    """Try recent, relevant 8-K EX-99.1 releases; otherwise return None."""
    if not email:
        return None
    try:
        submissions = _sec_json(SUBMISSIONS_URL.format(cik=cik), email)
    except (requests.RequestException, ValueError, KeyError):
        return None
    recent = submissions.get("filings", {}).get("recent", {})
    needed = ("form", "filingDate", "accessionNumber")
    n = min((len(recent.get(k, [])) for k in needed), default=0)
    candidates = []
    for i in range(n):
        form, filed, accn = (recent[k][i] for k in needed)
        if form not in ("8-K", "8-K/A"):
            continue
        try:
            filing_day = date.fromisoformat(filed)
        except ValueError:
            continue
        if not (q4_end <= filing_day <= min(q4_end + timedelta(days=120), cutoff)):
            continue
        items = recent.get("items", [])
        if len(items) > i and items[i] and "2.02" not in str(items[i]):
            continue
        candidates.append((filing_day, accn))
    # Earliest eligible release usually corresponds to the actual Q4 results.
    for filing_day, accn in sorted(candidates):
        url = _exhibit_url(cik, accn, email)
        if url is None:
            continue
        try:
            html = _sec_text(url, email)
        except (requests.RequestException, ValueError):
            continue
        eps = _extract_gaap_q4_eps(html, q4_end.year)
        if eps is not None:
            return {"Start": None, "End": q4_end, "Filed": filing_day,
                    "EPS": eps, "Form": "8-K EX-99.1 (unaudited)",
                    "Source": "SEC 8-K GAAP quarterly table", "URL": url, "Priority": 0}
    return None


def eps_snapshot(data, cutoff, supplement_path, email=None):
    """Latest four contiguous GAAP diluted EPS quarters available at cutoff.

    10-Q/10-K facts are preferred. A missing fourth quarter may come from
    8-K EX-99.1; otherwise return a transparent unavailable status.
    """
    cutoff = pd.Timestamp(cutoff).date()
    cik = int(data["cik"])
    candidates = []

    def add(start, end, filed, value, form, url, source, priority):
        try:
            start, end, filed = (pd.Timestamp(x).date() for x in (start, end, filed))
            value = float(value)
        except (ValueError, TypeError, OverflowError):
            return
        if not (math.isfinite(value) and 70 <= (end - start).days <= 112
                and end <= filed <= cutoff):
            return
        candidates.append({"Start": start, "End": end, "Filed": filed, "EPS": value,
                           "Form": form, "Source": source, "URL": url, "Priority": priority})

    gaap = data.get("facts", {}).get("us-gaap", {})
    for r in gaap.get("EarningsPerShareDiluted", {}).get("units", {}).get("USD/shares", []):
        if r.get("form") not in ("10-Q", "10-K", "10-Q/A", "10-K/A") or not r.get("start") or not r.get("accn"):
            continue
        url = (f"https://www.sec.gov/Archives/edgar/data/{cik}/"
               f"{r['accn'].replace('-', '')}/{r['accn']}-index.html")
        add(r.get("start"), r.get("end"), r.get("filed"), r.get("val"), r["form"], url, "SEC XBRL", 2)

    path = Path(supplement_path)
    if path.exists():
        supplements = pd.read_csv(path, dtype={"Start": str, "End": str, "Filed": str})
        required = {"CIK", "Metric", "Unit", "Start", "End", "Filed", "Value", "Form", "Filing URL"}
        if required.issubset(supplements.columns):
            filtered = supplements[(pd.to_numeric(supplements.CIK, errors="coerce") == cik)
                                   & (supplements.Metric == "Diluted EPS")
                                   & (supplements.Unit == "USD/shares")]
            for _, r in filtered.iterrows():
                add(r.Start, r.End, r.Filed, r.Value, r.Form, r["Filing URL"], "Verified supplement", 1)

    if cik == Q4_PILOT["CIK"]:
        r = Q4_PILOT
        add(r["Start"], r["End"], r["Filed"], r["Value"], r["Form"], r["Filing URL"], "Curated release", 0)

    if not candidates:
        raise ValueError("No eligible standalone quarterly diluted EPS observations.")
    frame = pd.DataFrame(candidates)

    def choose_period(end):
        subset = frame[frame.End == end]
        if subset.empty:
            return None
        subset = subset[subset.Priority == subset.Priority.max()]
        subset = subset[subset.Filed == subset.Filed.max()]
        if len(subset[["Start", "EPS"]].drop_duplicates()) != 1:
            raise ValueError(f"Ambiguous diluted EPS facts for quarter ending {end}.")
        return subset.iloc[0].to_dict()

    most_recent_end = max(frame.End)
    selected = []
    needed_end = most_recent_end
    fiscal_year_ends = {
        date.fromisoformat(r["end"])
        for tag in ("RevenueFromContractWithCustomerExcludingAssessedTax", "Revenues", "SalesRevenueNet")
        for r in gaap.get(tag, {}).get("units", {}).get("USD", [])
        if r.get("form") in ("10-K", "10-K/A") and r.get("start")
        and r.get("filed") and r["filed"] <= cutoff.isoformat()
        and r.get("end") and 330 <= (date.fromisoformat(r["end"]) - date.fromisoformat(r["start"])).days <= 380
    }
    while len(selected) < 4:
        r = choose_period(needed_end)
        if r is None and needed_end in fiscal_year_ends:
            # This is the fiscal Q4 gap. Obtain *reported* GAAP quarterly EPS,
            # never annual EPS minus nine-month EPS.
            release = _fetch_fourth_quarter_eps(cik, needed_end, cutoff, email)
            if release is not None:
                next_start = selected[-1]["Start"] if selected else None
                if next_start is not None:
                    # Establish Q4's beginning from the preceding Q3 observation;
                    # never fabricate quarter boundaries using a fixed day count.
                    q3 = [x for x in candidates if x["End"] < needed_end and
                          (needed_end - x["End"]).days <= 115]
                    if q3:
                        release["Start"] = max(q3, key=lambda x: x["End"])["End"] + timedelta(days=1)
                    if (release["Start"] is None or
                            not 70 <= (release["End"] - release["Start"]).days <= 112):
                        release = None
                if release is not None:
                    r = release
        if r is None:
            raise ValueError(f"Quarterly EPS history is not contiguous: missing GAAP EPS for quarter ending {needed_end}. "
                             "SEC Exhibit 99.1 lookup was unavailable or not unambiguously parseable. "
                             "No trailing multiple calculated.")
        selected.append(r)
        needed_end = r["Start"] - timedelta(days=1)

    selected.reverse()
    quarters = pd.DataFrame(selected).drop(columns="Priority").reset_index(drop=True)
    start, end = quarters.Start.iloc[0], quarters.End.iloc[-1]
    if not (330 <= (end - start).days <= 380) or (cutoff - end).days > 150:
        raise ValueError("Four EPS quarters do not span an approximately one-year, recent period.")
    eps = float(quarters.EPS.sum())
    if eps <= 0:
        raise ValueError("Trailing EPS is non-positive; P/E decomposition is not meaningful.")
    return {"eps": eps, "quarters": quarters, "cutoff": str(cutoff), "start": start, "end": end}


def bridge(p0, p1, e0, e1):
    """Exact symmetric P/E attribution, splitting interaction equally."""
    p0, p1, e0, e1 = map(float, (p0, p1, e0, e1))
    if not all(math.isfinite(v) and v > 0 for v in (p0, p1, e0, e1)):
        raise ValueError("Prices and trailing EPS must be positive and finite.")
    m0, m1 = p0 / e0, p1 / e1
    earnings = (e1 - e0) * (m0 + m1) / 2
    multiple = (m1 - m0) * (e0 + e1) / 2
    return {
        "price_before": p0, "price_after": p1, "eps_before": e0, "eps_after": e1,
        "pe_before": m0, "pe_after": m1, "eps_change_pct": (e1 / e0 - 1) * 100,
        "multiple_change_pct": (m1 / m0 - 1) * 100,
        "price_change_pct": (p1 / p0 - 1) * 100,
        "earnings_effect_pp": earnings / p0 * 100,
        "multiple_effect_pp": multiple / p0 * 100,
        "earnings_effect_usd": earnings, "multiple_effect_usd": multiple,
    }
