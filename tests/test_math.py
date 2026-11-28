"""Offline tests: the math and the page render, with no network."""
import math

import pandas as pd

from tcc import dashboard, levels, options, plan


def bars(prices, start="2026-03-02 09:30", tz="America/New_York"):
    """5-minute bars where each bar opens at the prior close; highs/lows hug the body."""
    index = pd.date_range(start, periods=len(prices), freq="5min", tz=tz)
    opens = [prices[0]] + prices[:-1]
    return pd.DataFrame({"Open": opens, "High": [max(o, c) for o, c in zip(opens, prices)],
                         "Low": [min(o, c) for o, c in zip(opens, prices)], "Close": prices, "Volume": 1000}, index=index)


def test_opening_range():
    day = bars([100, 101, 102, 101, 100, 99, 100, 100])
    rng = levels.opening_range(day, 30)
    assert (rng["high"], rng["low"], rng["mid"], rng["width"]) == (102, 99, 100.5, 3)
    assert rng["complete"]


def test_breakout_hits_target():
    day = bars([100, 101, 102, 101, 100, 99, 100, 103, 104, 105, 106])
    result = levels.walk_breakout(day, 30)
    assert result["direction"] == "up" and result["status"] == "target"
    assert result["entry"] == 103 and result["exit"] == 105 and result["points"] == 2


def test_breakout_stopped():
    day = bars([100, 101, 102, 101, 100, 99, 100, 98, 99, 101])
    result = levels.walk_breakout(day, 30)
    assert result["direction"] == "down" and result["status"] == "stop"
    assert result["exit"] == 100.5 and result["points"] == -2.5


def test_no_breakout():
    day = bars([100, 101, 102, 101, 100, 99, 100, 101, 100, 101])
    assert levels.walk_breakout(day, 30)["status"] == "waiting"


def test_gamma_peaks_at_the_money():
    atm = options.bs_gamma(100, 100, 30 / 365, 0.3)
    assert atm > options.bs_gamma(100, 120, 30 / 365, 0.3) > 0
    assert math.isclose(atm, 0.0462, abs_tol=0.001)


def test_flip_sits_between_put_and_call_strikes():
    positions = [(1, 105.0, 0.05, 0.3, 1000.0), (-1, 95.0, 0.05, 0.3, 1000.0)]
    flip = options.find_flip(positions, 100.0, 10, 0.04)
    assert 95 < flip < 105
    assert options.total_gex(positions, 104, 0.04) > 0 > options.total_gex(positions, 96, 0.04)


def _chain(expiry):
    strikes = [90.0, 95.0, 100.0, 105.0, 110.0]
    frame = pd.DataFrame({"strike": strikes, "bid": [1.0] * 5, "ask": [1.2] * 5, "lastPrice": [1.1] * 5,
                          "impliedVolatility": [0.3] * 5, "openInterest": [500.0] * 5, "volume": [50.0] * 5})
    return {"expiry": expiry, "calls": frame.copy(), "puts": frame.copy()}


def test_snapshot_renders_without_network():
    now = pd.Timestamp("2026-03-02 12:00", tz="America/New_York")
    day = bars([100, 101, 102, 101, 100, 99, 100, 103, 103.5, 104])
    daily = pd.DataFrame({"Open": 100.0, "High": 101.0, "Low": 99.0, "Close": [100 + i * 0.1 for i in range(260)], "Volume": 1e6},
                         index=pd.date_range(end="2026-02-27", periods=260, freq="B", tz="America/New_York"))
    data = {"daily": daily, "m1": day, "m5": day, "chains": [_chain("2026-03-06")], "earnings": None}
    lv = levels.build(data, 30, "America/Chicago", now)
    assert lv["opening_range"]["ends"] == "09:00"          # shown in the display timezone
    opt = options.build(data["chains"], lv["spot"], now)
    assert opt["available"] and opt["term"][0]["atm_strike"] == 105.0
    assert opt["quotes"][0]["expiry"] == "2026-03-06" and opt["quotes"][0]["strikes"][0]["call_mid"] == 1.1
    risk = {"premium_cap_per_trade": 300, "daily_stop": 300, "account_floor": 1000}
    pl = plan.build(lv, opt, data["chains"], risk, now)
    bull = pl["setups"][0]
    assert (bull["trigger"], bull["target"], bull["stop"]) == (102, 105, 100.5)
    assert bull["contract"]["strike"] == 105.0 and bull["contract"]["contracts_within_cap"] == 2
    snap = {"version": "test", "ticker": "TEST", "generated_at": now.isoformat(), "timezone": "America/Chicago",
            "data_source": "fixture", "risk": risk, "levels": lv, "options": opt, "plan": pl}
    page = dashboard.render(snap)
    assert "TEST" in page and "Bull setup" in page and "<svg" in page
    debate = {"session_date": lv["session_date"], "verdict": "bull", "confidence": 5, "judge": "<b>x</b>",
              "ideas": [{"label": "primary", "side": "bull", "structure": "Long 105 Call", "expiry": "2026-03-06",
                         "trigger": 102, "target": 105, "stop": 100.5, "conviction": 5, "thesis": "t", "premium": 1.1}]}
    page = dashboard.render(snap, debate=debate)
    assert "Verdict" in page and "&lt;b&gt;x&lt;/b&gt;" in page       # debate text is escaped
    assert "about $1.10" in page
