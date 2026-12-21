"""Consolidate Webull bar dumps (MCP tool-result JSON files) into clean CSVs.

Usage: python3 research/load_data.py <tool_results_dir> <out_dir>
Daily bars -> <out_dir>/daily/<SYM>.csv ; weekly -> <out_dir>/weekly/<SYM>.csv ;
SPY 5-minute RTH bars -> <out_dir>/SPY_5m.csv
"""
import glob, json, os, sys
import pandas as pd

src, out = sys.argv[1], sys.argv[2]
os.makedirs(f"{out}/daily", exist_ok=True)
os.makedirs(f"{out}/weekly", exist_ok=True)
daily, weekly, intraday = {}, {}, []
for f in sorted(glob.glob(f"{src}/mcp-Webull-get_stock_bars-*.txt")):
    try:
        d = json.loads(open(f).read())
    except Exception:
        continue
    for r in d.get("result", []):
        bars = r.get("result", [])
        if not bars:
            continue
        df = pd.DataFrame(bars)
        df["time"] = pd.to_datetime(df["time"], utc=True)
        for c in ["open", "high", "low", "close", "volume"]:
            df[c] = pd.to_numeric(df[c])
        if (df["trading_session"] == "RTH").any():
            intraday.append(df.assign(symbol=r["symbol"]))
        elif len(df) > 2 and df["time"].sort_values().diff().dt.days.median() > 3:
            weekly.setdefault(r["symbol"], []).append(df)
        else:
            daily.setdefault(r["symbol"], []).append(df)

for kind, store in (("daily", daily), ("weekly", weekly)):
    for sym, parts in store.items():
        df = pd.concat(parts)
        df["date"] = df["time"].dt.tz_convert("America/New_York").dt.date
        df = df.drop_duplicates("date").sort_values("date")
        df[["date", "open", "high", "low", "close", "volume"]].to_csv(f"{out}/{kind}/{sym}.csv", index=False)
    print(f"{kind}: {len(store)} symbols")

if intraday:
    df = pd.concat(intraday)
    df = df[df.symbol == "SPY"].drop_duplicates("time").sort_values("time")
    df["time"] = df["time"].dt.tz_convert("America/New_York")
    df[["time", "open", "high", "low", "close", "volume"]].to_csv(f"{out}/SPY_5m.csv", index=False)
    days = df["time"].dt.date.nunique()
    print(f"SPY 5m: {len(df)} bars, {days} days, {df.time.min()} -> {df.time.max()}")
