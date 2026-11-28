"""Market data from Yahoo Finance through yfinance.

Free and needs no account. Quotes are delayed about 15 minutes and option open interest
updates once a day, so treat everything here as a planning view, not a live feed.
"""
from __future__ import annotations

import logging

import pandas as pd
import yfinance as yf

logging.getLogger("yfinance").setLevel(logging.CRITICAL)

CHAIN_COLUMNS = ["strike", "bid", "ask", "lastPrice", "impliedVolatility", "openInterest", "volume"]


class DataError(RuntimeError):
    pass


def _clean_chain(frame):
    frame = frame[CHAIN_COLUMNS].copy()
    for column in CHAIN_COLUMNS:
        frame[column] = pd.to_numeric(frame[column], errors="coerce").fillna(0.0)
    return frame.sort_values("strike").reset_index(drop=True)


def fetch(ticker, max_expiries=6):
    """Everything one run needs, as pandas frames keyed by name."""
    tk = yf.Ticker(ticker)
    daily = tk.history(period="1y", interval="1d", auto_adjust=False)
    if daily is None or daily.empty:
        raise DataError(f"No price data for {ticker!r}. Check the symbol.")
    m1 = tk.history(period="5d", interval="1m", prepost=False)
    m5 = tk.history(period="60d", interval="5m", prepost=False)

    chains = []
    try:
        expiries = list(tk.options or [])[:max_expiries]
    except Exception:
        expiries = []
    for expiry in expiries:
        try:
            chain = tk.option_chain(expiry)
            chains.append({"expiry": expiry, "calls": _clean_chain(chain.calls), "puts": _clean_chain(chain.puts)})
        except Exception:
            continue

    earnings = None
    try:
        today = pd.Timestamp.now().date()
        upcoming = [d for d in ((tk.calendar or {}).get("Earnings Date") or []) if d >= today]
        if upcoming:
            earnings = str(min(upcoming))
    except Exception:
        pass

    return {"ticker": ticker, "daily": daily, "m1": m1, "m5": m5, "chains": chains, "earnings": earnings}
