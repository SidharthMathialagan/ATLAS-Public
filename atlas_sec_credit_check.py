"""Run an identified local SEC credit smoke test with no contact in output."""
import argparse
from datetime import date

import requests

from atlas_config import sec_contact
from credit_search import credit_record
from financial_engine import fetch_company

DEFAULT_TICKERS = ("WMT", "VZ", "CAT", "XOM", "UNP", "NVDA", "HD")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tickers", nargs="*", default=DEFAULT_TICKERS)
    parser.add_argument("--cutoff", type=date.fromisoformat, default=date.today())
    args = parser.parse_args()
    email = sec_contact()
    if not email:
        parser.exit(2, "SEC operator contact is not configured. See DEVELOPING.md.\n")
    failed = False
    for ticker in args.tickers:
        ticker = ticker.upper()
        try:
            data = fetch_company(ticker, email, fresh=True, cutoff=args.cutoff)
            financials, label, metrics, level = credit_record({**data, "ticker": ticker}, args.cutoff)
            period = financials["periods"][label]
            print(f"{ticker} · {financials['name']} · CIK {financials['cik']} · Level {level} · {label}")
            print(f"{period['start']} to {period['end']} · {period['form']} filed {period['filed']}")
            print("Retrieval:", ", ".join(f"{k}: {v}" for k, v in data["retrieval"].items()))
            available = metrics.loc[metrics["Value"].notna(), ["Metric", "Value", "Unit", "Evidence"]]
            print(available.to_string(index=False))
            print(financials["sources"]["Filing URL"].drop_duplicates().to_string(index=False, max_colwidth=None))
        except requests.HTTPError as exc:
            status = exc.response.status_code if exc.response is not None else None
            print(f"{ticker}: SEC HTTP {status}")
            failed = True
            if status in (403, 429):
                break
        except requests.RequestException:
            print(f"{ticker}: SEC network request failed")
            failed = True
        except ValueError as exc:
            print(f"{ticker}: {exc}")
            failed = True
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
