"""Backtest swing-trade strategy families on 57 liquid US stocks/ETFs (daily bars,
Dec 2021 - Dec 2026). Results are measured on the underlying in R-multiples
(R = entry - initial stop). Trades are saved for the option-repricing step.

Usage: python3 research/swing.py            -> prints tables, writes trades.pkl
"""
import random

import numpy as np
import pandas as pd

from lib import DATA, panel, simulate, stats

pd.set_option("display.width", 200)
pd.set_option("display.max_columns", 30)


def S(d, name):
    """Return (sig, stop, exit_sig, side, max_hold) for a strategy on one symbol."""
    c, h, l, o, a = d.close, d.high, d.low, d.open, d.atr
    up_trend = (c > d.sma50) & (d.sma50 > d.sma50.shift(10)) & (d.ema20 > d.sma50) & (c > d.ltma)
    dn_trend = (c < d.sma50) & (d.sma50 < d.sma50.shift(10)) & (d.ema20 < d.sma50) & (c < d.ltma)
    if name == "TP":        # trend pullback to 20EMA/50SMA, RSI cools, close > prior high
        sig = (up_trend & (l.rolling(3).min() <= d.ema20 + 0.25 * a)
               & (l.rolling(3).min() >= d.sma50 - a) & (d.rsi14.rolling(3).min().between(35, 50))
               & (c > h.shift()))
        return sig, l.rolling(5).min() - 0.25 * a, c < d.sma50, 1, 20
    if name == "BO":        # tight 20d base near 52w high, volume breakout
        base = (d.hh20 - d.ll20) / c <= 0.15
        sig = base & (c >= 0.95 * d.hi52) & (c > d.hh20) & (d.volume > 1.5 * d.vol50)
        return sig, (d.hh20 + d.ll20) / 2 - 0.25 * a, c < d.ema10, 1, 20
    if name == "DON55":     # turtle-style 55-day breakout
        return c > d.hh55, c - 2 * a, c < d.ll20, 1, 20
    if name == "EMAX":      # 20/50 EMA golden cross
        sig = (d.ema20 > d.ema50) & (d.ema20.shift() <= d.ema50.shift())
        return sig, c - 2 * a, d.ema20 < d.ema50, 1, 20
    if name == "MACD":      # MACD signal-line cross in a long-term uptrend
        sig = (d.macd > d.macds) & (d.macd.shift() <= d.macds.shift()) & (c > d.ltma)
        return sig, c - 2 * a, d.macd < d.macds, 1, 20
    if name == "RSI2":      # Connors RSI(2) dip-buy above the 200-day
        return (c > d.ltma) & (d.rsi2 < 10), c - 2.5 * a, c > d.sma5, 1, 10
    if name == "SQZ":       # Bollinger squeeze → upside expansion
        sig = (d.bbw_pct.rolling(5).min() <= 0.10) & (c > d.bbu) & (c > d.ltma)
        return sig, d.sma20 - 0.5 * a, c < d.sma20, 1, 20
    if name == "HI52":      # fresh 52-week high with top-30% relative strength
        return (c > d.hi52) & (d.rs >= 0.7), c - 2 * a, c < d.ema20, 1, 20
    if name == "GAP":       # gap-and-go (earnings/news gap proxy), strong close
        rng = (h - l).replace(0, np.nan)
        sig = ((o / c.shift() - 1) > 0.03) & (d.volume > 2 * d.vol50) & (c > o) & ((c - l) / rng >= 0.7)
        return sig, l - 0.1 * a, c < d.ema10, 1, 20
    if name == "MOM":       # monthly top-momentum rotation (signal on last day of month)
        last_day = pd.Series(d.index.to_period("M"), index=d.index)
        eom = last_day != last_day.shift(-1)
        return eom & (d.rs_mom_top) & (c > d.ltma), c - 2.5 * a, None, 1, 21
    # ── bearish mirrors (put trades) ──
    if name == "TP_S":
        sig = (dn_trend & (h.rolling(3).max() >= d.ema20 - 0.25 * a)
               & (h.rolling(3).max() <= d.sma50 + a) & (d.rsi14.rolling(3).max().between(50, 65))
               & (c < l.shift()))
        return sig, h.rolling(5).max() + 0.25 * a, c > d.sma50, -1, 20
    if name == "DON55_S":
        return c < d.ll55, c + 2 * a, c > d.hh20, -1, 20
    if name == "EMAX_S":
        sig = (d.ema20 < d.ema50) & (d.ema20.shift() >= d.ema50.shift())
        return sig, c + 2 * a, d.ema20 > d.ema50, -1, 20
    if name == "MACD_S":
        sig = (d.macd < d.macds) & (d.macd.shift() >= d.macds.shift()) & (c < d.ltma)
        return sig, c + 2 * a, d.macd > d.macds, -1, 20
    if name == "RSI2_S":    # overbought fade below the 200-day
        return (c < d.ltma) & (d.rsi2 > 90), c + 2.5 * a, c < d.sma5, -1, 10
    if name == "RANDOM":    # baseline: random long entries, 2-ATR stop
        rng = np.random.default_rng(sum(map(ord, d.sym.iloc[0])))
        return pd.Series(rng.random(len(d)) < 0.03, index=d.index), c - 2 * a, None, 1, 20
    raise KeyError(name)


