"""Intraday PREVIEW of the Momentum Confluence scan: appends today's partial bar
(from live quotes) to the daily data, projects full-day volume from the share of
volume normally done by now, and runs the same rules as scan.py.

Signals only count if they still hold at the CLOSE; this shows what is on track.

Usage: python3 research/preview.py snapshot.json [--save]
  --save (only with "_vol_share": 1.0, i.e. a snapshot taken after the close):
  also write today's bars into $TIQ_DATA/daily/, so tomorrow's scan has them.
snapshot.json: {"_date": "YYYY-MM-DD", "_vol_share": 0.21,
                "full": {SYM: [open, high, low, last, volume]}, "price_only": {SYM: last}}
"""
import json
import os
import shutil
import sys
import tempfile

import pandas as pd

snap = json.load(open(sys.argv[1]))
src = os.environ.get("TIQ_DATA", "/tmp/claude-0/s/729534763847/scratchpad/data")
tmp = tempfile.mkdtemp()
shutil.copytree(src, tmp, dirs_exist_ok=True)
day, share = snap["_date"], snap["_vol_share"]
last = pd.read_csv(f"{src}/daily/SPY.csv").date.max()
gap = (pd.Timestamp(day) - pd.Timestamp(last)).days
print(f"Stored daily data ends {last}" + (f"  WARNING: {gap} days before {day}; missing days distort the signals"
                                          if last < day and gap > 4 else ""))
for sym, v in {**snap["full"], **{k: [p, p, p, p, None] for k, p in snap["price_only"].items()}}.items():
    f = f"{tmp}/daily/{sym}.csv"
    d = pd.read_csv(f)
    d = d[d.date != day]
    o, h, l, c, vol = v
    d.loc[len(d)] = [day, o, h, l, c, (vol / share) if vol else float("nan")]
    d.to_csv(f, index=False)
if "--save" in sys.argv[2:]:
    if share != 1.0:
        sys.exit("--save needs a closing snapshot (_vol_share 1.0)")
    for sym in snap["full"]:
        shutil.copy(f"{tmp}/daily/{sym}.csv", f"{src}/daily/{sym}.csv")
    print(f"Saved {day} closing bars for {len(snap['full'])} symbols into {src}/daily/")
os.environ["TIQ_DATA"] = tmp
sys.path.insert(0, os.path.dirname(__file__))

import combo  # noqa: E402  (imports lib, which reads TIQ_DATA)
from lib import panel  # noqa: E402
from swing import S  # noqa: E402

data = combo.build(panel())
ts = pd.Timestamp(day)
spy = data["SPY"].loc[ts]
print(f"PREVIEW {day} (volume projected from {share:.0%} of a normal day)")
print(f"SPY {spy.close:.2f} vs 200d {spy.ltma:.2f} | 50d {spy.sma50:.2f} -> regime "
      f"{'UP' if spy.mkt_up else 'DOWN' if spy.mkt_dn else 'MIXED'}")
rows = []
for s, d in data.items():
    x = d.loc[ts]
    if x.rs < 0.7:
        continue
    today = [k for k in combo.COMPONENTS if bool(S(d, k)[0].fillna(False).loc[ts])]
    rows.append({"sym": s, "rs": round(x.rs, 2), "last": round(x.close, 2),
                 "fires_today": ",".join(today) or "-", "votes3": int(x.votes3),
                 "proj_vol_x": round(x.volume / x.vol50, 2) if x.volume == x.volume else None,
                 "QUALIFIES_IF_CLOSE_HERE": bool(x.votes_today >= 1 and x.votes3 >= 2 and x.mkt_up
                                                and x.volume > 1.5 * x.vol50),
                 "stop": round(x.close - 2 * x.atr, 2)})
pd.set_option("display.width", 200)
print(pd.DataFrame(rows).sort_values(["votes3", "rs"], ascending=False).to_string(index=False))
shutil.rmtree(tmp)
