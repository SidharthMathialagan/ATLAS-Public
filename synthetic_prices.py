"""Generated market-session test data. No provider observations are used."""
import numpy as np
import pandas as pd
from market_sessions import us_schedule


def synthetic_prices(event, columns):
    event = pd.Timestamp(event)
    sessions = us_schedule(event.year).loc[
        event - pd.Timedelta(days=365):event + pd.Timedelta(days=14)
    ].index
    x = np.arange(len(sessions), dtype=float)
    returns = {}
    for i, name in enumerate(columns):
        daily = .002 * np.sin(x * .37 + i) + .003 * np.cos(x * .13)
        if i == 0:
            daily[sessions.get_loc(event)] -= .04
        returns[name] = 100 * (1 + daily).cumprod()
    return pd.DataFrame(returns, index=sessions)
