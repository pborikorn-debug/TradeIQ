"""Watch an open 0DTE call/put on a stock or ETF with 5-minute bars.

Stop: a 5-minute close back across VWAP (the tested VWAP exit rule).
Also flags a partial-profit level, a second level, and the 3:50 PM ET time exit.
Usage: python3 research/pos_watch.py --sym QQQ --side call --tp1 679 --tp2 681.6 --state DIR < m5.json
Prints STATE=..., CHANGED=yes|no, NEXT_AT=<send_later time>|none.
"""
import argparse, json, os, sys
import pandas as pd
from odte_live import NY, both

ap = argparse.ArgumentParser()
for k in ("--sym", "--side", "--state"):
    ap.add_argument(k, required=True)
ap.add_argument("--since", default="09:30"); ap.add_argument("--tp1", type=float); ap.add_argument("--tp2", type=float); ap.add_argument("--now")
a = ap.parse_args()
os.makedirs(a.state, exist_ok=True)
now = pd.Timestamp(a.now, tz=NY) if a.now else pd.Timestamp.now(tz=NY)
day = now.date()
path = f"{a.state}/{a.sym}_m5_{day}.csv"
text = sys.stdin.read() if not sys.stdin.isatty() else ""
rows = [b for r in (json.loads(text).get("result", []) if text.strip() else []) if r.get("symbol") == a.sym for b in r["result"]]
new = pd.DataFrame(rows)
if len(new):
    new["time"] = pd.to_datetime(new.time, utc=True).dt.tz_convert(NY)
    for c in ("open", "high", "low", "close", "volume"):
        new[c] = pd.to_numeric(new[c])
    new = new[["time", "open", "high", "low", "close", "volume"]]
old = pd.read_csv(path) if os.path.exists(path) else pd.DataFrame()
if len(old):
    old["time"] = pd.to_datetime(old.time, utc=True).dt.tz_convert(NY)
g = pd.concat([old, new]) if len(new) else old
g = g[g.time.dt.date == day].drop_duplicates("time", keep="last").sort_values("time")
g = g[g.time + pd.Timedelta(minutes=5) <= now].reset_index(drop=True)
g.to_csv(path, index=False)
want = [pd.Timestamp(f"{day} 09:30", tz=NY) + pd.Timedelta(minutes=5 * i) for i in range(len(g))]
if list(g.time) != want or len(g) < min(int((now - want[0]).total_seconds() // 300) if want else 0, 78):
    print("WARNING: bars missing or not contiguous from 9:30: refetch with count 80")
s = 1 if a.side == "call" else -1
vw = (g.close * g.volume).cumsum() / g.volume.cumsum()
c, v, hi_day = g.close.iloc[-1], vw.iloc[-1], (g.high.max() if s > 0 else g.low.min())
last_close_t = g.time.iloc[-1] + pd.Timedelta(minutes=5)
print(f"{a.sym} last 5-min close {c:.2f} at {both(last_close_t)} | VWAP {v:.2f} | day {'high' if s > 0 else 'low'} {hi_day:.2f}")
state = "HOLD"
if s * (c - v) < 0:
    state = "STOP"; print(f"STOP: 5-min close {c:.2f} is {'below' if s > 0 else 'above'} VWAP {v:.2f}: sell.")
elif last_close_t >= pd.Timestamp(f"{day} 15:45", tz=NY):
    state = "TIME_EXIT"; print("TIME EXIT: sell before 3:50 PM ET.")
else:
    since = g[g.time >= pd.Timestamp(f"{day} {a.since}", tz=NY)]
    ext = since.high.max() if s > 0 else since.low.min()
    reached = [n for n, l in (("TP2", a.tp2), ("TP1", a.tp1)) if l is not None and len(since) and s * (ext - l) >= 0]
    if reached:
        state = "HOLD_" + reached[0]
    print(f"Stop: 5-min close {'below' if s > 0 else 'above'} VWAP (now {v:.2f}). "
          f"Levels: TP1 {a.tp1}, TP2 {a.tp2}. {'Reached ' + reached[0] + '.' if reached else ''}")
sp = f"{a.state}/{a.sym}_last_state_{day}.txt"
prev = open(sp).read().strip() if os.path.exists(sp) else ""
open(sp, "w").write(state)
print(f"STATE={state}\nCHANGED={'yes' if state != prev else 'no'} (previous: {prev or 'none'})")
if state in ("STOP", "TIME_EXIT"):
    print("NEXT_AT=none")
else:
    nxt = max(last_close_t + pd.Timedelta(minutes=6), now.ceil("min") + pd.Timedelta(minutes=1))
    print(f"NEXT_AT={nxt:%Y-%m-%dT%H:%M:00}[America/New_York]")
