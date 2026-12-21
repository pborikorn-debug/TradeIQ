# Strategy Research Results (run 2026-12-21)

## What was tested

| Item | Detail |
|---|---|
| Universe | 57 liquid US names: 17 ETFs (SPY, QQQ, IWM, sector ETFs, GLD, TLT) and 40 large-cap stocks |
| Swing data | Webull daily bars, Dec 2021 – Dec 18 2026 (the API's 5-year limit), plus weekly bars from Mar 2021 for long-term trend |
| 0DTE data | Webull SPY 5-minute bars, 123 full sessions (Jun 25 – Dec 18 2026; the API's 180-day limit) |
| Volatility | Cboe VIX, VIX1D and VIX9D history |
| Execution | Signal on the close, fill at the **next day's open**. Stops are gap-aware: if both the stop and target are hit in one bar, the stop is assumed hit first |
| Split | In-sample (IS) is up to 2024-06-30; out-of-sample (OOS) is after that |
| Options | Black-Scholes pricing. IV = VIX × (the stock's 1-year realized vol ÷ SPY's), re-read on the exit day. Costs: half the bid/ask spread on entry and on exit (1.5% for ETFs, 3% for stocks, minimum $0.02) |
| 0DTE pricing | IV = that day's VIX1D opening value, which ran about 1.3× realized intraday vol. The prior-day close (about 1.7×) was run as a sensitivity check |

**How to read the tables.**
- **R** = the distance from entry to the initial stop. +0.30R means each trade made 30% of the amount risked, on average.
- **Option %** = the return on the premium paid.

## 1. Single strategies (stock level, best exit and filter for each)

| Strategy | Trades | Win % | Avg R | PF | IS R | OOS R |
|---|---|---|---|---|---|---|
| **55-day breakout** (with market trend + RS filters, native exit) | 583 | 44 | **+0.33** | 1.61 | +0.39 | +0.28 |
| **Monthly momentum rotation** (top 5, filtered) | 156 | 47 | +0.23 | 1.52 | +0.05 | +0.35 |
| **Base breakout** (filtered, 2R target) | 179 | **58** | +0.20 | 1.67 | +0.13 | +0.26 |
| **Bollinger squeeze breakout** (filtered) | 196 | 44 | +0.21 | 1.56 | +0.17 | +0.24 |
| **New 52-week high** | 553 | 46 | +0.21 | 1.40 | +0.23 | +0.19 |
| **Gap-and-go** | 125 | 43 | +0.20 | 1.37 | +0.17 | +0.22 |
| MACD cross (filtered) | 527 | 40 | +0.15 | 1.45 | +0.09 | +0.20 |
| RSI(2) dip-buy | 1818 | 51 | +0.09 | 1.29 | +0.06 | +0.12 |
| **Old Setup A: 20-EMA pullback** | 607 | 42 | +0.08 | 1.14 | +0.28 | **−0.03** |
| *Random entries (baseline)* | 1563 | 43 | +0.06 | 1.11 | +0.03 | +0.10 |
| *Random entries + market trend + RS filters* | 352 | 46 | +0.18 | 1.35 | +0.31 | +0.10 |
| Bearish: pullback short | 451 | 34 | −0.14 | 0.79 | −0.07 | −0.22 |
| Bearish: 55-day breakdown | 737 | 34 | −0.22 | 0.65 | −0.25 | −0.20 |
| Bearish: MACD cross down | 963 | 34 | −0.07 | 0.84 | +0.04 | −0.20 |

What this shows:
- **Momentum and breakout strategies beat random entries.** Mean-reversion and pullback strategies barely did.
- **Bearish (put) strategies lost money over 2022–2026.**
- **Filtering on market trend plus relative strength helps on its own:** it lifted random entries from +0.06R to +0.18R.

## 2. Combination ("Momentum Confluence")

The combination fires when, within 3 days:
- 2 or more of these strategies fire on the same stock: base breakout, 55-day breakout, 52-week high, squeeze, gap, EMA cross, MACD cross
- SPY's trend is up
- the stock's RS is in the top 30%

| Variant | Trades | Win % | Avg R | PF | IS R | OOS R |
|---|---|---|---|---|---|---|
| 1+ strategies, 2-ATR stop, 3-ATR trailing stop | 794 | 42 | +0.24 | 1.50 | +0.31 | +0.18 |
| 2+ strategies, 2-ATR stop, 3-ATR trailing stop | 585 | 42 | +0.23 | 1.48 | +0.34 | +0.16 |
| **2+ strategies + volume ≥1.5× average, 2-ATR stop, 3-ATR trailing stop** | **267** | **48** | **+0.38** | **1.93** | **+0.25** | **+0.48** |
| 2+ strategies + not extended | 363 | 41 | +0.16 | 1.31 | +0.34 | +0.05 |
| 2+ strategies + VIX < 25 | 583 | 41 | +0.22 | 1.46 | +0.34 | +0.15 |
| 2+ strategies + RS in top 10% | 256 | 38 | +0.09 | 1.17 | +0.17 | +0.04 |

The volume filter was the best of 4 candidate filters, chosen using the whole sample. Its
IS/OOS split is therefore **not a clean holdout**. Expect live results to be worse than shown.

## 3. Option structure on the Momentum Confluence trades

| Structure | Win % | Mean | Median | Avg win | Avg loss |
|---|---|---|---|---|---|
| 45 DTE, 0.8Δ call | 43 | +10.5% | −13% | +68% | −33% |
| **45 DTE, 0.7Δ call** | **42** | **+13.6%** | −17% | +84% | −37% |
| 45 DTE, 0.5Δ call | 39 | +19.8% | −25% | +122% | −44% |
| 45 DTE, 0.3Δ call | 32 | +28.8% | −38% | +201% | −53% |
| 30 DTE, 0.3Δ call | 24 | +29.8% | −61% | +331% | −67% |
| 60 DTE, 0.3Δ call | 37 | +26.9% | −29% | +155% | −47% |
| 45 DTE, 0.6Δ debit spread (short strike at 2R target) | 41 | +5.2% | −21% | +69% | −39% |

Out-of-the-money calls have the best **average** return, but the median trade loses 40–60%.
Their gains depend on a few large wins. Debit spreads cap those wins and underperformed here.

## 4. 0DTE on SPY (123 sessions)

| Strategy | Trades | Win % | Mean | Median | 90% CI of mean |
|---|---|---|---|---|---|
| Opening-range breakout, 15 min (stop at range midpoint) | 122 | 27 | +3.4% | −45% | [−17, +26] |
| Opening-range breakout, 30 min | 120 | 31 | −0.5% | −53% | [−21, +22] |
| VWAP trend entry at 10:30 | 87 | 22 | +7.3% | −29% | [−12, +29] |
| Last-30-minute momentum | 49 | 29 | −19.6% | −82% | [−48, +13] |
| Gap fade | 50 | 22 | +2.1% | −22% | [−14, +20] |
| **15-min ORB, only in the direction of SPY's daily trend** | 60 | 28 | +15.3% | −44% | [−14, +48] |
| **VWAP trend, only in the direction of SPY's daily trend** | 43 | 26 | +15.9% | −29% | [−13, +49] |
| Iron condor at 1 expected move, sold at 10:00 (% of risk) | 122 | 87 | +5.4% | +15% | [0, +10] |
| Iron condor at 1.5 expected moves | 122 | 93 | −0.9% | +5% | [−4, +2] |

With the higher-IV assumption, every 0DTE buying strategy lost money. No 0DTE strategy has an
edge that can be told apart from zero in this sample.

## 5. Position sizing: what 20% per trade does

The **f** column is the premium paid per trade as a % of the account. Each row is 10,000
simulated one-year paths that resample whole calendar months of real trades, so positions
that lose together stay together. Strategy: Momentum Confluence with 45 DTE, 0.7Δ calls.
Outcomes are multiples of the starting account.

| f | Max positions open | Median | 10th pct | 90th pct | Chance of a 50% drawdown | Same, with a 5-pt per-trade haircut |
|---|---|---|---|---|---|---|
| 5% | 2 | 1.12× | 0.88× | 1.55× | 0% | 0% |
| **10%** | **2** | **1.21×** | 0.76× | 2.20× | **0%** | **1%** |
| 15% | 2 | 1.27× | 0.65× | 2.94× | 5% | 13% |
| 20% | 2 | 1.30× | 0.55× | 3.76× | 19% | 33% |
| 30% | 2 | 1.27× | 0.37× | 5.45× | 50% | 67% |
| 10% | 5 | 1.09× | 0.54× | 2.34× | 17% | 32% |
| **20%** | **5** | **0.91×** | 0.23× | 3.76× | **69%** | **83%** |
| 30% | 5 | 0.55× | 0.06× | 4.67× | 91% | 96% |

- **Cheap OTM calls (30 DTE, 0.3Δ) at 20% with 2 positions open:** median 0.64× and a 93% chance of a 50% drawdown.
- **0DTE ORB + trend at 20% per trade:** median 1.06× and a 100% chance of a 50% drawdown (0.32× median with the haircut).
- **Historical replay** (real dates, up to 5 positions open, 45 DTE 0.7Δ):
  - 10% per trade: **4.7×** (49% a year, 47% max drawdown)
  - 20% per trade: **0.33×** (75% max drawdown)
- **Growth-optimal (Kelly) bet size, treating trades one at a time:** 28% (15% with the haircut). Open positions lose together, which pushes the practical optimum down to about 10–15%.

## 6. Caveats

1. **Five years of data, mostly a bull market.** The long-only rules sat out most of 2022 rather than being tested in it.
2. **Survivorship bias.** The universe was picked in 2026 and includes big winners (NVDA, PLTR, AVGO). Momentum strategies benefit from that. The random-entry baseline in the same universe is the fair comparison.
3. **Option prices are modeled, not historical quotes.** The model has no volatility skew and no earnings-specific IV crush. Real spreads on out-of-the-money options are often wider. The 5-point haircut scenario covers some of this.
4. **About 200 variants were tested.** The best ones are partly lucky. Forward or paper results are the real test.
5. **The 0DTE sample is only 123 days.**

## Reproduce

```
python3 research/load_data.py <webull_tool_results_dir> $TIQ_DATA   # build CSVs
python3 research/swing.py      # strategy league table
python3 research/combo.py      # combinations
python3 research/options.py    # option structures
python3 research/odte.py       # 0DTE
python3 research/montecarlo.py # sizing
python3 research/scan.py       # today's signals
```
Cboe VIX, VIX1D and VIX9D CSVs go in `$TIQ_DATA` (from cdn.cboe.com/api/global/us_indices/daily_prices/).
