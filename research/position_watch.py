"""Watch an open 0DTE long option against the playbook's VWAP exit rule.

Exit rule (the tested VWAP-trend exit): sell on a 5-minute close back across VWAP
(below it for a call, above it for a put), or by 3:50 PM ET at the latest.
No fixed profit target. The option's value is an estimate: Black-Scholes in
trading time with an IV calibrated from a known price (--iv).

Usage:
  python3 research/position_watch.py --symbol QQQ --kind call --strike 679 --entry 0.57 \
      --iv 0.093 --state DIR [--now ISO] < m5.json
Last lines: STATE=..., CHANGED=yes|no, NEXT_AT=<send_later time> or none.
"""
import argparse
import os
import sys

import pandas as pd

from lib import bs
from odte_live import NY, both, parse_webull

ap = argparse.ArgumentParser()
for k in ("symbol", "kind", "state"):
    ap.add_argument(f"--{k}", required=True)
for k in ("strike", "entry", "iv"):
    ap.add_argument(f"--{k}", type=float, required=True)
ap.add_argument("--now")
a = ap.parse_args()
os.makedirs(a.state, exist_ok=True)
now = pd.Timestamp(a.now, tz=NY) if a.now else pd.Timestamp.now(tz=NY)
day = now.date()
open_ = pd.Timestamp(f"{day} 09:30", tz=NY)
side = 1 if a.kind == "call" else -1
path = f"{a.state}/{a.symbol}_m5_{day}.csv"
text = sys.stdin.read() if not sys.stdin.isatty() else ""
new = parse_webull(text, a.symbol) if text.strip() else pd.DataFrame()
old = pd.read_csv(path) if os.path.exists(path) else pd.DataFrame()
if len(old):
    old["time"] = pd.to_datetime(old.time, utc=True).dt.tz_convert(NY)
bars = pd.concat([old, new]) if len(new) else old
bars = bars[bars.time.dt.date == day].drop_duplicates("time", keep="last").sort_values("time")
bars = bars[bars.time + pd.Timedelta(minutes=5) <= now].reset_index(drop=True)
bars.to_csv(path, index=False)
want = [open_ + pd.Timedelta(minutes=5 * i) for i in range(len(bars))]
expected = min(int((now - open_).total_seconds() // 300), 78)
if list(bars.time) != want or len(bars) < expected:
    print(f"WARNING: have {len(bars)} contiguous-from-9:30 bars, expected {expected}: refetch with a larger count")
vwap = (bars.close * bars.volume).cumsum() / bars.volume.cumsum()
c, v, t_close = bars.close.iloc[-1], vwap.iloc[-1], bars.time.iloc[-1] + pd.Timedelta(minutes=5)
mins_left = max((pd.Timestamp(f"{day} 16:00", tz=NY) - now).total_seconds() / 60, 1)
est = float(bs(c, a.strike, mins_left / (390 * 252), a.iv, a.kind, r=0.0))
pnl = est / a.entry - 1
print(f"{a.symbol} {a.strike:g} {a.kind.upper()} bought at {a.entry:.2f} | {a.symbol} {c:.2f} at {both(t_close)} close, "
      f"VWAP {v:.2f} | est. option {est:.2f} ({pnl:+.0%}, estimate)")
fpath = f"{a.state}/final_{a.symbol}_{day}.txt"
if os.path.exists(fpath):
    state = open(fpath).read().strip()
elif side * (c - v) < 0:
    state = "SELL_STOP"
    print(f"STOP HIT: 5-min close {c:.2f} {'below' if side > 0 else 'above'} VWAP {v:.2f}. Sell now.")
elif t_close + pd.Timedelta(minutes=5) >= pd.Timestamp(f"{day} 15:50", tz=NY):
    state = "SELL_TIME"
    print("TIME EXIT: sell now, before 3:50 PM ET.")
else:
    state = "HOLD_UP100" if pnl >= 1 else "HOLD_UP50" if pnl >= 0.5 else "HOLD_DOWN50" if pnl <= -0.5 else "HOLD"
    print(f"HOLD. Stop: a 5-min close {'below' if side > 0 else 'above'} VWAP, now {v:.2f} "
          f"({abs(c - v):.2f} away). No fixed profit target; out by 3:50 PM ET.")
if state.startswith("SELL"):
    open(fpath, "w").write(state)
spath = f"{a.state}/last_{a.symbol}_{day}.txt"
prev = open(spath).read().strip() if os.path.exists(spath) else ""
open(spath, "w").write(state)
print(f"STATE={state}")
print(f"CHANGED={'yes' if state != prev else 'no'} (previous: {prev or 'none'})")
if state.startswith("SELL"):
    print("NEXT_AT=none")
else:
    nxt = max(t_close + pd.Timedelta(minutes=6), now.ceil("min") + pd.Timedelta(minutes=1))
    print(f"NEXT_AT={nxt:%Y-%m-%dT%H:%M:00}[America/New_York]")
