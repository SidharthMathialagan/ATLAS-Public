"""Extract annual debt maturity candidates from SEC HTML for source review."""
from html.parser import HTMLParser
import re

from treasury_debt import extract_note


class FilingTables(HTMLParser):
    """Collect cell text, including inline XBRL values, from top-level tables."""

    def __init__(self):
        super().__init__()
        self.depth = 0
        self.tables = []
        self.rows = []
        self.row = None
        self.cell = None

    def handle_starttag(self, tag, attrs):
        if tag == "table":
            self.depth += 1
        if self.depth != 1:
            return
        if tag == "tr":
            self.row = []
        elif tag in ("td", "th"):
            self.cell = []

    def handle_data(self, data):
        if self.depth == 1 and self.cell is not None:
            self.cell.append(data)

    def handle_endtag(self, tag):
        if self.depth == 1:
            if tag in ("th", "td") and self.row is not None and self.cell is not None:
                value = " ".join("".join(self.cell).split())
                if value and value != "$":
                    self.row.append(value)
                self.cell = None
            elif tag == "tr" and self.row is not None:
                if self.row:
                    self.rows.append(self.row)
                self.row = None
            elif tag == "table":
                self.tables.append(self.rows)
                self.rows = []
                self.row = self.cell = None
        if tag == "table" and self.depth:
            self.depth -= 1


def filing_tables(html):
    parser = FilingTables()
    parser.feed(html)
    return parser.tables


def annual_maturity_candidates(html, first_year):
    """Return structural candidates. Review table scope, currency and units in the source."""
    buckets = [str(year) for year in range(first_year, first_year + 5)] + ["thereafter"]
    candidates = []
    for index, rows in enumerate(filing_tables(html), 1):
        values = {}
        ambiguous = False
        for row in rows:
            label = row[0].lower().removeprefix("fiscal ")
            if label not in buckets:
                continue
            numbers = [cell.replace(",", "").strip(" $") for cell in row[1:]]
            amounts = [int(value) for value in numbers if re.fullmatch(r"\d+", value)]
            if len(amounts) != 1 or label in values:
                ambiguous = True
                break
            values[label] = amounts[0]
        if not ambiguous and list(values) == buckets:
            candidates.append({"Filing table": index, **values, "Candidate total": sum(values.values())})
            continue
        # A horizontal presentation needs an explicit principal label.
        # Exclude broad debt-payment rows, which can include interest.
        for header in rows[:5]:
            labels = [cell.lower().removeprefix("fiscal ") for cell in header]
            if labels.count(buckets[0]) != 1:
                continue
            first = labels.index(buckets[0])
            if labels[first:first + len(buckets)] != buckets:
                continue
            for row in rows:
                if row[0].lower() not in ("principal", "debt principal", "principal repayments", "debt maturities"):
                    continue
                amounts = [value.replace(",", "").strip(" $") for value in row[first:first + len(buckets)]]
                if len(amounts) == len(buckets) and all(value.isdecimal() for value in amounts):
                    values = dict(zip(buckets, map(int, amounts), strict=True))
                    candidates.append({"Filing table": index, **values, "Candidate total": sum(values.values())})
            break
    return candidates


ISSUANCE = re.compile(r"(?P<entity>.+?) (?P<coupon>\d+(?:\.\d+)?%|floating rate) "
                      r"(?P<type>.*?)notes due (?P<year>\d{4})(?:\(\d+\))?", re.IGNORECASE)
CURRENCIES = {"€": "EUR", "£": "GBP", "A$": "AUD", "C$": "CAD", "$": None}


def financing_table_candidates(html, year):
    """Discover issuance transactions and reported debt table rows without promoting them to an outstanding ledger."""
    result = []
    for index, rows in enumerate(filing_tables(html), 1):
        if any("principal amount issued" in " ".join(row).lower() and
               "net proceeds" in " ".join(row).lower() for row in rows[:4]):
            for row in rows:
                event = ISSUANCE.fullmatch(row[0])
                if not event or len(row) not in (3, 4):
                    continue
                values = [cell.replace(",", "") for cell in row[-2:]]
                if not all(value.isdecimal() for value in values):
                    continue
                explicit_currency = CURRENCIES.get(row[1]) if len(row) == 4 else None
                coupon = event["coupon"]
                result.append({"Filing table": index, "Evidence type": "Issuance during period",
                               "Reported description": row[0], "Issuer label": event["entity"],
                               "Maturity year": int(event["year"]), "Coupon (%)": float(coupon[:-1]) if coupon.endswith("%") else None,
                               "Rate description": "Stated coupon; review reset terms" if coupon.endswith("%") else "Floating",
                               "Explicit principal currency": explicit_currency, "Issued principal (millions)": int(values[0]),
                               "Net proceeds (USDm)": int(values[1])})
            continue
        if not any(str(year) in row and str(year - 1) in row for row in rows[:4]):
            continue
        totals = [row for row in rows if row[0].lower() in ("total debt", "total long-term debt, including current maturities")]
        if not totals or not any(re.search("finance leases?|notes and debentures", row[0], re.I) for row in rows):
            continue
        for row in totals:
            if len(row) < 3:
                continue
            value = row[-2].replace(",", "").strip(" $")
            if value.isdecimal():
                result.append({"Filing table": index, "Evidence type": "Reported carrying control",
                               "Reported description": row[0], "Reporting year": year,
                               "Reported carrying control (millions)": int(value)})
    return result

