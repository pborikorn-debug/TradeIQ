"""Live checker for the playbook's 0DTE SPY rules (STRATEGY.md section 7).

Feed it Webull 5-minute SPY bars (regular hours) and, once a day, SPY daily bars.
It reports where the day stands: trend, opening range, signal, entry, stop, exit.

Rules, identical to the backtest in odte.py, with at most one trade a day:
- Trend: the prior daily close vs its 20-day EMA. UP means calls only, DOWN puts only.
- ORB15: the range is the 9:30-9:45 high/low. The FIRST 5-minute close outside it
  decides the day: with the trend, buy the ATM option at that bar's close; against
  the trend, no ORB trade today. Exit on a 5-minute close back through the range
  midpoint, or at 15:50.
- VWAP at 10:30, if no ORB trade was taken by then: at the close of the 10:25-10:30
  bar, price above VWAP, VWAP higher than at 10:00, and price above the day's open
  gives a call (mirror image for a put), only in the trend direction. Exit on a
  5-minute close back across VWAP, or at 15:50.

Usage:
  python3 research/odte_live.py --state DIR [--daily FILE ...] [--now ISO] < m5.json
  m5.json: the JSON that Webull's get_stock_bars returns for SPY 5-minute RTH bars.
  --daily: Webull daily-bar JSON or a date,close CSV (repeatable; merged by date).
  Bars are merged into DIR, so each call only needs the latest few bars.
Last lines of output: STATE=..., CHANGED=yes|no (vs the previous call), and
NEXT_AT=<time for the next check, in send_later's format> or NEXT_AT=none.
"""
import argparse
import json
import os
import sys
from dataclasses import dataclass, field

import pandas as pd

NY = "America/New_York"
LOCAL = "Etc/GMT-7"          # the user's clock (UTC+7), shown next to New York time
LAST_ENTRY_BAR, LAST_BAR = 69, 75   # entries until the 15:15-15:20 bar; out at the 15:50 close


def session_bars(close="16:00"):
    """(last entry bar, exit bar) for a session closing at `close`: entries stop 40 minutes
    before the close and the time exit is 10 minutes before it (69, 75 on a normal day)."""
    h, m = map(int, close.split(":"))
    n = (h * 60 + m - 570) // 5           # bars in the session
    return n - 9, n - 3


def bar_close_time(day, i):
    return pd.Timestamp(f"{day} 09:30", tz=NY) + pd.Timedelta(minutes=5 * (i + 1))


def fav(x):
    return f"{x:+.2f} in your favour" if x >= 0 else f"{-x:.2f} against you"


def both(ts):
    loc = ts.tz_convert(LOCAL)
    return f"{ts:%-I:%M %p} ET ({loc:%-I:%M %p} your time)"


def parse_webull(text, symbol="SPY"):
    d = json.loads(text)
    rows = []
    for r in d.get("result", []):
        if r.get("symbol") != symbol:
            continue
        rows += r.get("result", [])
    df = pd.DataFrame(rows)
    if df.empty:
        return df
    df["time"] = pd.to_datetime(df["time"], utc=True).dt.tz_convert(NY)
    for c in ("open", "high", "low", "close", "volume"):
        df[c] = pd.to_numeric(df[c])
    return df[["time", "open", "high", "low", "close", "volume"]]


def read_daily(path):
    if path.endswith(".csv"):
        d = pd.read_csv(path)
        return pd.DataFrame({"time": pd.to_datetime(d.date).dt.tz_localize(NY), "close": d.close})
    return parse_webull(open(path).read())


def trend_from_daily(daily, day):
    daily = daily.assign(date=daily.time.dt.date).drop_duplicates("date").sort_values("date")
    daily = daily[daily.date < day]
    ema = daily.close.ewm(span=20, adjust=False).mean()
    return {"date": str(day), "prior_date": str(daily.date.iloc[-1]),
            "prior_close": float(daily.close.iloc[-1]), "ema20": float(ema.iloc[-1]),
            "up": bool(daily.close.iloc[-1] > ema.iloc[-1]), "bars": len(daily)}


@dataclass
class Day:
    state: str = ""
    lines: list = field(default_factory=list)
    trade: dict = None
    next_check: pd.Timestamp = None


