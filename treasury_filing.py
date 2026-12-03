"""Extract annual debt maturity candidates from SEC HTML for source review."""
from html.parser import HTMLParser
import re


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


def annual_maturity_candidates(html, first_year):
    """Return structural candidates. Review table scope, currency and units in the source."""
    tables = FilingTables()
    tables.feed(html)
    buckets = [str(year) for year in range(first_year, first_year + 5)] + ["thereafter"]
    candidates = []
    for index, rows in enumerate(tables.tables, 1):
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
    return candidates
