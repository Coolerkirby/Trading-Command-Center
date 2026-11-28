"""Price levels: the opening range, trend, volatility and opening-range breakout history."""
from __future__ import annotations

import math

import pandas as pd

BAR_MINUTES = 5


def _r(value, digits=2):
    if value is None or (isinstance(value, float) and (math.isnan(value) or math.isinf(value))):
        return None
    return round(float(value), digits)


def _hm(stamp, tz=None):
    """A bar time as HH:MM in the display timezone."""
    return (stamp.tz_convert(tz) if tz and stamp.tzinfo else stamp).strftime("%H:%M")


def sessions(frame):
    """Split an intraday frame into {date: frame}, oldest first."""
    if frame is None or frame.empty:
        return {}
    return {day: part for day, part in frame.groupby(frame.index.date)}


def opening_range(day_bars, minutes, tz=None):
    """High and low of the first `minutes` of a session's 5-minute bars."""
    count = minutes // BAR_MINUTES
    first = day_bars.iloc[:count]
    if first.empty:
        return None
    high, low = float(first["High"].max()), float(first["Low"].min())
    return {
        "high": _r(high), "low": _r(low), "mid": _r((high + low) / 2), "width": _r(high - low),
        "complete": len(day_bars) > count or len(first) == count and _session_over(day_bars),
        "minutes": minutes,
        "ends": _hm(first.index[0] + pd.Timedelta(minutes=minutes), tz),
    }


def _session_over(day_bars):
    return day_bars.index[-1].date() < pd.Timestamp.now(tz=day_bars.index.tz).date()


def walk_breakout(day_bars, minutes, tz=None):
    """Follow one session after its opening range.

    A breakout needs a completed 5-minute bar to CLOSE outside the range. From there the
    target is one range-width beyond the broken side and the stop is the middle of the range.
    The stop is checked before the target inside a bar, so results lean conservative.
    Returns None when the session is too short to judge.
    """
    count = minutes // BAR_MINUTES
    if len(day_bars) <= count:
        return None
    rng = opening_range(day_bars, minutes)
    high, low, mid, width = rng["high"], rng["low"], rng["mid"], rng["width"]
    if not width:
        return None
    rest = day_bars.iloc[count:]
    out = {"direction": None, "status": "waiting", "trigger_time": None, "exit_time": None,
           "entry": None, "exit": None, "points": None}
    for i, (stamp, bar) in enumerate(rest.iterrows()):
        close = float(bar["Close"])
        if close > high or close < low:
            up = close > high
            target = high + width if up else low - width
            out.update(direction="up" if up else "down", status="open", entry=_r(close),
                       trigger_time=_hm(stamp + pd.Timedelta(minutes=BAR_MINUTES), tz))
            for stamp2, bar2 in rest.iloc[i + 1:].iterrows():
                hit_stop = bar2["Low"] <= mid if up else bar2["High"] >= mid
                hit_target = bar2["High"] >= target if up else bar2["Low"] <= target
                if hit_stop or hit_target:
                    level = mid if hit_stop else target
                    out.update(status="stop" if hit_stop else "target", exit=_r(level),
                               exit_time=_hm(stamp2 + pd.Timedelta(minutes=BAR_MINUTES), tz))
                    break
            if out["status"] == "open":
                out["exit"] = _r(float(rest["Close"].iloc[-1]))
            sign = 1 if up else -1
            out["points"] = _r(sign * (out["exit"] - out["entry"]))
            return out
    return out


def breakout_history(m5, minutes, skip_last=True):
    """Opening-range breakout results over every full session in the 5-minute history."""
    days = list(sessions(m5).items())
    if skip_last:
        days = days[:-1]
    count = minutes // BAR_MINUTES
    rows = []
    for day, bars in days:
        if len(bars) < count + 12:          # skip stubs (data gaps, very short sessions)
            continue
        result = walk_breakout(bars, minutes)
        if result is None:
            continue
        rng = opening_range(bars, minutes)
        rows.append({"day": str(day), "width_pct": rng["width"] / float(bars["Open"].iloc[0]) * 100, **result})

    def side(direction):
        picked = [r for r in rows if r["direction"] == direction]
        n = len(picked)
        if not n:
            return {"count": 0}
        return {
            "count": n,
            "target_rate": _r(sum(r["status"] == "target" for r in picked) / n * 100, 1),
            "stop_rate": _r(sum(r["status"] == "stop" for r in picked) / n * 100, 1),
            "held_to_close_rate": _r(sum(r["status"] == "open" for r in picked) / n * 100, 1),
            "avg_points": _r(sum(r["points"] for r in picked) / n),
        }

    total = len(rows)
    return {
        "sessions": total,
        "first_day": rows[0]["day"] if rows else None,
        "last_day": rows[-1]["day"] if rows else None,
        "up": side("up"), "down": side("down"),
        "no_breakout": sum(r["direction"] is None for r in rows),
        "avg_width_pct": _r(sum(r["width_pct"] for r in rows) / total, 2) if total else None,
    }