LONGS = ["TP", "BO", "DON55", "EMAX", "MACD", "RSI2", "SQZ", "HI52", "GAP", "MOM", "RANDOM"]
SHORTS = ["TP_S", "DON55_S", "EMAX_S", "MACD_S", "RSI2_S"]
EXITS = {  # name -> simulate kwargs
    "2R": dict(target_r=2.0),
    "trail3": dict(trail_atr=3.0),
    "native": dict(native=True),
    "scale": dict(target_r=2.0, scale=True, native=True),
}


def run(data, name, exit_name, filt="none"):
    out = []
    for sym, d in data.items():
        sig, stop, ex, side, mh = S(d, name)
        if filt in ("regime", "regime+rs"):
            sig = sig & (d.mkt_up if side > 0 else d.mkt_dn)
        if filt == "regime+rs":
            sig = sig & ((d.rs >= 0.7) if side > 0 else (d.rs <= 0.3))
        kw = dict(EXITS[exit_name])
        native = kw.pop("native", False)
        out += simulate(d, sig, side, stop, exit_sig=ex if native else None, max_hold=mh, **kw)
    tr = pd.DataFrame(out)
    if len(tr):
        tr["strategy"], tr["exit_rule"], tr["filter"] = name, exit_name, filt
    return tr


if __name__ == "__main__":
    data = panel()
    # cross-sectional 126-day momentum top-5 flag for MOM
    mom = pd.DataFrame({s: d.ret126 for s, d in data.items()}).rank(axis=1, ascending=False)
    for s, d in data.items():
        d["rs_mom_top"] = mom[s] <= 5

    rows, all_trades = [], []
    for name in LONGS + SHORTS:
        for ex in EXITS:
            if name in ("MOM", "RANDOM") and ex != "2R":
                continue
            for filt in ("none", "regime", "regime+rs"):
                tr = run(data, name, ex, filt)
                rows.append({**stats(tr, name), "exit": ex, "filter": filt})
                if len(tr):
                    all_trades.append(tr)
    res = pd.DataFrame(rows)
    cols = ["strategy", "exit", "filter", "n", "win%", "avgR", "PF", "avg_mv%", "days",
            "IS_R", "n_is", "OOS_R", "n_oos"]
    res = res[cols]
    res.to_csv(f"{DATA}/swing_results.csv", index=False)
    pd.concat(all_trades).to_pickle(f"{DATA}/swing_trades.pkl")

    print("=== Best exit+filter per strategy (ranked by OOS expectancy, min 30 OOS trades) ===")
    ok = res[(res.n_oos >= 30)]
    best = ok.sort_values("OOS_R", ascending=False).groupby("strategy").head(1)
    print(best.sort_values("OOS_R", ascending=False).to_string(index=False))
    print("\n=== Every strategy, filter=none vs regime, exit=2R ===")
    print(res[(res.exit == "2R") & (res["filter"] != "regime+rs")].to_string(index=False))