def evaluate(g, up, day, now=None, close="16:00"):
    """g: the day's 5-minute bars (index 0 = 9:30 bar), completed bars only."""
    out = Day()
    last_entry, last_bar = session_bars(close)
    t_exit = f"{bar_close_time(day, last_bar):%-I:%M %p} ET"
    g = g.reset_index(drop=True)
    n = len(g)
    side, kind = (1, "CALL") if up else (-1, "PUT")
    if n < 3:
        out.state = "WAIT_RANGE"
        out.lines.append("Opening range (9:30-9:45) still forming.")
        out.next_check = bar_close_time(day, 3)
        return out
    hi, lo = g.high[:3].max(), g.low[:3].min()
    mid = (hi + lo) / 2
    vwap = (g.close * g.volume).cumsum() / g.volume.cumsum()
    out.lines.append(f"Opening range {lo:.2f} - {hi:.2f}, midpoint {mid:.2f}")
    first, trade, vwap_note = None, None, None
    for i in range(3, n):
        c = g.close[i]
        if trade is None:
            if first is None and i <= last_entry and (c > hi or c < lo):
                first = (i, c > hi)
                if first[1] == up:
                    trade = {"setup": "ORB15", "i": i, "spy": c, "strike": round(c), "kind": kind,
                             "stop": mid, "time": bar_close_time(day, i)}
            if trade is None and i == 11:
                sig_up = c > vwap[i] and vwap[i] > vwap[5] and c > g.open[0]
                sig_dn = c < vwap[i] and vwap[i] < vwap[5] and c < g.open[0]
                if (sig_up and up) or (sig_dn and not up):
                    trade = {"setup": "VWAP", "i": i, "spy": c, "strike": round(c), "kind": kind,
                             "stop": vwap[i], "time": bar_close_time(day, i)}
                else:
                    vwap_note = (f"10:30 VWAP check: SPY {c:.2f}, VWAP {vwap[i]:.2f} (10:00: {vwap[5]:.2f}), "
                                 f"open {g.open[0]:.2f}: no {kind.lower()} signal")
        elif "exit_i" not in trade and i > trade["i"]:
            lvl = mid if trade["setup"] == "ORB15" else vwap[i]
            if side * (c - lvl) < 0:
                trade.update(exit_i=i, exit_spy=c, why=f"5-min close {c:.2f} back through "
                             f"{'midpoint' if trade['setup'] == 'ORB15' else 'VWAP'} {lvl:.2f}")
            elif i >= last_bar:
                trade.update(exit_i=i, exit_spy=c, why=f"{t_exit} time exit")
    if first and first[1] != up:
        out.lines.append(f"ORB: first break was {'UP' if first[1] else 'DOWN'} at "
                         f"{both(bar_close_time(day, first[0]))} (close {g.close[first[0]]:.2f}), "
                         f"against the {'UP' if up else 'DOWN'} trend: no ORB trade today")
    if vwap_note:
        out.lines.append(vwap_note)
    last_c = g.close[n - 1]
    out.trade = trade
    if trade and "exit_i" in trade:
        move = side * (trade["exit_spy"] - trade["spy"])
        out.state = f"EXITED:{trade['setup']}:{trade['kind']}:{trade['strike']}"
        out.lines.append(f"ENTERED {trade['setup']} {trade['kind']} {trade['strike']} at {both(trade['time'])}, SPY {trade['spy']:.2f}")
        out.lines.append(f"EXIT at {both(bar_close_time(day, trade['exit_i']))}: {trade['why']} "
                         f"(SPY moved {fav(move)})")
        return out
    if trade:
        lvl = mid if trade["setup"] == "ORB15" else vwap[n - 1]
        out.state = f"IN_TRADE:{trade['setup']}:{trade['kind']}:{trade['strike']}"
        out.lines.append(f"ENTERED {trade['setup']} {trade['kind']} {trade['strike']} at {both(trade['time'])}, SPY {trade['spy']:.2f}")
        out.lines.append(f"Now SPY {last_c:.2f} ({fav(side * (last_c - trade['spy']))}). "
                         f"Stop: a 5-min close {'below' if up else 'above'} {lvl:.2f} "
                         f"({'range midpoint' if trade['setup'] == 'ORB15' else 'VWAP, moves with price'}). "
                         f"No profit target; out by {t_exit} at the latest.")
        if bar_close_time(day, n) >= bar_close_time(day, last_bar):
            out.state += ":SELL_NOW"
            out.lines.append(f"TIME EXIT: sell now, before {t_exit}.")
        out.next_check = bar_close_time(day, n) if n <= last_bar else None
        return out
    orb_live = first is None and n - 1 < last_entry
    vwap_live = n - 1 < 11
    if not orb_live and not vwap_live:
        out.state = "NO_TRADE_TODAY"
        if first is None:
            out.lines.append(f"No ORB break before {bar_close_time(day, last_entry):%-I:%M %p} ET.")
        return out
    out.state = "WATCHING"
    if orb_live:
        trig, bad = (hi, lo) if up else (lo, hi)
        out.lines.append(f"Watching: {kind} on a 5-min close {'above' if up else 'below'} {trig:.2f}. "
                         f"A 5-min close {'below' if up else 'above'} {bad:.2f} first cancels the ORB setup. "
                         f"SPY now {last_c:.2f}.")
    if vwap_live:
        out.lines.append(f"VWAP check at {both(bar_close_time(day, 11))}. VWAP now {vwap[n - 1]:.2f}.")
    out.next_check = bar_close_time(day, n)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--state", required=True)
    ap.add_argument("--daily", action="append", default=[])
    ap.add_argument("--now")
    ap.add_argument("--close", default="16:00", help="session close in ET, e.g. 13:00 on half days")
    a = ap.parse_args()
    os.makedirs(a.state, exist_ok=True)
    now = pd.Timestamp(a.now, tz=NY) if a.now else pd.Timestamp.now(tz=NY)
    day = now.date()
    path = f"{a.state}/spy_m5_{day}.csv"
    text = sys.stdin.read() if not sys.stdin.isatty() else ""
    new = parse_webull(text) if text.strip() else pd.DataFrame()
    old = pd.read_csv(path, parse_dates=["time"]) if os.path.exists(path) else pd.DataFrame()
    if len(old):
        old["time"] = pd.to_datetime(old.time, utc=True).dt.tz_convert(NY)
    bars = pd.concat([old, new]) if len(new) else old
    if len(bars):
        bars = bars[bars.time.dt.date == day]
        # keep the newest copy of each bar; drop bars still in progress
        bars = bars.drop_duplicates("time", keep="last").sort_values("time")
        bars = bars[bars.time + pd.Timedelta(minutes=5) <= now]
        bars.to_csv(path, index=False)
    tpath = f"{a.state}/trend_{day}.json"
    if a.daily:
        daily = pd.concat([read_daily(f) for f in a.daily])
        daily = daily.assign(date=daily.time.dt.date).drop_duplicates("date", keep="last")
        json.dump(trend_from_daily(daily, day), open(tpath, "w"))
    if not os.path.exists(tpath):
        sys.exit("No trend for today yet: pass --daily with ~100 SPY daily bars.")
    t = json.load(open(tpath))
    print(f"{day} | trend {'UP (calls only)' if t['up'] else 'DOWN (puts only)'}: "
          f"{t['prior_date']} close {t['prior_close']:.2f} vs 20-day EMA {t['ema20']:.2f}")
    expected = int(((now - pd.Timestamp(f'{day} 09:30', tz=NY)).total_seconds() // 300))
    n_session = session_bars(a.close)[1] + 3
    if len(bars) and len(bars) < min(expected, n_session):
        print(f"WARNING: have {len(bars)} bars, expected {min(expected, n_session)}: refetch with a larger count")
    if not len(bars) and now >= pd.Timestamp(f"{day} 09:35", tz=NY):
        print("WARNING: no bars for today yet")
    if len(bars):
        want = [pd.Timestamp(f"{day} 09:30", tz=NY) + pd.Timedelta(minutes=5 * i) for i in range(len(bars))]
        if list(bars.time) != want:
            print("WARNING: bars are not contiguous from 9:30: refetch with a larger count")
    res = evaluate(bars, t["up"], day, now, a.close)
    if now >= pd.Timestamp(f"{day} {a.close}", tz=NY):
        res.next_check = None            # market closed: stop checking
    for ln in res.lines:
        print(ln)
    spath = f"{a.state}/last_state_{day}.txt"
    prev = open(spath).read().strip() if os.path.exists(spath) else ""
    open(spath, "w").write(res.state)
    print(f"STATE={res.state}")
    print(f"CHANGED={'yes' if res.state != prev else 'no'} (previous: {prev or 'none'})")
    if res.next_check is None:
        print("NEXT_AT=none")
    else:
        nxt = max(res.next_check + pd.Timedelta(minutes=1), now.ceil("min") + pd.Timedelta(minutes=1))
        print(f"NEXT_AT={nxt:%Y-%m-%dT%H:%M:00}[America/New_York]")


if __name__ == "__main__":
    main()