def trend(daily, spot):
    """Where the price sits against its 20, 50 and 200-day averages."""
    close = daily["Close"]
    sma = {n: (float(close.tail(n).mean()) if len(close) >= n else None) for n in (20, 50, 200)}
    s20, s50 = sma[20], sma[50]
    if s20 and s50 and spot > s20 > s50:
        regime = "uptrend"
    elif s20 and s50 and spot < s20 < s50:
        regime = "downtrend"
    else:
        regime = "mixed"
    return {"regime": regime, "sma20": _r(s20), "sma50": _r(s50), "sma200": _r(sma[200]),
            "vs_sma200_pct": _r((spot / sma[200] - 1) * 100, 1) if sma[200] else None}


def volatility(daily):
    """ATR and realized volatility from daily bars."""
    high, low, close = daily["High"], daily["Low"], daily["Close"]
    prev = close.shift(1)
    true_range = pd.concat([high - low, (high - prev).abs(), (low - prev).abs()], axis=1).max(axis=1)
    atr = float(true_range.tail(14).mean())
    returns = (close / prev).apply(math.log).dropna()
    hv = returns.rolling(20).std() * math.sqrt(252)
    hv_now = float(hv.iloc[-1]) if len(hv.dropna()) else None
    series = hv.dropna()
    rank = float((series < hv_now).mean() * 100) if hv_now is not None and len(series) > 60 else None
    return {"atr14": _r(atr), "atr14_pct": _r(atr / float(close.iloc[-1]) * 100, 2),
            "hv20": _r(hv_now * 100, 1) if hv_now else None, "hv20_percentile": _r(rank, 0)}


def vwap(day_m1):
    if day_m1 is None or day_m1.empty or float(day_m1["Volume"].sum()) <= 0:
        return None
    typical = (day_m1["High"] + day_m1["Low"] + day_m1["Close"]) / 3
    return _r(float((typical * day_m1["Volume"]).sum() / day_m1["Volume"].sum()))


def build(data, minutes, tz=None, now=None):
    """The price half of the snapshot. Times are shown in `tz` (default: the exchange's)."""
    daily, m1, m5 = data["daily"], data["m1"], data["m5"]
    m5_days, m1_days = sessions(m5), sessions(m1)
    session_day = max(m5_days) if m5_days else daily.index[-1].date()
    today5 = m5_days.get(session_day)
    today1 = m1_days.get(session_day)

    if today1 is not None and not today1.empty:
        spot = float(today1["Close"].iloc[-1])
    elif today5 is not None and not today5.empty:
        spot = float(today5["Close"].iloc[-1])
    else:
        spot = float(daily["Close"].iloc[-1])

    before = daily[daily.index.date < session_day]
    prior = before.iloc[-1] if len(before) else None
    day_open = float(today5["Open"].iloc[0]) if today5 is not None and not today5.empty else None

    out = {
        "session_date": str(session_day),
        "spot": _r(spot),
        "as_of": (today1 if today1 is not None and not today1.empty else today5).index[-1].isoformat() if today5 is not None else None,
        "open": _r(day_open),
        "day_high": _r(float(today5["High"].max())) if today5 is not None else None,
        "day_low": _r(float(today5["Low"].min())) if today5 is not None else None,
        "prior_close": _r(float(prior["Close"])) if prior is not None else None,
        "prior_high": _r(float(prior["High"])) if prior is not None else None,
        "prior_low": _r(float(prior["Low"])) if prior is not None else None,
        "vwap": vwap(today1),
        "trend": trend(before if len(before) > 20 else daily, spot),
        "volatility": volatility(before if len(before) > 20 else daily),
        "opening_range": opening_range(today5, minutes, tz) if today5 is not None else None,
        "today": walk_breakout(today5, minutes, tz) if today5 is not None else None,
        "breakout_history": breakout_history(m5, minutes),
        "earnings": data.get("earnings"),
    }
    if out["prior_close"] and day_open:
        out["gap_pct"] = _r((day_open / out["prior_close"] - 1) * 100, 2)
    if out["prior_close"]:
        out["change_pct"] = _r((spot / out["prior_close"] - 1) * 100, 2)
    last_bar = (today1 if today1 is not None and not today1.empty else today5)
    if last_bar is not None and not last_bar.empty:
        now = now or pd.Timestamp.now(tz=last_bar.index.tz)
        out["session_open"] = bool((now - last_bar.index[-1]) < pd.Timedelta(minutes=30))
    else:
        out["session_open"] = False
    out["intraday"] = [[_hm(stamp, tz), _r(float(price))] for stamp, price in today1["Close"].items()] if today1 is not None else []
    return out
