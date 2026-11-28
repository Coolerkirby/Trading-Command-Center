# Trading Command Center

Pick a ticker, run one command, and get a dashboard with the day's trading setup: the opening range, trigger, target and stop levels, where the options market is positioned, and how opening-range breakouts have worked on that ticker lately.

It works for any US stock or ETF with listed options. The data is free and needs no account.

> **Educational software, not investment advice.** The data is delayed about 15 minutes and can be wrong. Nothing here places an order or knows your finances. Options can lose their entire value. You are responsible for your own decisions.

## Quick start

You need Python 3.9 or newer.

```bash
git clone https://github.com/Coolerkirby/Trading-command-center.git
cd Trading-command-center
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp config.example.yaml config.yaml
python -m tcc --open
```

That builds `out/<TICKER>/dashboard.html` and opens it in your browser. On Windows, activate the environment with `.venv\Scripts\activate` and use `copy` in place of `cp`.

To use a different ticker without editing the config:

```bash
python -m tcc NVDA --open
```

To keep it updating through the session (the page reloads itself):

```bash
python -m tcc --open --watch 60
```

## What's on the dashboard

| Section | What it shows |
|---|---|
| **Top tiles** | The mechanical read, the trend, the opening range, net gamma, the expected move and the average daily range |
| **Today's setup** | A bull setup and a bear setup, each with a trigger, target and stop, its status for the session and an example contract |
| **Price and levels** | The session's price with the opening range, VWAP, prior close, gamma levels and targets drawn on it |
| **Why the read says…** | The factors behind the mechanical read, one line each |
| **Options positioning** | Gamma exposure by strike, the call wall, the put wall and the flip level; implied volatility and the expected move by expiry |
| **Levels** | Every level in one table, sorted by price, with its distance from the current price |
| **Breakout history** | How the same opening-range rule played out over the last ~60 sessions |
| **Your risk plan** | The caps and stops you set in the config |

## How the setup is computed

- **Opening range:** the high and low of the first 30 minutes of the session (configurable).
- **Trigger:** a completed 5-minute bar must *close* outside the range. A quick poke through doesn't count.
- **Target:** one range-width beyond the side that broke.
- **Stop:** the middle of the range. That makes every setup 2 : 1 reward to risk.
- **Example contract:** the nearest unexpired expiry and the first strike at or beyond the trigger, with how many contracts fit under your premium cap. It is an example for sizing, not a pick.
- **Mechanical read:** up to four factors each vote bull, bear or neutral: the trend, the price against the opening range, the price against VWAP, and the price against the gamma flip. A total of +2 or more reads bull, −2 or less reads bear, and anything between is neutral.
- **Gamma exposure:** Black-Scholes gamma × open interest for each strike, counting calls as positive and puts as negative (the usual assumption that dealers are long calls and short puts). The flip is the price where the total changes sign.
- **Expected move:** the price of the at-the-money straddle for each expiry.

The breakout history applies the same trigger, target and stop to each past session. Inside a single bar the stop is checked before the target, so the results lean conservative.

## Config

Everything lives in `config.yaml`:

```yaml
ticker: AAPL
timezone: America/New_York      # how times are shown
opening_range_minutes: 30       # 5 to 120, in steps of 5

risk:
  premium_cap_per_trade: 300
  daily_stop: 300
  account_floor: 1000

options:
  max_expiries: 6
  strike_window_pct: 10
```

The risk numbers are yours to set. The kit shows them and sizes the example contract against the premium cap; it does not enforce anything.

## Limits worth knowing

- **Delayed data.** Yahoo quotes run about 15 minutes behind. This is a planning view. It is not fast enough to time an entry on a same-day option.
- **Open interest updates once a day** and is sometimes reported as zero for a strike. The gamma numbers are estimates.
- **Short history.** Yahoo keeps about 60 days of 5-minute bars, so the breakout history is a small sample.
- **US market hours only.** Pre-market and after-hours bars are left out.
- **Yahoo can change or throttle its feed.** If a run fails, wait a minute and try again, or update `yfinance`.

## The bull/bear debate add-on

The dashboard has a slot for a daily debate: two AI analysts argue the bull and bear case from this page's data, trade rebuttals, and a judge picks a side and publishes ideas with a trigger, target and stop. That part is a separate paid add-on: [Trading Command Center Pro](https://whop.com/command-center-trades/trading-command-center-pro). The core here is free and complete without it.

If you write your own, save it as `out/<TICKER>/debate.json` and the dashboard will show it. The page reads these fields: `session_date`, `verdict`, `confidence`, `ideas` (each with `label`, `side`, `structure`, `expiry`, `trigger`, `target`, `stop`, `conviction`, `thesis`, and optionally `premium`), `judge`, `bull_case`, `bear_case`, `transcript`, `model` and `generated_at`.

## Development

```bash
pip install pytest
python -m pytest -q
```

The tests run offline on synthetic data. `out/<TICKER>/snapshot.json` holds every number on the page as JSON, if you want to build on it.

## License

MIT. See [LICENSE](LICENSE).
