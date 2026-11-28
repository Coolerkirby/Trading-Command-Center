"""Render the snapshot as one self-contained HTML page (no external files, works offline)."""
from __future__ import annotations

import json
from html import escape

CSS = """
:root{--bg:#f6f6f3;--surface:#fff;--ink:#1b1c1e;--ink2:#54575d;--muted:#85888e;--line:#e3e3de;
--series:#2f6fde;--call:#2f6fde;--put:#d9772b;--good:#1c8a57;--bad:#c53d2d;--band:rgba(47,111,222,.09);--chip:#eeeeea}
@media (prefers-color-scheme:dark){:root{--bg:#121315;--surface:#1a1c1f;--ink:#ecedee;--ink2:#b4b7bc;--muted:#7e8288;
--line:#2b2e32;--series:#6ea3ff;--call:#6ea3ff;--put:#f0a15e;--good:#4cc38a;--bad:#f2766a;--band:rgba(110,163,255,.12);--chip:#25282c}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif}
main{max-width:1080px;margin:0 auto;padding:24px 16px 56px}
header{display:flex;flex-wrap:wrap;align-items:flex-end;justify-content:space-between;gap:12px;margin-bottom:18px}
h1{font-size:34px;line-height:1.1;margin:0;letter-spacing:-.02em}
h1 small{font-size:20px;font-weight:500;color:var(--ink2);margin-left:10px}
h2{font-size:12px;letter-spacing:.09em;text-transform:uppercase;color:var(--muted);margin:30px 0 10px;font-weight:600}
.meta{color:var(--ink2);font-size:13px;text-align:right}
.num{font-variant-numeric:tabular-nums}
.up{color:var(--good)}.dn{color:var(--bad)}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(158px,1fr));gap:10px}
.tile,.card{background:var(--surface);border:1px solid var(--line);border-radius:10px;padding:13px 15px}
.tile .l{font-size:11px;letter-spacing:.07em;text-transform:uppercase;color:var(--muted)}
.tile .v{font-size:20px;font-weight:650;margin-top:3px}
.tile .d{font-size:12.5px;color:var(--ink2);margin-top:2px}
.two{display:grid;grid-template-columns:1fr 1fr;gap:12px;align-items:start}
@media (max-width:760px){.two{grid-template-columns:1fr}.meta{text-align:left}}
.card h3{margin:0 0 8px;font-size:17px;display:flex;align-items:center;gap:8px}
.chip{display:inline-block;font-size:11.5px;font-weight:600;padding:2px 8px;border-radius:99px;background:var(--chip);color:var(--ink2)}
.kv{display:grid;grid-template-columns:auto 1fr;gap:3px 14px;margin:0;font-size:14px}
.kv dt{color:var(--ink2)}.kv dd{margin:0;font-weight:600;font-variant-numeric:tabular-nums}
.note{color:var(--ink2);font-size:13px;margin:8px 0 0}
table{border-collapse:collapse;width:100%;font-size:13.5px}
th{text-align:left;font-weight:600;color:var(--muted);font-size:11.5px;letter-spacing:.05em;text-transform:uppercase}
th,td{padding:6px 8px;border-bottom:1px solid var(--line);vertical-align:top}
td.n,th.n{text-align:right;font-variant-numeric:tabular-nums}
tr:last-child td{border-bottom:0}
.scroll{overflow-x:auto}
svg{display:block;width:100%;height:auto}
svg text{fill:var(--ink2);font-size:11px;font-family:inherit}
.legend{display:flex;gap:14px;font-size:12.5px;color:var(--ink2);margin-bottom:4px}
.legend i{display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:5px;vertical-align:-1px}
#tip{position:fixed;pointer-events:none;background:var(--ink);color:var(--bg);font-size:12.5px;padding:5px 8px;border-radius:6px;display:none;z-index:9;white-space:nowrap}
details{margin-top:10px}summary{cursor:pointer;color:var(--ink2);font-size:13.5px}
.say{border-left:2px solid var(--line);padding:2px 0 2px 12px;margin:10px 0;font-size:14px}
.say b{display:block;font-size:11.5px;letter-spacing:.06em;text-transform:uppercase;color:var(--muted)}
footer{margin-top:34px;padding-top:14px;border-top:1px solid var(--line);color:var(--muted);font-size:12.5px}
a{color:var(--series)}
"""

