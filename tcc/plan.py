"""The day's setup: mechanical trigger, target and stop levels, plus a factor read.

Everything here is arithmetic on the opening range and the day's data. It describes levels;
it does not know your account, your goals or your tolerance for loss, and it is not advice.
"""
from __future__ import annotations

import math

import pandas as pd

from .options import _mid


def _r(value, digits=2):
    return None if value is None else round(float(value), digits)


def _example_contract(chains, side, trigger, now, cap):
    """The nearest unexpired expiry, first strike at or beyond the trigger."""
    ny = now.tz_convert("America/New_York")
    for chain in chains:
        expires = pd.Timestamp(chain["expiry"] + " 16:00", tz="America/New_York")
        if expires <= ny:
            continue
        frame = chain["calls" if side == "bull" else "puts"]
        picks = frame[frame["strike"] >= trigger] if side == "bull" else frame[frame["strike"] <= trigger]
        if picks.empty:
            continue
        row = picks.iloc[0] if side == "bull" else picks.iloc[-1]
        premium = float(_mid(row))
        if premium <= 0:
            continue
        return {
            "expiry": chain["expiry"], "strike": float(row["strike"]), "type": "call" if side == "bull" else "put",
            "premium": _r(premium), "cost_per_contract": _r(premium * 100),
            "contracts_within_cap": int(math.floor(cap / (premium * 100))) if cap else None,
            "bid": _r(float(row["bid"])), "ask": _r(float(row["ask"])),
        }
    return None


def _status(today, side, session_open=True):
    """Where this side stands in today's session."""
    direction = "up" if side == "bull" else "down"
    if not today:
        return {"state": "pending", "text": "Waiting for the opening range to finish."}
    if today["direction"] is None:
        if not session_open:
            return {"state": "no trade", "text": "No 5-minute close through the trigger this session."}
        return {"state": "waiting", "text": "No 5-minute close through the trigger yet."}
    if today["direction"] != direction:
        return {"state": "inactive", "text": "The range broke the other way first."}
    words = {"open": f"Triggered at {today['trigger_time']}; " + ("still open." if session_open else f"held to the close ({today['exit']})."),
             "target": f"Triggered at {today['trigger_time']}; target reached by {today['exit_time']}.",
             "stop": f"Triggered at {today['trigger_time']}; stopped by {today['exit_time']}."}
    state = "held to close" if today["status"] == "open" and not session_open else today["status"]
    return {"state": state, "text": words[today["status"]]}


def _factors(levels, opt):
    spot, rng, out = levels["spot"], levels.get("opening_range"), []

    regime = levels["trend"]["regime"]
    out.append({"name": "Trend", "lean": {"uptrend": 1, "downtrend": -1}.get(regime, 0),
                "why": f"{regime.capitalize()}: price vs the 20-day ({levels['trend']['sma20']}) and 50-day ({levels['trend']['sma50']}) averages."})

    if rng and rng["complete"]:
        lean = 1 if spot > rng["high"] else -1 if spot < rng["low"] else 0
        where = "above" if lean > 0 else "below" if lean < 0 else "inside"
        out.append({"name": "Opening range", "lean": lean, "why": f"Price is {where} the {rng['low']:,.2f} to {rng['high']:,.2f} range."})

    if levels.get("vwap"):
        lean = 1 if spot > levels["vwap"] else -1
        out.append({"name": "VWAP", "lean": lean, "why": f"Price is {'above' if lean > 0 else 'below'} the session's average traded price ({levels['vwap']})."})

    if opt.get("available") and opt.get("flip"):
        lean = 1 if spot > opt["flip"] else -1
        out.append({"name": "Gamma flip", "lean": lean,
                    "why": f"Price is {'above' if lean > 0 else 'below'} the estimated flip level ({opt['flip']}); net gamma is {opt['regime']}."})
    return out


def build(levels, opt, chains, risk, now):
    rng = levels.get("opening_range")
    factors = _factors(levels, opt)
    score = sum(f["lean"] for f in factors)
    read = {"score": score, "of": len(factors), "factors": factors,
            "lean": "bull" if score >= 2 else "bear" if score <= -2 else "neutral"}
    if not rng or not rng["width"]:
        return {"ready": False, "read": read, "setups": []}

    cap = risk.get("premium_cap_per_trade") or 0
    setups = []
    for side in ("bull", "bear"):
        up = side == "bull"
        trigger = rng["high"] if up else rng["low"]
        target = trigger + rng["width"] if up else trigger - rng["width"]
        setup = {
            "side": side, "trigger": _r(trigger), "trigger_direction": "above" if up else "below",
            "target": _r(target), "stop": rng["mid"],
            "reward_to_risk": _r(rng["width"] / abs(trigger - rng["mid"]), 1),
            "status": _status(levels.get("today") if rng["complete"] else None, side, levels.get("session_open", True)),
            "contract": _example_contract(chains, side, trigger, now, cap),
            "notes": [],
        }
        if opt.get("available"):
            wall = opt["call_wall"] if up else opt["put_wall"]
            between = trigger < wall < target if up else target < wall < trigger
            if between:
                setup["notes"].append(f"The {'call' if up else 'put'} wall at {wall:g} sits between the trigger and the target.")
        setups.append(setup)
    return {"ready": bool(rng["complete"]), "read": read, "setups": setups}
