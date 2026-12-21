"""Shared helpers for the TradeIQ strategy research: data, indicators, trade
simulation on the underlying, and Black-Scholes option repricing.

No look-ahead: every signal and stop is computed from data up to the close of
the signal day; entries fill at the NEXT day's open.
"""
import math
import os

import numpy as np
import pandas as pd

DATA = os.environ.get("TIQ_DATA", "/tmp/claude-0/s/729534763847/scratchpad/data")
ETFS = {"SPY", "QQQ", "IWM", "DIA", "XLK", "XLF", "XLE", "XLV", "XLY", "XLI", "SMH",
        "XLC", "XLP", "XLU", "XLB", "GLD", "TLT"}
IS_END = pd.Timestamp("2024-06-30")          # in-sample / out-of-sample split
RATE = 0.04


# ───────────────────────── data ─────────────────────────
def symbols():
    return sorted(f[:-4] for f in os.listdir(f"{DATA}/daily"))


def _read(kind, sym):
    df = pd.read_csv(f"{DATA}/{kind}/{sym}.csv", parse_dates=["date"])
    return df.set_index("date").sort_index()


def load_vix(name="vix"):
    v = pd.read_csv(f"{DATA}/{name}.csv")
    v["DATE"] = pd.to_datetime(v["DATE"], format="%m/%d/%Y")
    return v.set_index("DATE").sort_index()


# ─────────────────────── indicators ───────────────────────
def _rsi(c, n):
    d = c.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    return 100 - 100 / (1 + up / dn.replace(0, np.nan))


def indicators(sym):
    d = _read("daily", sym)
    w = _read("weekly", sym)
    c, h, l = d.close, d.high, d.low
    d["sma5"] = c.rolling(5).mean()
    d["sma20"] = c.rolling(20).mean()
    d["sma50"] = c.rolling(50).mean()
    d["sma200"] = c.rolling(200).mean()
    for n in (10, 20, 50):
        d[f"ema{n}"] = c.ewm(span=n, adjust=False).mean()
    tr = pd.concat([h - l, (h - c.shift()).abs(), (l - c.shift()).abs()], axis=1).max(axis=1)
    d["atr"] = tr.ewm(alpha=1 / 14, adjust=False).mean()
    d["rsi14"], d["rsi2"] = _rsi(c, 14), _rsi(c, 2)
    d["vol50"] = d.volume.rolling(50).mean()
    lr = np.log(c).diff()
    d["hv20"] = lr.rolling(20).std() * math.sqrt(252)
    d["hv252"] = lr.rolling(252, min_periods=120).std() * math.sqrt(252)
    d["ret63"] = c / c.shift(63) - 1
    d["ret126"] = c / c.shift(126) - 1
    for n in (10, 20, 55):
        d[f"hh{n}"] = h.rolling(n).max().shift(1)      # prior n-day high
        d[f"ll{n}"] = l.rolling(n).min().shift(1)      # prior n-day low
    m = c.ewm(span=12, adjust=False).mean() - c.ewm(span=26, adjust=False).mean()
    d["macd"], d["macds"] = m, m.ewm(span=9, adjust=False).mean()
    sd = c.rolling(20).std()
    d["bbu"], d["bbl"] = d.sma20 + 2 * sd, d.sma20 - 2 * sd
    d["bbw_pct"] = (4 * sd / d.sma20).rolling(120).rank(pct=True)

    # weekly → daily, using only COMPLETED weeks (strictly before the day)
    w["sma40w"] = w.close.rolling(40).mean()
    w["hh52w"] = w.high.rolling(52).max()
    w["ll52w"] = w.low.rolling(52).min()
    m = pd.merge_asof(d.reset_index()[["date"]], w[["sma40w", "hh52w", "ll52w"]].reset_index()
                      .rename(columns={"date": "wdate"}), left_on="date", right_on="wdate",
                      direction="backward", allow_exact_matches=False).set_index("date")
    d["ltma"] = d.sma200.fillna(m.sma40w)                 # long-term trend line (200d ≈ 40w)
    d["hi52"] = np.fmax(m.hh52w, h.rolling(5).max().shift(1))
    d["lo52"] = np.fmin(m.ll52w, l.rolling(5).min().shift(1))
    d["sym"] = sym
    return d