JS = """
(function(){
  var tip=document.getElementById('tip');
  function show(e,text){tip.textContent=text;tip.style.display='block';
    var x=e.clientX+14,y=e.clientY+14,w=tip.offsetWidth;
    if(x+w>window.innerWidth-8)x=e.clientX-w-14;tip.style.left=x+'px';tip.style.top=y+'px';}
  function hide(){tip.style.display='none';}
  document.querySelectorAll('[data-tip]').forEach(function(el){
    el.addEventListener('mousemove',function(e){show(e,el.getAttribute('data-tip'));});
    el.addEventListener('mouseleave',hide);});
  var svg=document.getElementById('px');
  if(!svg||!window.PX)return;
  var d=window.PX,hit=document.getElementById('px-hit'),line=document.getElementById('px-line'),dot=document.getElementById('px-dot');
  hit.addEventListener('mousemove',function(e){
    var box=svg.getBoundingClientRect(),vx=(e.clientX-box.left)/box.width*d.w;
    var i=Math.round((vx-d.x0)/(d.x1-d.x0)*(d.pts.length-1));i=Math.max(0,Math.min(d.pts.length-1,i));
    var p=d.pts[i];line.setAttribute('x1',p[2]);line.setAttribute('x2',p[2]);line.style.display='';
    dot.setAttribute('cx',p[2]);dot.setAttribute('cy',p[3]);dot.style.display='';show(e,p[0]+'  '+p[1].toFixed(2));});
  hit.addEventListener('mouseleave',function(){hide();line.style.display='none';dot.style.display='none';});
})();
"""


def _p(value, digits=2):
    return "–" if value is None else f"{value:,.{digits}f}"


def _pct(value, digits=1, signed=False):
    if value is None:
        return "–"
    return f"{value:+.{digits}f}%" if signed else f"{value:.{digits}f}%"


def _money(value):
    if value is None:
        return "–"
    mag, sign = abs(value), "−" if value < 0 else ""
    for cut, unit in ((1e9, "B"), (1e6, "M"), (1e3, "K")):
        if mag >= cut:
            return f"{sign}${mag / cut:.1f}{unit}"
    return f"{sign}${mag:,.0f}"


def _tile(label, value, detail="", cls=""):
    return f'<div class="tile"><div class="l">{escape(label)}</div><div class="v {cls}">{value}</div><div class="d">{detail}</div></div>'


