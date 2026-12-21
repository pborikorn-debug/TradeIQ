"""Scan the latest bar of every symbol for the Momentum Confluence setup.

Refresh the data first (Webull daily + weekly bars -> research/load_data.py), then:
    python3 research/scan.py [YYYY-MM-DD]     # default: latest date in the data
Prints qualifying symbols with stop, trail, and a 45-DTE 0.5/0.7-delta call strike.
"""
import sys

import pandas as pd

import combo
from lib import bs, panel, strike_for_delta

COMPONENTS = combo.COMPONENTS

if __name__ == "__main__":
    data = combo.build(panel())
    asof = pd.Timestamp(sys.argv[1]) if len(sys.argv) > 1 else max(d.index[-1] for d in data.values())
    spy = data["SPY"].loc[:asof].iloc[-1]
    print(f"As of {asof.date()} | SPY regime: {'UP' if spy.mkt_up else 'DOWN' if spy.mkt_dn else 'MIXED'}"
          f" | VIX {spy.vix:.1f}")
    rows = []
    for s, d in data.items():
        if asof not in d.index:
            continue
        x = d.loc[asof]
        ok = (x.votes_today >= 1 and x.votes3 >= 2 and x.mkt_up and x.rs >= 0.7
              and x.volume > 1.5 * x.vol50)
        if not ok:
            continue
        T = 45 / 365
        k7 = strike_for_delta(x.close, T, x.iv, 0.7)
        k5 = strike_for_delta(x.close, T, x.iv, 0.5)
        rows.append({"sym": s, "close": round(x.close, 2), "votes3": int(x.votes3),
                     "rs_pct": round(100 * x.rs), "vol_x": round(x.volume / x.vol50, 1),
                     "stop(-2ATR)": round(x.close - 2 * x.atr, 2), "ATR": round(x.atr, 2),
                     "model_IV": round(x.iv, 2), "45D 0.7Δ K": round(k7, 1),
                     "est_prem": round(float(bs(x.close, k7, T, x.iv)), 2), "45D 0.5Δ K": round(k5, 1)})
    if rows:
        print(pd.DataFrame(rows).sort_values("votes3", ascending=False).to_string(index=False))
    else:
        print("No Momentum Confluence signals on this date.")