def senior_note_ledger_candidates(html, reporting_date):
    """Separate current outstanding tranches from historical issuances and prior-year amounts."""
    reported_heading = f"{reporting_date:%B} {reporting_date.day},{reporting_date.year}".replace(" ", "").lower()
    candidates = []
    for index, rows in enumerate(filing_tables(html), 1):
        if not any("carryingamount" in "".join(row).replace(" ", "").lower() for row in rows[:4]):
            continue
        for header_index, header in enumerate(rows[:4]):
            labels = [value.replace(" ", "").lower() for value in header]
            if "principalamount" in labels and reported_heading in labels and any("millions" in x for x in labels):
                break
        else:
            continue
        principal_col, current_col = labels.index("principalamount"), labels.index(reported_heading)
        if principal_col < 1 or current_col != principal_col + 1:
            continue
        notes, totals = [], None
        for row in rows[header_index + 1:]:
            if row[0].lower() == "total senior notes":
                values = [cell.replace(",", "") for cell in row[1:3]]
                if len(values) == 2 and all(value.isdecimal() for value in values):
                    totals = tuple(map(int, values))
                break
            if len(row) != len(header):
                continue
            values = [row[col].replace(",", "") for col in (principal_col, current_col)]
            if not all(value.isdecimal() for value in values):
                continue
            note = extract_note(row[0], *map(int, values))
            if note:
                note.update({"Reporting date": reporting_date.isoformat(), "Filing table": index})
                notes.append(note)
        if totals and notes:
            recorded = tuple(sum(row[key] for row in notes) for key in ("Principal (USDm)", "Carrying value (USDm)"))
            candidates.append({"Filing table": index, "Notes": notes, "Reported totals": totals,
                               "Unexplained differences": tuple(a - b for a, b in zip(totals, recorded, strict=True))})
    return candidates


YEAR_NOTE = re.compile(r"(\d+(?:\.\d+)?)% Notes Due (\d{4})", re.IGNORECASE)


def note_term_table_candidates(html, as_of):
    """Find outstanding fixed-note term tables with a named current date and carrying controls."""
    heading = f"{as_of:%b} {as_of.day}, {as_of.year}"
    result = []
    for index, rows in enumerate(filing_tables(html), 1):
        if len(rows) < 3:
            continue
        header = rows[0]
        terms = " ".join(header).lower().replace(" ", "")
        if heading not in header or "expectedremainingterm" not in terms or "effectiveinterestrate" not in terms:
            continue
        if "millions" not in " ".join(rows[1]).lower():
            continue
        current_col = header.index(heading) + 1  # note-name column has an empty header
        if current_col != 3:
            continue
        notes = []
        for row in rows[2:]:
            match = YEAR_NOTE.fullmatch(row[0])
            if not match or len(row) != len(header) + 1:
                continue
            amount = row[current_col].replace(",", "")
            if not amount.isdecimal() or not re.fullmatch(r"\d+(?:\.\d+)?", row[1]):
                continue
            notes.append((int(match[2]), float(match[1]), float(row[1]), int(amount)))
        controls = {row[0].lower(): row[1].replace(",", "") for row in rows if len(row) == 3}
        carrying = controls.get("net carrying amount", "")
        costs = re.fullmatch(r"\((\d+)\)", controls.get("unamortized debt discount and issuance costs", ""))
        if notes and carrying.isdecimal() and costs:
            result.append({"Filing table": index, "Notes": notes, "Carrying amount (USDm)": int(carrying),
                           "Discount and issuance costs (USDm)": int(costs[1]),
                           "Unexplained carrying difference (USDm)": int(carrying) + int(costs[1])
                           - sum(face for _, _, _, face in notes)})
    return result
