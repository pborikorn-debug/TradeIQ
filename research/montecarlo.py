"""Account-level simulations: what each sizing level does to an account.

A) Historical replay of the swing combo (real dates, overlapping positions,
   each new trade gets f x current equity in premium if cash allows).
B) Bootstrap Monte Carlo: 10,000 one-year paths drawing trades with replacement
   at the observed trade frequency, compounding f x equity per trade.
   'haircut' subtracts 5 points of premium per trade for unmodeled costs
   (earnings IV crush, wider real spreads, worse fills).
"""
import numpy as np
import pandas as pd

from lib import DATA, panel, strike_for_delta
import combo
from options import price_trades

FRACS = [0.02, 0.05, 0.10, 0.20, 0.30]
RNG = np.random.default_rng(7)


def kelly(r):
    fs = np.linspace(0.005, 0.6, 120)
    g = [np.mean(np.log1p(np.maximum(f * r, -0.999))) for f in fs]
    return fs[int(np.argmax(g))]


def mc(r, per_year, f, years=1, paths=10000, haircut=0.0):
    r = np.asarray(r) - haircut
    n = int(per_year * years)
    draws = RNG.choice(r, (paths, n))
    eq = np.cumprod(1 + f * np.maximum(draws, -1.0), axis=1)
    end = eq[:, -1]
    peak = np.maximum.accumulate(np.concatenate([np.ones((paths, 1)), eq], axis=1), axis=1)
    mdd = (1 - np.concatenate([np.ones((paths, 1)), eq], axis=1) / peak).max(axis=1)
    return {"f": f"{int(f * 100)}%", "median_end": round(float(np.median(end)), 2),
            "p10_end": round(float(np.percentile(end, 10)), 2),
            "p90_end": round(float(np.percentile(end, 90)), 2),
            "P(lose>50%)": f"{100 * (end < 0.5).mean():.0f}%",
            "P(DD>50%)": f"{100 * (mdd > 0.5).mean():.0f}%",
            "P(blown<25%)": f"{100 * (end < 0.25).mean():.0f}%",
            "P(double)": f"{100 * (end >= 2).mean():.0f}%"}


def replay(tr, f, max_pos=5):
    """Chronological replay with overlapping positions and a cash constraint."""
    ev = []
    for t in tr.itertuples():
        ev.append((t.entry_date, 1, t.Index))
        ev.append((t.exit_date, 0, t.Index))
    ev.sort(key=lambda x: (x[0], x[1]))           # exits before entries on the same day
    cash, open_, eq_hist = 1.0, {}, []
    for dt, kind, i in ev:
        if kind == 1:
            eq = cash + sum(open_.values())
            stake = f * eq
            if len(open_) < max_pos and cash >= stake and eq > 0.01:
                cash -= stake
                open_[i] = stake
        elif i in open_:
            cash += open_.pop(i) * (1 + tr.opt_ret[i])
        eq_hist.append(cash + sum(open_.values()))
    eq = np.array(eq_hist)
    peak = np.maximum.accumulate(eq)
    years = (tr.exit_date.max() - tr.entry_date.min()).days / 365
    return {"f": f"{int(f * 100)}%", "end_equity": round(eq[-1], 2),
            "CAGR": f"{100 * (eq[-1] ** (1 / years) - 1):.0f}%",
            "max_DD": f"{100 * (1 - eq / peak).max():.0f}%"}


