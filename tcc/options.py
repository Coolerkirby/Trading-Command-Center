"""Options positioning: gamma exposure, walls, the flip level, implied volatility.

Gamma exposure (GEX) here uses the common convention that dealers are long calls and short
puts, so call gamma counts as positive and put gamma as negative. It is an estimate built
from open interest, which Yahoo updates once a day and sometimes reports as zero.
"""
from __future__ import annotations

import math

import pandas as pd

SECONDS_PER_YEAR = 365 * 24 * 3600


def _r(value, digits=2):
    if value is None or (isinstance(value, float) and (math.isnan(value) or math.isinf(value))):
        return None
    return round(float(value), digits)


def bs_gamma(spot, strike, years, vol, rate=0.04):
    """Black-Scholes gamma of one option (same for calls and puts)."""
    if spot <= 0 or strike <= 0 or years <= 0 or vol <= 0:
        return 0.0
    root = vol * math.sqrt(years)
    d1 = (math.log(spot / strike) + (rate + 0.5 * vol * vol) * years) / root
    return math.exp(-0.5 * d1 * d1) / math.sqrt(2 * math.pi) / (spot * root)


def years_to_expiry(expiry, now):
    """Calendar time from `now` to 4:00 pm New York on the expiry date, floored at one hour."""
    close = pd.Timestamp(expiry + " 16:00", tz="America/New_York")
    seconds = (close - now.tz_convert("America/New_York")).total_seconds()
    return max(seconds, 3600.0) / SECONDS_PER_YEAR


def _usable(frame, spot, window_pct):
    """Contracts near the money with a believable implied volatility."""
    lo, hi = spot * (1 - window_pct / 100), spot * (1 + window_pct / 100)
    keep = frame[(frame["strike"] >= lo) & (frame["strike"] <= hi)]
    return keep[(keep["impliedVolatility"] > 0.01) & (keep["impliedVolatility"] < 5.0)]


def _mid(row):
    if row["bid"] > 0 and row["ask"] > 0:
        return (row["bid"] + row["ask"]) / 2
    return row["lastPrice"]


def _atm(chain, spot):
    """At-the-money implied volatility and straddle price for one expiry."""
    calls, puts = chain["calls"], chain["puts"]
    shared = sorted(set(calls["strike"]) & set(puts["strike"]))
    if not shared:
        return None
    strike = min(shared, key=lambda k: abs(k - spot))
    call = calls[calls["strike"] == strike].iloc[0]
    put = puts[puts["strike"] == strike].iloc[0]
    vols = [v for v in (call["impliedVolatility"], put["impliedVolatility"]) if 0.01 < v < 5.0]
    return {"strike": float(strike), "iv": sum(vols) / len(vols) if vols else None,
            "straddle": float(_mid(call) + _mid(put))}


def near_quotes(chain, spot, each_side=4):
    """Bid, ask and mid for the strikes nearest the price, calls and puts side by side."""
    calls, puts = chain["calls"].set_index("strike"), chain["puts"].set_index("strike")
    shared = sorted(set(calls.index) & set(puts.index), key=lambda k: abs(k - spot))[:each_side * 2 + 1]
    rows = []
    for strike in sorted(shared):
        call, put = calls.loc[strike], puts.loc[strike]
        rows.append({"strike": float(strike),
                     "call_bid": _r(float(call["bid"])), "call_ask": _r(float(call["ask"])), "call_mid": _r(float(_mid(call))),
                     "put_bid": _r(float(put["bid"])), "put_ask": _r(float(put["ask"])), "put_mid": _r(float(_mid(put)))})
    return rows


def total_gex(positions, spot, rate):
    """Net dollar gamma per 1% move at a hypothetical spot."""
    total = 0.0
    for sign, strike, years, vol, oi in positions:
        total += sign * bs_gamma(spot, strike, years, vol, rate) * oi * 100 * spot * spot * 0.01
    return total


