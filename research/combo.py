"""Confluence ensemble: count how many momentum/breakout strategies fired on a
symbol in the last 3 days, then test thresholds, stops, exits and a few
pre-registered quality filters. In-sample vs out-of-sample shown for each.
"""
import pandas as pd

from lib import DATA, panel, simulate, stats
from swing import S

COMPONENTS = ["BO", "DON55", "HI52", "SQZ", "GAP", "EMAX", "MACD"]


def build(data):
    mom = pd.DataFrame({s: d.ret126 for s, d in data.items()}).rank(axis=1, ascending=False)
    for s, d in data.items():
        d["rs_mom_top"] = mom[s] <= 5
        fired = pd.DataFrame({k: S(d, k)[0].fillna(False).astype(int) for k in COMPONENTS})
        d["votes_today"] = fired.sum(axis=1)
        d["votes3"] = fired.rolling(3).max().sum(axis=1)      # distinct strategies in 3 days
    return data


def run(data, min_votes, stop_kind="2atr", exit_kind="trail3", extra=None):
    out = []
    for s, d in data.items():
        c, a = d.close, d.atr
        sig = (d.votes_today >= 1) & (d.votes3 >= min_votes) & d.mkt_up & (d.rs >= 0.7)
        if extra == "not_extended":
            sig &= (c - d.ema20) < 2.5 * a
        if extra == "vix<25":
            sig &= d.vix < 25
        if extra == "vol_surge":
            sig &= d.volume > 1.5 * d.vol50
        if extra == "rs90":
            sig &= d.rs >= 0.9
        stop = {"2atr": c - 2 * a, "1.5atr": c - 1.5 * a,
                "ll10": d.ll10 - 0.25 * a}[stop_kind]
        kw = {"2R": dict(target_r=2.0), "3R": dict(target_r=3.0),
              "trail3": dict(trail_atr=3.0), "trail2": dict(trail_atr=2.0),
              "scale": dict(target_r=2.0, scale=True, trail_atr=3.0)}[exit_kind]
        out += simulate(d, sig, 1, stop, max_hold=20, **kw)
    tr = pd.DataFrame(out)
    if len(tr):
        tr["strategy"] = f"COMBO{min_votes}"
    return tr


if __name__ == "__main__":
    pd.set_option("display.width", 200)
    data = build(panel())
    rows = []
    for v in (1, 2, 3):
        for stop in ("2atr", "1.5atr", "ll10"):
            for ex in ("2R", "3R", "trail3", "trail2", "scale"):
                rows.append({**stats(run(data, v, stop, ex), f"votes>={v}"), "stop": stop, "exit": ex})
    res = pd.DataFrame(rows)
    print(res.sort_values("OOS_R", ascending=False).head(15).to_string(index=False))
    print("\n--- votes>=2, 2atr stop, trail3: quality filters ---")
    rows = [{**stats(run(data, 2, "2atr", "trail3", x), x or "base")} for x in
            (None, "not_extended", "vix<25", "vol_surge", "rs90")]
    print(pd.DataFrame(rows).to_string(index=False))
    for v in (1, 2):
        tr = run(data, v, "2atr", "trail3")
        tr.to_pickle(f"{DATA}/combo{v}_trades.pkl")
