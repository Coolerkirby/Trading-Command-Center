"""Command line: fetch the data, build the snapshot, write the dashboard."""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import webbrowser

import pandas as pd

from . import __version__, config, data, levels, options, plan


def snapshot(cfg):
    """One full pass for the configured ticker. Returns a JSON-ready dict."""
    raw = data.fetch(cfg["ticker"], cfg["options"]["max_expiries"])
    now = pd.Timestamp.now(tz="America/New_York")
    lv = levels.build(raw, cfg["opening_range_minutes"], cfg["timezone"], now)
    opt = options.build(raw["chains"], lv["spot"], now, cfg["options"]["strike_window_pct"], cfg["options"]["risk_free_rate"])
    return {
        "version": __version__,
        "ticker": cfg["ticker"],
        "generated_at": now.isoformat(),
        "timezone": cfg["timezone"],
        "data_source": "Yahoo Finance (delayed about 15 minutes)",
        "risk": cfg["risk"],
        "levels": lv,
        "options": opt,
        "plan": plan.build(lv, opt, raw["chains"], cfg["risk"], now),
    }


def write(snap, cfg, out_root="out", refresh=None):
    from . import dashboard
    folder = os.path.join(out_root, snap["ticker"])
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, "snapshot.json"), "w") as fh:
        json.dump(snap, fh, indent=1)
    debate = None
    debate_path = os.path.join(folder, "debate.json")
    if os.path.exists(debate_path):
        try:
            with open(debate_path) as fh:
                debate = json.load(fh)
        except (OSError, ValueError):
            debate = None
    page = os.path.join(folder, "dashboard.html")
    with open(page, "w") as fh:
        fh.write(dashboard.render(snap, debate=debate, pro_url=cfg.get("pro_url") or "", refresh=refresh))
    return page


def main(argv=None):
    ap = argparse.ArgumentParser(prog="tcc", description="Build today's trading setup for one ticker.")
    ap.add_argument("ticker", nargs="?", help="symbol to use instead of the one in config.yaml")
    ap.add_argument("--config", default="config.yaml")
    ap.add_argument("--out", default="out", help="output folder (default: out)")
    ap.add_argument("--open", action="store_true", help="open the dashboard in your browser")
    ap.add_argument("--watch", type=int, metavar="SECONDS", help="rebuild on a loop; the page reloads itself")
    ap.add_argument("--render-only", action="store_true", help="redraw the dashboard from the saved snapshot (no download)")
    args = ap.parse_args(argv)

    try:
        cfg = config.load(args.config, args.ticker)
    except config.ConfigError as err:
        print(f"Config problem: {err}", file=sys.stderr)
        return 2
    if args.watch is not None and args.watch < 30:
        print("--watch needs 30 seconds or more; the data is delayed 15 minutes anyway.", file=sys.stderr)
        return 2

    opened = False
    while True:
        try:
            if args.render_only:
                with open(os.path.join(args.out, cfg["ticker"], "snapshot.json")) as fh:
                    snap = json.load(fh)
            else:
                snap = snapshot(cfg)
        except data.DataError as err:
            print(str(err), file=sys.stderr)
            return 1
        except FileNotFoundError:
            print(f"No saved snapshot for {cfg['ticker']}. Run without --render-only first.", file=sys.stderr)
            return 1
        page = write(snap, cfg, args.out, refresh=args.watch)
        lv = snap["levels"]
        print(f"{snap['ticker']} {lv['spot']} · session {lv['session_date']} · read: {snap['plan']['read']['lean']} · {page}")
        if args.open and not opened:
            webbrowser.open("file://" + os.path.abspath(page))
            opened = True
        if args.watch is None:
            return 0
        time.sleep(args.watch)