def find_flip(positions, spot, window_pct, rate, steps=80):
    """The price nearest to spot where net gamma changes sign, or None if it never does."""
    lo, hi = spot * (1 - window_pct / 100), spot * (1 + window_pct / 100)
    grid = [lo + (hi - lo) * i / steps for i in range(steps + 1)]
    values = [total_gex(positions, s, rate) for s in grid]
    crossings = []
    for (s0, v0), (s1, v1) in zip(zip(grid, values), zip(grid[1:], values[1:])):
        if v0 == 0:
            crossings.append(s0)
        elif v0 * v1 < 0:
            crossings.append(s0 + (s1 - s0) * (-v0) / (v1 - v0))
    return min(crossings, key=lambda s: abs(s - spot)) if crossings else None


def build(chains, spot, now, window_pct=10, rate=0.04, max_rows=41):
    """The options half of the snapshot. Returns {"available": False, ...} without chains."""
    if not chains:
        return {"available": False, "reason": "No listed options were returned for this ticker."}

    positions, by_strike, term = [], {}, []
    quotes = [{"expiry": chain["expiry"], "strikes": near_quotes(chain, spot)} for chain in chains]
    call_oi = put_oi = call_volume = put_volume = 0.0
    for chain in chains:
        years = years_to_expiry(chain["expiry"], now)
        for sign, key in ((1, "calls"), (-1, "puts")):
            frame = _usable(chain[key], spot, window_pct)
            for row in frame.itertuples():
                oi = float(row.openInterest)
                if oi <= 0:
                    continue
                positions.append((sign, float(row.strike), years, float(row.impliedVolatility), oi))
                gex = sign * bs_gamma(spot, row.strike, years, row.impliedVolatility, rate) * oi * 100 * spot * spot * 0.01
                slot = by_strike.setdefault(float(row.strike), {"call": 0.0, "put": 0.0})
                slot["call" if sign > 0 else "put"] += gex
            if sign > 0:
                call_oi += float(frame["openInterest"].sum()); call_volume += float(frame["volume"].sum())
            else:
                put_oi += float(frame["openInterest"].sum()); put_volume += float(frame["volume"].sum())
        atm = _atm(chain, spot)
        if atm and atm["iv"]:
            term.append({"expiry": chain["expiry"], "days": _r(years * 365, 1), "atm_iv": _r(atm["iv"] * 100, 1),
                         "atm_strike": atm["strike"], "straddle": _r(atm["straddle"]),
                         "expected_move": _r(atm["straddle"]), "expected_move_pct": _r(atm["straddle"] / spot * 100, 2)})

    if not positions:
        return {"available": False, "reason": "The option chain has no usable open interest near the price.", "term": term, "quotes": quotes}

    strikes = sorted(by_strike)
    net = total_gex(positions, spot, rate)
    call_wall = max(strikes, key=lambda k: by_strike[k]["call"])
    put_wall = min(strikes, key=lambda k: by_strike[k]["put"])
    flip = find_flip(positions, spot, window_pct, rate)

    nearest = sorted(strikes, key=lambda k: abs(k - spot))[:max_rows]
    rows = [{"strike": k, "call": _r(by_strike[k]["call"], 0), "put": _r(by_strike[k]["put"], 0)} for k in sorted(nearest)]

    return {
        "available": True,
        "expiries_used": [c["expiry"] for c in chains],
        "net_gex": _r(net, 0),
        "regime": "positive" if net >= 0 else "negative",
        "call_wall": call_wall, "put_wall": put_wall, "flip": _r(flip),
        "put_call_oi": _r(put_oi / call_oi, 2) if call_oi else None,
        "put_call_volume": _r(put_volume / call_volume, 2) if call_volume else None,
        "open_interest": _r(call_oi + put_oi, 0),
        "by_strike": rows,
        "term": term,
        "quotes": quotes,
    }