def panel():
    """All symbols with indicators + market regime + cross-sectional RS rank."""
    data = {s: indicators(s) for s in symbols()}
    spy = data["SPY"]
    reg = pd.DataFrame(index=spy.index)
    reg["mkt_up"] = (spy.close > spy.ltma) & (spy.sma50 > spy.ltma)
    reg["mkt_dn"] = (spy.close < spy.ltma) & (spy.sma50 < spy.ltma)
    rs = pd.DataFrame({s: d.ret63 for s, d in data.items()}).rank(axis=1, pct=True)
    vix = load_vix()["CLOSE"].rename("vix")
    hv_spy = spy.hv252
    for s, d in data.items():
        d = d.join(reg).join(rs[s].rename("rs")).join(vix, how="left")
        d["vix"] = d.vix.ffill()
        # implied-vol model: VIX scaled by the stock's long-run vol relative to SPY
        ratio = (d.hv252 / hv_spy.reindex(d.index)).clip(0.6, 4.0).fillna(1.0)
        d["iv"] = (d.vix / 100 * ratio).clip(lower=0.12)
        data[s] = d
    return data


# ─────────────────────── trade simulation ───────────────────────
def simulate(d, sig, side, stop, exit_sig=None, target_r=None, max_hold=20,
             trail_atr=None, scale=False):
    """Walk the bars. sig/stop/exit_sig are aligned boolean/float Series.
    side=+1 long, -1 short. Returns list of trade dicts (legs merged by weight).
    scale=True: half off at target_r (stop → breakeven), rest rides exit_sig/trail.
    """
    o, h, l, c, atr = (d[k].values for k in ("open", "high", "low", "close", "atr"))
    sig, stop = sig.fillna(False).values, stop.values
    ex = exit_sig.fillna(False).values if exit_sig is not None else np.zeros(len(d), bool)
    idx, n, trades, t = d.index, len(d), [], 0
    while t < n - 1:
        if not sig[t] or not np.isfinite(stop[t]):
            t += 1
            continue
        e, st = o[t + 1], stop[t]
        R = (e - st) * side
        if R <= 0 or R > 0.25 * e:        # gapped through stop / absurd stop
            t += 1
            continue
        legs = [{"w": 0.5, "tgt": target_r}, {"w": 0.5, "tgt": None}] if scale else \
               [{"w": 1.0, "tgt": target_r}]
        for lg in legs:
            lg.update(st=st, done=False)
        best, last = e, t + 1
        for j in range(t + 1, min(t + 1 + max_hold, n)):
            last = j
            for lg in legs:
                if lg["done"]:
                    continue
                s_ = lg["st"]
                if trail_atr and j > t + 1:
                    tr_ = best - side * trail_atr * atr[j - 1]
                    s_ = max(s_, tr_) if side > 0 else min(s_, tr_)
                # stop first (conservative), gap-aware
                hit = l[j] <= s_ if side > 0 else h[j] >= s_
                if hit:
                    px = min(o[j], s_) if side > 0 else max(o[j], s_)
                    if j == t + 1:
                        px = s_
                    lg.update(done=True, px=px, j=j, why="stop")
                    continue
                if lg["tgt"]:
                    tp = e + side * lg["tgt"] * R
                    if (h[j] >= tp) if side > 0 else (l[j] <= tp):
                        px = max(o[j], tp) if side > 0 else min(o[j], tp)
                        lg.update(done=True, px=px, j=j, why="target")
                        if scale:      # runner's stop to breakeven
                            for other in legs:
                                if not other["done"]:
                                    other["st"] = e
                        continue
                if ex[j] and j + 1 < n:
                    lg.update(done=True, px=o[j + 1], j=j + 1, why="exit")
            if all(lg["done"] for lg in legs):
                break
            # trailing reference updated only after the bar is processed (no intrabar look-ahead)
            best = max(best, h[j]) if side > 0 else min(best, l[j])
        for lg in legs:
            if not lg["done"]:
                lg.update(done=True, px=c[last], j=last, why="time")
        jx = max(lg["j"] for lg in legs)
        px = sum(lg["w"] * lg["px"] for lg in legs)
        trades.append({
            "sym": d.sym.iloc[0], "side": side, "sig_date": idx[t], "entry_date": idx[t + 1],
            "exit_date": idx[jx], "entry": e, "stop": st, "exit": px,
            "R": side * (px - e) / R, "ret": side * (px - e) / e, "days": jx - t,
            "why": "+".join(sorted({lg["why"] for lg in legs})),
            "legs": [(idx[lg["j"]], lg["px"], lg["w"]) for lg in legs],
        })
        t = jx + 1 if jx > t else t + 1
    return trades


