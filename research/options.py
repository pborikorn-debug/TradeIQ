"""Reprice every swing trade as an option position with Black-Scholes.

Implied vol model: VIX (that day) x the stock's 1-year realized vol / SPY's
1-year realized vol, floored at 12%. IV is re-read on the exit date, so vol
crush/expansion from market moves is captured (earnings-specific IV crush is not).
Costs: crossing half the bid/ask on entry and exit (1.5% of premium for ETFs,
3% for stocks, minimum $0.02/share).

Usage: python3 research/options.py  -> table; writes opt_<strategy>.pkl
"""
import numpy as np
import pandas as pd

import combo
from lib import DATA, ETFS, bs, panel, stats, strike_for_delta
from swing import run as swing_run

CONFIGS = [(dte, dl) for dte in (30, 45, 60) for dl in (0.8, 0.7, 0.5, 0.3)]


def _slip(p, sym):
    return np.maximum(p * (0.015 if sym in ETFS else 0.03), 0.02)


def price_trades(tr, data, dte, delta, spread=False):
    rets = []
    for t in tr.itertuples():
        d = data[t.sym]
        kind = "call" if t.side > 0 else "put"
        S0, iv0, T0 = t.entry, d.iv.loc[t.sig_date], dte / 365
        K = strike_for_delta(S0, T0, iv0, delta, kind)
        p0 = float(bs(S0, K, T0, iv0, kind))
        if spread:   # short strike at the 2R target (min 1 ATR away)
            tgt = t.entry + t.side * 2 * abs(t.entry - t.stop)
            atr = d.atr.loc[t.sig_date]
            K2 = max(tgt, K + atr) if kind == "call" else min(tgt, K - atr)
            p0 -= float(bs(S0, K2, T0, iv0, kind))
        cost = p0 + _slip(p0, t.sym) * (2 if spread else 1)
        val = 0.0
        for (dt, px, w) in t.legs:
            T1 = max(T0 - (dt - t.entry_date).days / 365, 1 / 365)
            iv1 = d.iv.loc[dt]
            p1 = float(bs(px, K, T1, iv1, kind))
            if spread:
                p1 -= float(bs(px, K2, T1, iv1, kind))
            val += w * max(p1 - _slip(p1, t.sym) * (2 if spread else 1), 0)
        rets.append(val / cost - 1)
    return np.array(rets)


def summarize(r, label, dates):
    is_ = r[dates <= pd.Timestamp("2024-06-30")]
    oos = r[dates > pd.Timestamp("2024-06-30")]
    return {"strategy": label, "n": len(r), "win%": round(100 * (r > 0).mean(), 1),
            "mean%": round(100 * r.mean(), 1), "median%": round(100 * np.median(r), 1),
            "avg_win%": round(100 * r[r > 0].mean(), 1), "avg_loss%": round(100 * r[r <= 0].mean(), 1),
            "worst%": round(100 * r.min(), 1), "IS_mean%": round(100 * is_.mean(), 1),
            "OOS_mean%": round(100 * oos.mean(), 1)}


def candidate_trades(data):
    cdata = combo.build(data)
    out = {
        "DON55 (regime+RS, native)": swing_run(cdata, "DON55", "native", "regime+rs"),
        "BO (regime+RS, 2R)": swing_run(cdata, "BO", "2R", "regime+rs"),
        "HI52 (2R)": swing_run(cdata, "HI52", "2R", "none"),
        "MOM (regime+RS)": swing_run(cdata, "MOM", "2R", "regime+rs"),
        "SQZ (regime+RS, native)": swing_run(cdata, "SQZ", "native", "regime+rs"),
        "TP pullback (old Setup A)": swing_run(cdata, "TP", "2R", "regime"),
        "COMBO votes>=2 (trail3)": combo.run(cdata, 2, "2atr", "trail3"),
        "COMBO votes>=2 + volume (trail3)": combo.run(cdata, 2, "2atr", "trail3", "vol_surge"),
        "COMBO votes>=2 + volume (2R)": combo.run(cdata, 2, "2atr", "2R", "vol_surge"),
    }
    return cdata, out


if __name__ == "__main__":
    pd.set_option("display.width", 220)
    data, cands = candidate_trades(panel())
    rows, saved = [], {}
    for name, tr in cands.items():
        tr = tr.reset_index(drop=True)
        st = stats(tr, name)
        best = None
        for dte, dl in CONFIGS:
            r = price_trades(tr, data, dte, dl)
            row = {**summarize(r, name, tr.entry_date), "dte": dte, "delta": dl,
                   "stock_R": st["avgR"]}
            rows.append(row)
            if best is None or row["mean%"] > best[0]:
                best = (row["mean%"], dte, dl, r)
        r = price_trades(tr, data, 45, 0.6, spread=True)
        rows.append({**summarize(r, name, tr.entry_date), "dte": 45, "delta": "0.6 spread",
                     "stock_R": st["avgR"]})
        tr["opt_ret"] = best[3]
        tr.attrs["cfg"] = (best[1], best[2])
        saved[name] = tr
    pd.to_pickle(saved, f"{DATA}/option_trades.pkl")
    res = pd.DataFrame(rows)
    res.to_csv(f"{DATA}/option_results.csv", index=False)
    cols = ["strategy", "dte", "delta", "n", "win%", "mean%", "median%", "avg_win%",
            "avg_loss%", "IS_mean%", "OOS_mean%", "stock_R"]
    print("=== Best option structure per strategy ===")
    print(res.sort_values("mean%", ascending=False).groupby("strategy").head(1)[cols]
          .to_string(index=False))
    print("\n=== Structure comparison for the top combo ===")
    print(res[res.strategy == "COMBO votes>=2 + volume (trail3)"][cols].to_string(index=False))
