"""Curated operating peers and synchronized adjusted-close comparisons."""
import pandas as pd

from market_sessions import check_event_prices, event_sessions


# Ordered by relevance to the group. These are current research groups,
# not historical index memberships or provider-generated recommendations.
PEER_GROUPS = (
    ("Chip designers and manufacturers", "SOXX", {
        "NVDA": "Accelerated computing and data-center chips",
        "AMD": "Data-center CPUs and accelerator chips",
        "AVGO": "Custom accelerators and data-center networking",
        "MRVL": "Custom silicon and data-center connectivity",
        "INTC": "Data-center processors and chip manufacturing",
        "QCOM": "Chip design with greater mobile exposure",
    }),
    ("Large US diversified banks", "XLF", {
        "JPM": "Consumer and commercial banking plus capital markets",
        "BAC": "Consumer and commercial banking plus capital markets",
        "C": "Global corporate banking and markets plus consumer banking",
        "WFC": "Consumer and commercial banking with US exposure",
        "USB": "US consumer and commercial banking plus payments",
    }),
    ("Large US general-merchandise retailers", "XRT", {
        "WMT": "Large-format retail with significant grocery sales",
        "COST": "Membership warehouses selling groceries and general merchandise",
        "TGT": "General merchandise and grocery retail",
        "BJ": "Membership warehouses selling groceries and general merchandise",
        "KR": "Grocery-led retail with a different store mix",
    }),
    ("Large US oil and gas producers", "XLE", {
        "XOM": "Oil and gas production, refining and chemicals",
        "CVX": "Oil and gas production and refining",
        "COP": "Oil and gas production with less downstream exposure",
        "OXY": "Oil and gas production plus chemicals",
        "EOG": "Oil and gas production with mainly upstream exposure",
    }),
)


def peer_group(ticker):
    for name, sector, members in PEER_GROUPS:
        if ticker in members:
            return name, sector, {symbol: reason for symbol, reason in members.items() if symbol != ticker}
    return None


class UnsupportedPeerListing(ValueError):
    """The candidate is outside the supported return universe."""


def compare_peers(ticker, benchmark, event_date, window, prices, fetch_close, *, selection=None, fetch_manual=None):
    """Build a comparison without changing the primary event study's dates."""
    if selection is None:
        group = peer_group(ticker)
        if group is None:
            return None
        name, sector, peers = group
        selection = {"group": name, "sector": (sector, f"Sector ETF reference for {name.lower()}"),
                     "peers": peers, "method": "Curated override"}
    name, peers = selection["group"], selection["peers"]
    sector, sector_reason = selection.get("sector") or (None, None)
    previous, sessions = event_sessions(event_date, window)
    end = sessions[-1]
    # The primary study has already verified these exact prices.
    main_returns = (prices.loc[end] / prices.loc[previous] - 1) * 100
    entries = [
        (ticker, "Selected stock", "Company under study"),
        (benchmark, "Market benchmark" if benchmark != sector else "Market and sector benchmark",
         "Benchmark used in the event study"),
        *((symbol, "Peer", reason) for symbol, reason in peers.items() if symbol != benchmark),
    ]
    if sector and sector != benchmark:
        entries.append((sector, "Sector benchmark", sector_reason))

    rows = []
    for symbol, role, reason in entries:
        value, status = None, "Available"
        if symbol in main_returns:
            value = float(main_returns[symbol])
        else:
            try:
                loader = fetch_manual if fetch_manual is not None and symbol in selection.get("manual", ()) else fetch_close
                series, retrieved_at = loader(symbol, previous.date(), (end + pd.Timedelta(days=1)).date())
            except UnsupportedPeerListing:
                status = "US-listed USD equity required for manual comparison"
            except Exception:
                status = "Price retrieval unavailable"
            else:
                try:
                    closes = check_event_prices(series.to_frame(), previous, sessions, retrieved_at)
                except ValueError:
                    status = "Usable closing prices unavailable"
                else:
                    value = float((closes.iloc[:, 0].loc[end] / closes.iloc[:, 0].loc[previous] - 1) * 100)
        rows.append({
            "Ticker": symbol, "Role": role, "Why selected": reason,
            "Return (%)": value,
            "Stock minus comparison (pp)": float(main_returns[ticker]) - value
            if value is not None and symbol != ticker else None,
            "Status": status,
        })
    return {**selection, "group": name, "start": previous.date(), "end": end.date(),
            "window": window, "table": pd.DataFrame(rows)}