def stats(tr, label=""):
    if len(tr) == 0:
        return {"strategy": label, "n": 0}
    R, ret = tr.R, tr.ret
    pos, neg = R[R > 0].sum(), -R[R <= 0].sum()
    is_ = tr[tr.entry_date <= IS_END].R
    oos = tr[tr.entry_date > IS_END].R
    return {"strategy": label, "n": len(tr), "win%": round(100 * (R > 0).mean(), 1),
            "avgR": round(R.mean(), 3), "PF": round(pos / neg, 2) if neg else np.inf,
            "avg_mv%": round(100 * ret.mean(), 2), "days": round(tr.days.mean(), 1),
            "IS_R": round(is_.mean(), 3) if len(is_) else np.nan, "n_is": len(is_),
            "OOS_R": round(oos.mean(), 3) if len(oos) else np.nan, "n_oos": len(oos)}


# ─────────────────────── options math ───────────────────────
def ncdf(x):
    x = np.asarray(x, float)
    return 0.5 * (1 + np.vectorize(math.erf)(x / math.sqrt(2)))


def nppf(p):
    """Inverse normal CDF (Acklam)."""
    a = [-3.969683028665376e+01, 2.209460984245205e+02, -2.759285104469687e+02,
         1.383577518672690e+02, -3.066479806614716e+01, 2.506628277459239e+00]
    b = [-5.447609879822406e+01, 1.615858368580409e+02, -1.556989798598866e+02,
         6.680131188771802e+01, -1.328068155288572e+01]
    cc = [-7.784894002430293e-03, -3.223964580411365e-01, -2.400758277161838e+00,
          -2.549732539343734e+00, 4.374664141464968e+00, 2.938163982698783e+00]
    dd = [7.784695709041462e-03, 3.224671290700398e-01, 2.445134137142996e+00,
          3.754408661907416e+00]
    pl = 0.02425
    if p < pl:
        q = math.sqrt(-2 * math.log(p))
        return (((((cc[0]*q+cc[1])*q+cc[2])*q+cc[3])*q+cc[4])*q+cc[5]) / \
               ((((dd[0]*q+dd[1])*q+dd[2])*q+dd[3])*q+1)
    if p > 1 - pl:
        return -nppf(1 - p)
    q = p - 0.5
    r = q * q
    return (((((a[0]*r+a[1])*r+a[2])*r+a[3])*r+a[4])*r+a[5])*q / \
           (((((b[0]*r+b[1])*r+b[2])*r+b[3])*r+b[4])*r+1)


def bs(S, K, T, sigma, kind="call", r=RATE):
    S, K, T, sigma = (np.asarray(v, float) for v in (S, K, T, sigma))
    T = np.maximum(T, 1e-6)
    sq = sigma * np.sqrt(T)
    d1 = (np.log(S / K) + (r + 0.5 * sigma ** 2) * T) / sq
    d2 = d1 - sq
    if kind == "call":
        return S * ncdf(d1) - K * np.exp(-r * T) * ncdf(d2)
    return K * np.exp(-r * T) * ncdf(-d2) - S * ncdf(-d1)


def strike_for_delta(S, T, sigma, delta, kind="call", r=RATE):
    """Strike whose BS delta equals |delta| (call) or -|delta| (put)."""
    d1 = nppf(delta) if kind == "call" else -nppf(delta)
    return S * math.exp(-d1 * sigma * math.sqrt(T) + (r + 0.5 * sigma ** 2) * T)
