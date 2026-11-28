"""Load and validate config.yaml."""
from __future__ import annotations

import copy
import os

import yaml

DEFAULTS = {
    "ticker": "SPY",
    "timezone": "America/New_York",      # only changes how times are displayed
    "opening_range_minutes": 30,          # 5 to 120, in steps of 5
    "risk": {
        "premium_cap_per_trade": 300,     # most premium one idea may hold, in dollars
        "daily_stop": 300,                # stop trading for the day at this realized loss
        "account_floor": 1000,            # below this account value, no new trades
    },
    "options": {
        "max_expiries": 6,                # how many expiries to read
        "strike_window_pct": 10,          # strikes within this % of the price are used
        "risk_free_rate": 0.04,
    },
    "pro_url": "https://whop.com/command-center-trades/trading-command-center-pro",  # link shown where the debate would appear; set to "" to hide it
}


class ConfigError(ValueError):
    pass


def _merge(base, extra):
    for key, value in (extra or {}).items():
        if isinstance(value, dict) and isinstance(base.get(key), dict):
            _merge(base[key], value)
        else:
            base[key] = value
    return base


def load(path="config.yaml", ticker=None):
    cfg = copy.deepcopy(DEFAULTS)
    if path and os.path.exists(path):
        with open(path) as fh:
            _merge(cfg, yaml.safe_load(fh) or {})
    if ticker:
        cfg["ticker"] = ticker
    cfg["ticker"] = str(cfg["ticker"]).strip().upper()
    if not cfg["ticker"]:
        raise ConfigError("Set a ticker in config.yaml or pass --ticker.")
    minutes = cfg["opening_range_minutes"]
    if not isinstance(minutes, int) or minutes < 5 or minutes > 120 or minutes % 5:
        raise ConfigError("opening_range_minutes must be 5 to 120, in steps of 5.")
    for key in ("premium_cap_per_trade", "daily_stop", "account_floor"):
        if not isinstance(cfg["risk"].get(key), (int, float)) or cfg["risk"][key] < 0:
            raise ConfigError(f"risk.{key} must be a number of dollars, 0 or more.")
    return cfg