def peer_explanation(comparison):
    table = comparison["table"]
    peers = table.loc[table["Role"] == "Peer"]
    available = peers.dropna(subset=["Return (%)"])
    if available.empty:
        return f"ATLAS has no usable prices for the {len(peers)} selected peers. No peer spread is available."
    if len(available) < 3:
        comparisons = "; ".join(
            f"{row['Ticker']} returned {row['Return (%)']:+.2f}% "
            f"(stock minus peer {row['Stock minus comparison (pp)']:+.2f} pp)"
            for row in available.to_dict("records")
        )
        return (f"{comparisons}. These are individual comparisons. With {len(available)} usable peers, "
                "the evidence is too narrow for a group readout.")
    value = table.iloc[0]["Return (%)"]
    higher = int((available["Return (%)"].round(2) > round(value, 2)).sum())
    lower = int((available["Return (%)"].round(2) < round(value, 2)).sum())
    tied = len(available) - higher - lower
    fell = int((available["Return (%)"].round(2) < 0).sum())
    rose = int((available["Return (%)"].round(2) > 0).sum())
    stock_move = "fell" if round(value, 2) < 0 else "rose" if round(value, 2) > 0 else "was roughly flat"
    ranked = f"{higher} did better and {lower} did worse than the stock"
    if tied:
        ranked += f", with {tied} roughly even"
    leader = available.loc[available["Return (%)"].idxmax()]
    laggard = available.loc[available["Return (%)"].idxmin()]
    range_text = (f"Peer returns ranged from {laggard['Ticker']} at {laggard['Return (%)']:+.2f}% "
                  f"to {leader['Ticker']} at {leader['Return (%)']:+.2f}%. ")
    return (
        f"The selected stock {stock_move}. Of the {len(available)} peers with usable prices, "
        f"{fell} fell and {rose} rose. Over the same period, {ranked}. {range_text}"
        "This helps you see whether the move was shared across similar companies. The comparison alone leaves the cause open."
    )


def peer_markdown(comparison):
    lines = [
        f"**Peer group.** {comparison['group']}. Selection: {comparison.get('method', 'Curated override')}. "
        f"{comparison.get('note', '')} Membership reflects current research coverage.",
        f"**Dates.** Adjusted closing prices from {comparison['start']} through {comparison['end']}. "
        "Source: Yahoo Finance via yfinance.",
        "| Ticker | Role | Why selected | Return (%) | Stock minus comparison (pp) | Status |",
        "| --- | --- | --- | ---: | ---: | --- |",
    ]
    for row in comparison["table"].to_dict("records"):
        values = [f"{row[key]:+.2f}" if pd.notna(row[key]) else "—"
                  for key in ("Return (%)", "Stock minus comparison (pp)")]
        lines.append(f"| {row['Ticker']} | {row['Role']} | {row['Why selected']} | "
                     f"{values[0]} | {values[1]} | {row['Status']} |")
    lines.extend(["", "**Interpretation:** " + peer_explanation(comparison)])
    if comparison.get("context"):
        lines += ["", "### Other operating comparisons", *(
            f"- {name}. {detail}" for name, detail in comparison["context"].items())]
    if comparison.get("links"):
        lines += ["", "### Peer selection sources", *(
            f"- [{name}]({url})" for name, url in comparison["links"].items())]
    return "\n".join(lines)
