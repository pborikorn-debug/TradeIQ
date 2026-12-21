"""0DTE SPY strategy backtests on 5-minute bars (last ~6 months, 123 full days).

Option pricing: Black-Scholes in trading time (T = minutes left / (390*252)),
IV = same-day VIX1D opening value (known at 9:30, before any entry), held
constant through the day; the prior-day close (about 1.3x higher) is a sensitivity. Cost: $0.02/share each side (typical SPY 0DTE half-spread).
Returns are % of premium paid (buyers) or % of max risk (iron condor).
"""
import math

import numpy as np
import pandas as pd

from lib import DATA, bs, load_vix

SLIP = 0.02


def load(iv_source="open"):
    d = pd.read_csv(f"{DATA}/SPY_5m.csv")
    d["time"] = pd.to_datetime(d.time, utc=True).dt.tz_convert("America/New_York")
    d["day"] = d.time.dt.date
    d["hm"] = d.time.dt.strftime("%H:%M")
    full = d.groupby("day").size()
    d = d[d.day.isin(full[full == 78].index)]
    vx = load_vix("VIX1D")
    v1 = vx["CLOSE"]
    days = []
    prev_close = None
    for day, g in d.groupby("day"):
        g = g.reset_index(drop=True)
        ivp = v1[v1.index < pd.Timestamp(day)]
        iv = ivp.iloc[-1] / 100 if len(ivp) else np.nan
        if iv_source == "open" and pd.Timestamp(day) in vx.index:
            iv = vx.loc[pd.Timestamp(day), "OPEN"] / 100
        days.append((day, g, iv, prev_close))
        prev_close = g.close.iloc[-1]
    return days


def T_at(i):
    """Years to 16:00 at the CLOSE of bar i (bar i starts 9:30 + 5i min)."""
    return max(390 - 5 * (i + 1), 1) / (390 * 252)


def opt(S, K, i, iv, kind):
    return float(bs(S, K, T_at(i), iv, kind, r=0.0))


def trade(g, iv, i_in, kind, exit_fn, last=75):
    """Buy ATM `kind` at close of bar i_in; exit at first bar where exit_fn(j) True or `last`."""
    S0 = g.close[i_in]
    K = round(S0)
    p0 = opt(S0, K, i_in, iv, kind) + SLIP
    for j in range(i_in + 1, last + 1):
        if exit_fn(j):
            break
    p1 = max(opt(g.close[j], K, j, iv, kind) - SLIP, 0) if j < 77 else \
        max((g.close[j] - K) if kind == "call" else (K - g.close[j]), 0)
    return p1 / p0 - 1


def orb(g, iv, n_bars, target_mult=None):
    hi, lo = g.high[:n_bars].max(), g.low[:n_bars].min()
    mid, rng = (hi + lo) / 2, hi - lo
    for i in range(n_bars, 70):
        c = g.close[i]
        if c > hi or c < lo:
            kind, side = ("call", 1) if c > hi else ("put", -1)
            tgt = c + side * target_mult * rng if target_mult else None

            def ex(j):
                if side * (g.close[j] - mid) < 0:
                    return True
                return tgt is not None and side * (g.close[j] - tgt) >= 0
            return trade(g, iv, i, kind, ex)
    return None


def vwap_trend(g, iv):
    pv = (g.close * g.volume).cumsum() / g.volume.cumsum()
    i = 11                                   # 10:30 bar close
    c = g.close[i]
    if c > pv[i] and pv[i] > pv[5] and c > g.open[0]:
        return trade(g, iv, i, "call", lambda j: g.close[j] < pv[j])
    if c < pv[i] and pv[i] < pv[5] and c < g.open[0]:
        return trade(g, iv, i, "put", lambda j: g.close[j] > pv[j])
    return None


def last_hour_mom(g, iv, thresh=0.002):
    r30 = g.close[5] / g.open[0] - 1          # first 30 minutes
    if abs(r30) < thresh:
        return None
    i = 71                                   # 15:30 bar close... (bar 71 = 15:25-15:30)
    return trade(g, iv, i, "call" if r30 > 0 else "put", lambda j: False, last=76)


def gap_fade(g, iv, prev_close, thresh=0.004):
    if prev_close is None:
        return None
    gap = g.open[0] / prev_close - 1
    if abs(gap) < thresh:
        return None
    kind = "put" if gap > 0 else "call"
    side = -1 if gap > 0 else 1
    stop = g.high[0] if gap > 0 else g.low[0]
    return trade(g, iv, 0, kind,
                 lambda j: side * (g.close[j] - prev_close) >= 0 or -side * (g.close[j] - stop) > 0,
                 last=29)                    # out by 12:00


