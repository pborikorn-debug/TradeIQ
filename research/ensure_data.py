"""Keep the live scans' data in place: the cloud machine can be wiped between runs.

Usage: python3 research/ensure_data.py        (reads TIQ_DATA like the other scripts)
- Refreshes $TIQ_DATA/vix.csv from CBOE's public VIX history (keeps the old file
  if the download fails).
- Any daily/ or weekly/ CSV that is missing is rebuilt with load_data.py from the
  Webull bar dumps (MCP tool-result files) found on this machine. Existing CSVs are
  left alone, so days added by preview.py --save are kept.
- If dumps are still needed, prints NEED_DUMPS and the six Webull calls to make;
  make them, then run this again.
Prints DATA_OK when everything the scans read is present.
"""
import glob
import os
import shutil
import subprocess
import sys
import tempfile

STOCKS = ("AAPL,ADBE,AMD,AMZN,AVGO,BA,BAC,CAT,COIN,COST,CRM,CVX,DIS,GOOGL,GS,HD,INTC,JPM,KO,LLY,"
          "MA,META,MRVL,MSFT,MU,NFLX,NKE,NVDA,ORCL,PEP,PFE,PLTR,QCOM,SHOP,TSLA,UBER,UNH,V,WMT,XOM").split(",")
ETFS = "DIA,GLD,IWM,QQQ,SMH,SPY,TLT,XLB,XLC,XLE,XLF,XLI,XLK,XLP,XLU,XLV,XLY".split(",")
BATCHES = [("US_STOCK", STOCKS[:20]), ("US_STOCK", STOCKS[20:]), ("US_ETF", ETFS)]
DATA = os.environ.get("TIQ_DATA", "/tmp/claude-0/s/729534763847/scratchpad/data")
VIX_URL = "https://cdn.cboe.com/api/global/us_indices/daily_prices/VIX_History.csv"
HERE = os.path.dirname(os.path.abspath(__file__))


def missing():
    return [(kind, s) for kind in ("daily", "weekly") for s in STOCKS + ETFS
            if not os.path.exists(f"{DATA}/{kind}/{s}.csv")]


def refresh_vix():
    os.makedirs(DATA, exist_ok=True)
    new = f"{DATA}/vix.csv.new"
    r = subprocess.run(["curl", "-sSLf", "--max-time", "60", "-o", new, VIX_URL])
    ok = r.returncode == 0 and os.path.exists(new) and os.path.getsize(new) > 100_000 \
        and open(new).readline().startswith("DATE")
    if ok:
        os.replace(new, f"{DATA}/vix.csv")
    elif os.path.exists(new):
        os.remove(new)
    if not os.path.exists(f"{DATA}/vix.csv"):
        sys.exit("VIX_MISSING: could not download " + VIX_URL)
    last = open(f"{DATA}/vix.csv").read().strip().splitlines()[-1].split(",")[0]
    print(f"VIX {'refreshed' if ok else 'download failed, kept old file'}; last day {last}")


def rebuild(gaps):
    dumps = sorted({os.path.dirname(f) for f in
                    glob.glob("/root/.claude/projects/*/*/tool-results/mcp-Webull-get_stock_bars-*.txt")})
    for src in dumps:
        tmp = tempfile.mkdtemp()
        subprocess.run([sys.executable, f"{HERE}/load_data.py", src, tmp], capture_output=True)
        for kind, s in gaps:
            f = f"{tmp}/{kind}/{s}.csv"
            if os.path.exists(f) and not os.path.exists(f"{DATA}/{kind}/{s}.csv"):
                os.makedirs(f"{DATA}/{kind}", exist_ok=True)
                shutil.copy(f, f"{DATA}/{kind}/{s}.csv")
        shutil.rmtree(tmp)
        gaps = missing()
    return gaps


if __name__ == "__main__":
    refresh_vix()
    gaps = missing()
    if gaps:
        print(f"{len(gaps)} price files missing; rebuilding from Webull dumps")
        gaps = rebuild(gaps)
    if gaps:
        print("NEED_DUMPS: " + " ".join(f"{k}/{s}" for k, s in gaps[:10]) + (" ..." if len(gaps) > 10 else ""))
        print("Make these Webull get_stock_bars calls (real_time_required false), then rerun:")
        for cat, syms in BATCHES:
            for span, n in (("D", 1200), ("W", 300)):
                print(f"  category {cat}, timespan {span}, count {n}, symbols {','.join(syms)}")
        sys.exit(1)
    print(f"DATA_OK: {len(STOCKS + ETFS)} symbols, daily SPY ends "
          f"{open(f'{DATA}/daily/SPY.csv').read().strip().splitlines()[-1].split(',')[0]}")