def _price_chart(snap):
    lv, opt, plan = snap["levels"], snap["options"], snap["plan"]
    pts = lv.get("intraday") or []
    if len(pts) < 2:
        return '<p class="note">No intraday bars for this session yet.</p>', None
    prices = [p[1] for p in pts]
    rng = lv.get("opening_range")
    lo, hi = min(prices), max(prices)
    span = max(hi - lo, (rng or {}).get("width") or 0, hi * 0.002)

    marks = []
    if rng:
        marks += [("Range high", rng["high"]), ("Range low", rng["low"])]
    marks.append(("Prior close", lv.get("prior_close")))
    marks.append(("VWAP", lv.get("vwap")))
    if opt.get("available"):
        marks += [("Call wall", opt["call_wall"]), ("Put wall", opt["put_wall"]), ("Gamma flip", opt.get("flip"))]
    for setup in plan.get("setups", []):
        marks.append(("Bull target" if setup["side"] == "bull" else "Bear target", setup["target"]))
    marks = [(n, v) for n, v in marks if v is not None and lo - 1.1 * span <= v <= hi + 1.1 * span]

    ymin = min([lo] + [v for _, v in marks]) - span * 0.06
    ymax = max([hi] + [v for _, v in marks]) + span * 0.06
    W, H, L, R, T, B = 900, 340, 54, 148, 12, 26
    x0, x1 = L, W - R

    def X(i):
        return x0 + (x1 - x0) * i / (len(pts) - 1)

    def Y(v):
        return T + (H - T - B) * (ymax - v) / (ymax - ymin)

    out = [f'<svg id="px" viewBox="0 0 {W} {H}" role="img" aria-label="Intraday price with the day\'s levels">']
    for k in range(5):
        v = ymin + (ymax - ymin) * k / 4
        out.append(f'<line x1="{x0}" x2="{x1}" y1="{Y(v):.1f}" y2="{Y(v):.1f}" stroke="var(--line)" stroke-width="1"/>'
                   f'<text x="{x0 - 6}" y="{Y(v) + 3.5:.1f}" text-anchor="end">{v:,.2f}</text>')
    step = max(1, len(pts) // 6)
    for i in range(0, len(pts), step):
        out.append(f'<text x="{X(i):.1f}" y="{H - 8}" text-anchor="middle">{pts[i][0]}</text>')
    if rng:
        top, bottom = Y(rng["high"]), Y(rng["low"])
        out.append(f'<rect x="{x0}" y="{top:.1f}" width="{x1 - x0}" height="{max(bottom - top, 1):.1f}" fill="var(--band)"/>')
    labels = []
    for name, value in marks:
        y = Y(value)
        out.append(f'<line x1="{x0}" x2="{x1}" y1="{y:.1f}" y2="{y:.1f}" stroke="var(--muted)" stroke-width="1" stroke-dasharray="4 4"/>')
        labels.append([y, f"{name} {value:,.2f}"])
    labels.sort()
    for i in range(1, len(labels)):                      # push overlapping labels apart
        labels[i][0] = max(labels[i][0], labels[i - 1][0] + 13)
    overflow = labels[-1][0] - (H - B) if labels else 0
    if overflow > 0:
        for item in labels:
            item[0] -= overflow
    for y, text in labels:
        out.append(f'<text x="{x1 + 8}" y="{y + 3.5:.1f}">{escape(text)}</text>')
    path = " ".join(f"{'M' if i == 0 else 'L'}{X(i):.1f},{Y(p[1]):.1f}" for i, p in enumerate(pts))
    out.append(f'<path d="{path}" fill="none" stroke="var(--series)" stroke-width="2" stroke-linejoin="round"/>')
    out.append(f'<circle cx="{X(len(pts) - 1):.1f}" cy="{Y(prices[-1]):.1f}" r="3.5" fill="var(--series)" stroke="var(--surface)" stroke-width="2"/>')
    out.append(f'<line id="px-line" y1="{T}" y2="{H - B}" stroke="var(--muted)" stroke-width="1" style="display:none"/>'
               f'<circle id="px-dot" r="4" fill="var(--series)" stroke="var(--surface)" stroke-width="2" style="display:none"/>'
               f'<rect id="px-hit" x="{x0}" y="{T}" width="{x1 - x0}" height="{H - T - B}" fill="transparent"/></svg>')
    payload = {"w": W, "x0": x0, "x1": x1, "pts": [[p[0], p[1], round(X(i), 1), round(Y(p[1]), 1)] for i, p in enumerate(pts)]}
    return "".join(out), payload


def _gex_chart(opt, spot):
    rows = sorted(opt["by_strike"], key=lambda r: -r["strike"])
    if not rows:
        return ""
    biggest = max(max(abs(r["call"]), abs(r["put"])) for r in rows) or 1
    W, L, R, T, RH = 520, 58, 12, 8, 13
    H = T + RH * len(rows) + 22
    mid = L + (W - L - R) / 2
    half = (W - L - R) / 2 - 56          # leaves room for the wall labels
    every = max(1, -(-len(rows) // 20))
    out = [f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="Gamma exposure by strike">',
           f'<line x1="{mid}" x2="{mid}" y1="{T}" y2="{H - 20}" stroke="var(--line)"/>']
    for i, row in enumerate(rows):
        y = T + RH * i
        if i % every == 0:
            out.append(f'<text x="{L - 8}" y="{y + 10}" text-anchor="end">{row["strike"]:g}</text>')
        cw, pw = abs(row["call"]) / biggest * half, abs(row["put"]) / biggest * half
        if cw >= 0.5:
            out.append(f'<rect x="{mid + 1}" y="{y + 3}" width="{cw:.1f}" height="7" rx="2" fill="var(--call)"/>')
        if pw >= 0.5:
            out.append(f'<rect x="{mid - 1 - pw:.1f}" y="{y + 3}" width="{pw:.1f}" height="7" rx="2" fill="var(--put)"/>')
        if row["strike"] == opt["call_wall"]:
            out.append(f'<text x="{mid + cw + 6:.1f}" y="{y + 10}">call wall</text>')
        if row["strike"] == opt["put_wall"]:
            out.append(f'<text x="{mid - pw - 6:.1f}" y="{y + 10}" text-anchor="end">put wall</text>')
        tip = f'{row["strike"]:g}: calls {_money(row["call"])}, puts {_money(row["put"])} per 1% move'
        out.append(f'<rect x="{L}" y="{y}" width="{W - L - R}" height="{RH}" fill="transparent" data-tip="{escape(tip)}"/>')
    top, bottom = rows[0]["strike"], rows[-1]["strike"]
    if bottom <= spot <= top and top > bottom:
        y = T + RH * 0.5 + (top - spot) / (top - bottom) * RH * (len(rows) - 1)
        out.append(f'<line x1="{L}" x2="{W - R}" y1="{y:.1f}" y2="{y:.1f}" stroke="var(--ink2)" stroke-width="1" stroke-dasharray="3 3"/>'
                   f'<text x="{W - R}" y="{y - 4:.1f}" text-anchor="end">price {spot:,.2f}</text>')
    out.append(f'<text x="{mid - 8}" y="{H - 6}" text-anchor="end">puts (negative gamma)</text>'
               f'<text x="{mid + 8}" y="{H - 6}">calls (positive gamma)</text></svg>')
    legend = '<div class="legend"><span><i style="background:var(--call)"></i>Calls</span><span><i style="background:var(--put)"></i>Puts</span></div>'
    return legend + "".join(out)


def _setup_card(setup, cap):
    up = setup["side"] == "bull"
    arrow, cls, word = ("▲", "up", "Bull") if up else ("▼", "dn", "Bear")
    contract = setup.get("contract")
    if contract:
        fits = contract["contracts_within_cap"]
        fit_text = (f"{fits} contract{'s' if fits != 1 else ''} fit your ${cap:,.0f} cap" if fits
                    else f"one contract costs more than your ${cap:,.0f} cap")
        example = (f'{contract["strike"]:g} {contract["type"]}, expires {contract["expiry"]}, about ${contract["premium"]:.2f} '
                   f'(${contract["cost_per_contract"]:,.0f} per contract; {fit_text})')
    else:
        example = "No listed contract found near this trigger."
    notes = "".join(f'<p class="note">{escape(n)}</p>' for n in setup["notes"])
    return (f'<div class="card"><h3><span class="{cls}">{arrow}</span>{word} setup <span class="chip">{escape(setup["status"]["state"])}</span></h3>'
            f'<dl class="kv"><dt>Trigger</dt><dd>5-min close {setup["trigger_direction"]} {_p(setup["trigger"])}</dd>'
            f'<dt>Target</dt><dd>{_p(setup["target"])}</dd><dt>Stop</dt><dd>{_p(setup["stop"])}</dd>'
            f'<dt>Reward : risk</dt><dd>{setup["reward_to_risk"]:g} : 1</dd></dl>'
            f'<p class="note">{escape(setup["status"]["text"])}</p>'
            f'<p class="note"><b>Example contract:</b> {escape(example)}</p>{notes}</div>')


def _debate_block(debate, session_date, pro_url):
    if not debate or debate.get("session_date") != session_date:
        stale = f' The last saved debate is for {escape(str(debate.get("session_date")))}.' if debate else ""
        link = f' <a href="{escape(pro_url)}">Get the debate add-on →</a>' if pro_url else ""
        return (f'<div class="card"><p class="note" style="margin:0">No debate for this session.{stale} The bull/bear debate is an add-on: '
                f'two AI analysts argue opposite sides from this page\'s data and a judge picks one.{link}</p></div>')
    verdict = str(debate.get("verdict", "")).lower()
    cls = "up" if verdict == "bull" else "dn" if verdict == "bear" else ""
    rows = []
    for idea in debate.get("ideas", []):
        direction = idea.get("trigger_direction") or ("above" if idea.get("side") == "bull" else "below")
        trigger = f'{direction} {_p(idea.get("trigger"))}' if idea.get("trigger") is not None else "none"
        rows.append(f'<tr><td><b>{escape(str(idea.get("label", "")).capitalize())}</b><br>{escape(str(idea.get("side", "")))} · {escape(str(idea.get("conviction", "–")))}/10</td>'
                    f'<td>{escape(str(idea.get("structure", "")))}<br>expires {escape(str(idea.get("expiry", "–")))}'
                    + (f'<br>about ${idea["premium"]:.2f}' if isinstance(idea.get("premium"), (int, float)) else "") + '</td>'
                    f'<td class="n">{trigger}</td><td class="n">{_p(idea.get("target"))}</td><td class="n">{_p(idea.get("stop"))}</td>'
                    f'<td>{escape(str(idea.get("thesis", "")))}</td></tr>')
    says = "".join(f'<div class="say"><b>{escape(str(t.get("role", "")))} · {escape(str(t.get("round", "")))}</b>{escape(str(t.get("text", "")))}</div>'
                   for t in debate.get("transcript", []))
    return (f'<div class="card"><h3>Verdict: <span class="{cls}">{escape(verdict.upper() or "–")}</span>'
            f'<span class="chip">confidence {escape(str(debate.get("confidence", "–")))}/10</span></h3>'
            f'<div class="scroll"><table><thead><tr><th>Idea</th><th>Structure</th><th class="n">Trigger</th><th class="n">Target</th><th class="n">Stop</th><th>Thesis</th></tr></thead>'
            f'<tbody>{"".join(rows)}</tbody></table></div>'
            f'<div class="say"><b>Judge</b>{escape(str(debate.get("judge", "")))}</div>'
            f'<div class="two"><div class="say"><b>Bull case</b>{escape(str(debate.get("bull_case", "")))}</div>'
            f'<div class="say"><b>Bear case</b>{escape(str(debate.get("bear_case", "")))}</div></div>'
            + (f'<details><summary>Full transcript</summary>{says}</details>' if says else "")
            + f'<p class="note">Model: {escape(str(debate.get("model", "–")))} · generated {escape(str(debate.get("generated_at", "")))[:16]}. '
              f'A modeled argument over delayed data, not a recommendation.</p></div>')


def _history_table(history):
    def row(label, side):
        if not side.get("count"):
            return f'<tr><td>{label}</td><td class="n">0</td><td class="n">–</td><td class="n">–</td><td class="n">–</td><td class="n">–</td></tr>'
        return (f'<tr><td>{label}</td><td class="n">{side["count"]}</td><td class="n">{_pct(side["target_rate"])}</td>'
                f'<td class="n">{_pct(side["stop_rate"])}</td><td class="n">{_pct(side["held_to_close_rate"])}</td>'
                f'<td class="n">{side["avg_points"]:+.2f}</td></tr>')
    return ('<table><thead><tr><th>Breakout</th><th class="n">Days</th><th class="n">Hit target</th><th class="n">Stopped</th>'
            '<th class="n">Held to close</th><th class="n">Avg points</th></tr></thead><tbody>'
            + row("Upside", history["up"]) + row("Downside", history["down"]) + "</tbody></table>")


def render(snap, debate=None, pro_url="", refresh=None):
    lv, opt, plan, risk = snap["levels"], snap["options"], snap["plan"], snap["risk"]
    rng, read, tr, vol = lv.get("opening_range"), plan["read"], lv["trend"], lv["volatility"]
    change = lv.get("change_pct")
    as_of = (lv.get("intraday") or [["–"]])[-1][0]

    lean_cls = {"bull": "up", "bear": "dn"}.get(read["lean"], "")
    tiles = [_tile("Mechanical read", f'{read["lean"].capitalize()}', f'score {read["score"]:+d} across {read["of"]} factors', lean_cls),
             _tile("Trend", tr["regime"].capitalize(), f'{_pct(tr["vs_sma200_pct"], 1, True)} vs the 200-day average')]
    if rng:
        tiles.append(_tile(f'Opening range ({rng["minutes"]} min)', f'{_p(rng["low"])} – {_p(rng["high"])}',
                           f'{_p(rng["width"])} wide' + ("" if rng["complete"] else f' · still forming until {rng["ends"]}')))
    if opt.get("available"):
        tiles.append(_tile("Net gamma", f'{opt["regime"].capitalize()}', f'{_money(opt["net_gex"])} per 1% move · flip {_p(opt.get("flip")) if opt.get("flip") else "not in range"}'))
        if opt.get("term"):
            first = opt["term"][0]
            tiles.append(_tile("Expected move", f'±{_p(first["expected_move"])}', f'{_pct(first["expected_move_pct"], 2)} by {first["expiry"]} (straddle price)'))
    tiles.append(_tile("Daily range (ATR 14)", _p(vol["atr14"]), f'{_pct(vol["atr14_pct"], 2)} of price · 20-day vol {_pct(vol["hv20"])}'))

    factors = "".join(f'<tr><td>{escape(f["name"])}</td><td class="{"up" if f["lean"] > 0 else "dn" if f["lean"] < 0 else ""}">'
                      f'{"▲ bull" if f["lean"] > 0 else "▼ bear" if f["lean"] < 0 else "– neutral"}</td><td>{escape(f["why"])}</td></tr>' for f in read["factors"])
    cap = risk.get("premium_cap_per_trade") or 0
    setups = "".join(_setup_card(s, cap) for s in plan["setups"]) or '<div class="card"><p class="note" style="margin:0">The opening range has not formed yet.</p></div>'
    chart, payload = _price_chart(snap)

    level_rows = [("Price", lv["spot"]), ("Today's open", lv.get("open")), ("Day high", lv.get("day_high")), ("Day low", lv.get("day_low")),
                  ("VWAP", lv.get("vwap")), ("Prior close", lv.get("prior_close")), ("Prior high", lv.get("prior_high")), ("Prior low", lv.get("prior_low")),
                  ("20-day average", tr["sma20"]), ("50-day average", tr["sma50"]), ("200-day average", tr["sma200"])]
    if opt.get("available"):
        level_rows += [("Call wall", opt["call_wall"]), ("Put wall", opt["put_wall"]), ("Gamma flip", opt.get("flip"))]
    levels_table = "".join(f'<tr><td>{n}</td><td class="n">{_p(v)}</td><td class="n">{_pct((v / lv["spot"] - 1) * 100, 2, True) if v else "–"}</td></tr>'
                           for n, v in sorted([x for x in level_rows if x[1] is not None], key=lambda x: -x[1]))

    if opt.get("available"):
        term = "".join(f'<tr><td>{t["expiry"]}</td><td class="n">{t["days"]:g}</td><td class="n">{_pct(t["atm_iv"])}</td>'
                       f'<td class="n">±{_p(t["expected_move"])}</td><td class="n">{_pct(t["expected_move_pct"], 2)}</td></tr>' for t in opt["term"])
        options_html = (f'<div class="two"><div class="card">{_gex_chart(opt, lv["spot"])}'
                        f'<p class="note">Estimated from open interest across {len(opt["expiries_used"])} expiries. Put/call open interest {_p(opt.get("put_call_oi"))}.</p></div>'
                        f'<div class="card"><table><thead><tr><th>Expiry</th><th class="n">Days</th><th class="n">ATM IV</th><th class="n">Expected move</th><th class="n">% of price</th></tr></thead>'
                        f'<tbody>{term}</tbody></table><p class="note">Expected move is the at-the-money straddle price. IV is implied volatility, the market\'s priced-in annual move.</p></div></div>')
    else:
        options_html = f'<div class="card"><p class="note" style="margin:0">{escape(opt.get("reason", "Options data is unavailable."))}</p></div>'

    hist = lv["breakout_history"]
    history_html = (f'<div class="card">{_history_table(hist)}<p class="note">{hist["sessions"]} sessions, {hist["first_day"]} to {hist["last_day"]}; '
                    f'{hist["no_breakout"]} had no breakout. Rule: enter on a 5-minute close outside the range, target one range-width away, stop at the middle of the range. '
                    f'Points are per share, before costs. The average range was {_pct(hist["avg_width_pct"], 2)} of price. A small sample; past results do not predict future ones.</p></div>'
                    if hist.get("sessions") else '<div class="card"><p class="note" style="margin:0">Not enough intraday history for this ticker.</p></div>')

    earnings = f' · next earnings {lv["earnings"]}' if lv.get("earnings") else ""
    refresh_tag = f'<meta http-equiv="refresh" content="{int(refresh)}">' if refresh else ""
    data_script = f"<script>window.PX={json.dumps(payload)};</script>" if payload else ""
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">{refresh_tag}
<title>{escape(snap["ticker"])} · Trading Command Center</title><style>{CSS}</style></head><body><main>
<header><div><h1>{escape(snap["ticker"])}<small class="num">{_p(lv["spot"])} <span class="{"up" if (change or 0) >= 0 else "dn"}">{_pct(change, 2, True)}</span></small></h1></div>
<div class="meta">Session {lv["session_date"]} · last bar {as_of} ({escape(snap["timezone"])}){" · market open" if lv.get("session_open") else " · session closed"}<br>{escape(snap["data_source"])}{earnings}</div></header>
<section class="tiles">{"".join(tiles)}</section>
<h2>Today's setup</h2><section class="two">{setups}</section>
<h2>Bull / bear debate</h2>{_debate_block(debate, lv["session_date"], pro_url)}
<h2>Price and levels</h2><div class="card">{chart}</div>
<h2>Why the read says {escape(read["lean"])}</h2><div class="card"><table><tbody>{factors}</tbody></table></div>
<h2>Options positioning</h2>{options_html}
<h2>Levels</h2><div class="card scroll"><table><thead><tr><th>Level</th><th class="n">Price</th><th class="n">From here</th></tr></thead><tbody>{levels_table}</tbody></table></div>
<h2>Opening-range breakout history</h2>{history_html}
<h2>Your risk plan</h2><section class="tiles">{_tile("Premium cap per trade", f"${risk['premium_cap_per_trade']:,.0f}")}{_tile("Daily stop", f"−${risk['daily_stop']:,.0f}", "stop for the day at this realized loss")}{_tile("Account floor", f"${risk['account_floor']:,.0f}", "no new trades below this balance")}</section>
<footer>Trading Command Center v{escape(snap["version"])} · built {escape(snap["generated_at"][:16].replace("T", " "))}. Educational software, not investment advice. Data is delayed and can be wrong or incomplete; options can lose their entire value. Nothing here places an order or knows your finances. You are responsible for your own decisions.</footer>
</main><div id="tip"></div>{data_script}<script>{JS}</script></body></html>"""
