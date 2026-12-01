"""Session boundaries for US daily market studies."""
from functools import lru_cache

import exchange_calendars as xcals
import pandas as pd


# Yahoo's daily history does not expose a final-close flag. Require a
# post-close retrieval after a buffer and a usable daily row.
CLOSE_BUFFER = pd.Timedelta(minutes=30)


@lru_cache(maxsize=4)
def us_schedule(year):
    return xcals.get_calendar(
        "XNYS", start=f"{year - 1}-01-01", end=f"{year + 1}-12-31",
    ).schedule


def event_sessions(event_date, window):
    """Return the prior session and the exact event sessions on the US calendar."""
    if window not in (1, 3):
        raise ValueError("Choose a one- or three-session event window.")
    event_date = pd.Timestamp(event_date).normalize()
    sessions = us_schedule(event_date.year).index
    if event_date not in sessions:
        raise ValueError("The selected date is not a US exchange trading session.")
    first = sessions.get_loc(event_date)
    return sessions[first - 1], sessions[first:first + window]


def require_closed(sessions, now=None):
    now = pd.Timestamp.now(tz="UTC") if now is None else now
    close = us_schedule(sessions[0].year).at[sessions[-1], "close"]
    if now < close:
        raise ValueError("The final session in this window has not closed yet.")
    return close


def check_event_prices(prices, previous, sessions, retrieved_at=None, *, now=None):
    """Require all expected closes and reject a potentially cached partial bar."""
    close = require_closed(sessions, now)
    if retrieved_at is not None and retrieved_at < close + CLOSE_BUFFER:
        raise ValueError(
            "The closing-price update is pending. ATLAS uses prices fetched "
            "at least 30 minutes after the scheduled close."
        )
    required = sessions.insert(0, previous)
    closes = prices.reindex(required)
    usable = (closes.gt(0) & closes.lt(float("inf"))).all(axis=1)
    if not usable.all():
        missing = closes.index[~usable]
        dates = ", ".join(day.strftime("%Y-%m-%d") for day in missing)
        raise ValueError(f"Usable closing prices are unavailable for {dates}.")
    return pd.concat([prices.loc[prices.index < previous], closes])