if __name__ == "__main__":
    pd.set_option("display.width", 200)
    data = combo.build(panel())
    tr = combo.run(data, 2, "2atr", "trail3", "vol_surge").reset_index(drop=True)
    years = (tr.entry_date.max() - tr.entry_date.min()).days / 365
    per_year = len(tr) / years
    odte = pd.read_pickle(f"{DATA}/odte_trades.pkl")

    books = {}
    for dte, dl in ((45, 0.7), (45, 0.5), (30, 0.3), (60, 0.3)):
        books[f"Swing combo {dte}DTE {dl}Δ"] = (price_trades(tr, data, dte, dl), per_year)
    books["0DTE ORB15+trend"] = (odte["ORB15 (stop at mid, hold) + daily trend"], 120)
    books["0DTE VWAP+trend"] = (odte["VWAP trend @10:30 + daily trend"], 88)
    books["0DTE iron condor 1EM"] = (odte["Iron condor 1.0 EM"], 250)

    print(f"Swing combo: {len(tr)} trades over {years:.1f} yrs = {per_year:.0f}/yr\n")
    print("=== Per-trade stats and growth-optimal (Kelly) fraction of equity per trade ===")
    for k, (r, py) in books.items():
        r = np.asarray(r)
        print(f"{k:28s} n={len(r):3d} win={100 * (r > 0).mean():4.1f}% mean={100 * r.mean():+6.1f}% "
              f"median={100 * np.median(r):+6.1f}%  Kelly f*={100 * kelly(r):4.1f}%  "
              f"half-Kelly={50 * kelly(r):4.1f}%  (with 5pt haircut f*={100 * kelly(r - 0.05):4.1f}%)")

    print("\n=== A) Historical replay, swing combo, real dates & overlapping positions ===")
    for dte, dl in ((45, 0.7), (30, 0.3)):
        tr["opt_ret"] = price_trades(tr, data, dte, dl)
        rows = [replay(tr, f) for f in FRACS]
        print(f"-- {dte}DTE {dl}Δ --")
        print(pd.DataFrame(rows).to_string(index=False))

    print("\n=== B) 1-year Monte Carlo (10,000 paths), equity multiple of starting account ===")
    for k in ("Swing combo 45DTE 0.7Δ", "Swing combo 30DTE 0.3Δ", "0DTE ORB15+trend"):
        r, py = books[k]
        for hc in (0.0, 0.05):
            rows = [mc(r, py, f, haircut=hc) for f in FRACS]
            print(f"-- {k}, haircut {int(hc * 100)}pt --")
            print(pd.DataFrame(rows).to_string(index=False))

    print("\n=== Mixed book you described: swing 45DTE 0.7Δ (~56/yr) + 1 ORB15+trend 0DTE per week ===")
    sw, _ = books["Swing combo 45DTE 0.7Δ"]
    od, _ = books["0DTE ORB15+trend"]
    mix = np.concatenate([np.asarray(sw), RNG.choice(od, int(len(sw) * 50 / per_year))])
    for hc in (0.0, 0.05):
        print(f"-- haircut {int(hc * 100)}pt --")
        print(pd.DataFrame([mc(mix, per_year + 50, f, haircut=hc) for f in FRACS]).to_string(index=False))


def block_mc(tr, f, max_pos=5, years=1, paths=10000, haircut=0.0, seed=11):
    """Resample whole calendar months of real trades (keeps same-month correlation).
    Within a month, up to max_pos trades are all live together at f x month-start equity."""
    rng = np.random.default_rng(seed)
    tr = tr.sort_values("entry_date")
    months = [g.opt_ret.values[:max_pos] - haircut
              for _, g in tr.groupby(tr.entry_date.dt.to_period("M"))]
    all_months = pd.period_range(tr.entry_date.min(), tr.entry_date.max(), freq="M")
    n_empty = len(all_months) - len(months)
    months += [np.array([])] * n_empty
    mret = np.array([f * np.maximum(m, -1).sum() for m in months])
    draws = rng.choice(mret, (paths, 12 * years))
    eq = np.cumprod(np.maximum(1 + draws, 0), axis=1)
    peak = np.maximum.accumulate(np.concatenate([np.ones((paths, 1)), eq], 1), 1)
    mdd = (1 - np.concatenate([np.ones((paths, 1)), eq], 1) / peak).max(1)
    end = eq[:, -1]
    return {"f": f"{f:.0%}", "max_open": max_pos, "median": round(float(np.median(end)), 2),
            "p10": round(float(np.percentile(end, 10)), 2), "p90": round(float(np.percentile(end, 90)), 2),
            "P(DD>50%)": f"{(mdd > .5).mean():.0%}", "P(end<0.5)": f"{(end < .5).mean():.0%}",
            "P(double)": f"{(end >= 2).mean():.0%}"}