def iron_condor(g, iv, em_mult=1.0, wing=3.0, i_in=5):
    """Sell 0DTE iron condor at 10:00 with short strikes at +/- em_mult expected moves."""
    S = g.close[i_in]
    em = S * iv * math.sqrt(T_at(i_in))
    kc, kp = math.ceil(S + em_mult * em), math.floor(S - em_mult * em)
    credit = (opt(S, kc, i_in, iv, "call") - opt(S, kc + wing, i_in, iv, "call")
              + opt(S, kp, i_in, iv, "put") - opt(S, kp - wing, i_in, iv, "put")) - 4 * 0.01
    ST = g.close[77]
    loss = min(max(ST - kc, 0), wing) + min(max(kp - ST, 0), wing)
    risk = wing - credit
    return (credit - loss) / risk if risk > 0 else None


STRATS = {
    "ORB15 (stop at mid, hold)": lambda g, iv, pc: orb(g, iv, 3),
    "ORB15 (2x range target)": lambda g, iv, pc: orb(g, iv, 3, 2.0),
    "ORB30 (stop at mid, hold)": lambda g, iv, pc: orb(g, iv, 6),
    "ORB30 (2x range target)": lambda g, iv, pc: orb(g, iv, 6, 2.0),
    "VWAP trend @10:30": lambda g, iv, pc: vwap_trend(g, iv),
    "Last-30min momentum": lambda g, iv, pc: last_hour_mom(g, iv),
    "Gap fade": lambda g, iv, pc: gap_fade(g, iv, pc),
    "Iron condor 1.0 EM": lambda g, iv, pc: iron_condor(g, iv, 1.0),
    "Iron condor 1.5 EM": lambda g, iv, pc: iron_condor(g, iv, 1.5),
}


def boot_ci(r, n=4000, seed=1):
    rng = np.random.default_rng(seed)
    m = rng.choice(r, (n, len(r))).mean(axis=1)
    return np.percentile(m, 5), np.percentile(m, 95)


if __name__ == "__main__":
    pd.set_option("display.width", 200)
    days = load("open")
    alt = {x[0]: x[2] for x in load("prev_close")}
    print(f"{len(days)} full days {days[0][0]} -> {days[-1][0]}; "
          f"IV (VIX1D) median {np.nanmedian([x[2] for x in days]):.3f}")
    rows, saved = [], {}
    for name, fn in STRATS.items():
        for scale in ("open", "prev_close"):
            r = np.array([x for x in (fn(g, iv if scale == "open" else alt[day], pc)
                                      for day, g, iv, pc in days[1:]
                                      if np.isfinite(iv)) if x is not None])
            lo, hi = boot_ci(r)
            rows.append({"strategy": name, "iv": scale, "n": len(r),
                         "win%": round(100 * (r > 0).mean(), 1), "mean%": round(100 * r.mean(), 1),
                         "median%": round(100 * np.median(r), 1),
                         "avg_win%": round(100 * r[r > 0].mean(), 1) if (r > 0).any() else 0,
                         "avg_loss%": round(100 * r[r <= 0].mean(), 1),
                         "CI90_mean%": f"[{100 * lo:.0f}, {100 * hi:.0f}]"})
            if scale == "open":
                saved[name] = r
    pd.to_pickle(saved, f"{DATA}/odte_trades.pkl")
    print(pd.DataFrame(rows).to_string(index=False))


def trend_filtered():
    """Only take 0DTE buys in the direction of SPY's daily trend (prior close vs 20-day EMA)."""
    from lib import indicators
    spy = indicators("SPY")
    days = load("open")
    out = {}
    for name in ("ORB15 (stop at mid, hold)", "ORB15 (2x range target)", "VWAP trend @10:30"):
        rs = []
        for day, g, iv, pc in days[1:]:
            prior = spy[spy.index < pd.Timestamp(day)].iloc[-1]
            up = prior.close > prior.ema20
            r = STRATS[name](g, iv, pc)
            if r is None:
                continue
            # recover direction: re-run the entry rule cheaply by checking first breakout side
            kind_up = _direction(name, g)
            if kind_up is None or kind_up != up:
                continue
            rs.append(r)
        out[name + " + daily trend"] = np.array(rs)
    return out


def _direction(name, g):
    if name.startswith("ORB15"):
        hi, lo = g.high[:3].max(), g.low[:3].min()
        for i in range(3, 70):
            if g.close[i] > hi:
                return True
            if g.close[i] < lo:
                return False
        return None
    pv = (g.close * g.volume).cumsum() / g.volume.cumsum()
    return bool(g.close[11] > pv[11])
