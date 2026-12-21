# Trading Strategy v2: Momentum Confluence, Expressed with Options

This is the playbook Claude follows when you ask it to analyze a trade or find setups.
Version 2 replaces the untested v1 rules with what held up in a 5-year backtest of
about 200 strategy variants (see `research/RESULTS.md`). The research code is in
`research/`, and `research/scan.py` lists the stocks that qualify on a given day.

> **What the backtest shows.** The final swing rules won about **48%** of trades. The
> average winner was about 2× the average loser, which made **+0.38R per trade** on the
> stock (+0.48R in the later, out-of-sample half). As 45-DTE 0.7-delta calls, that is about
> **+14% on premium per trade, with 42% winners**. No 0DTE strategy showed a reliable edge.
> These are simulations using modeled option prices, not a guarantee, and not financial advice.

---

## 1. Why TradeIQ's logic was dropped (summary)

TradeIQ's "conviction score" graded the option contract, not the stock's chart. It also had
a bug that added +12 to every trade. Its options flow was hard-coded and partly random, its
chart indicators ran on random candles, and its IV rank, expected value and R:R were made-up
or circular numbers. The v1 audit table is in git history (commit 7253dd2).

## 2. What the backtest changed from v1

| v1 rule | Backtest result | v2 |
|---|---|---|
| Setup A: buy pullbacks to the 20-EMA | +0.08R, and −0.03R out-of-sample: **no better than random entries** | **Removed** |
| Setup B: base breakout | +0.20R, 58% win rate | Kept, as one of 7 signals |
| Puts / bearish setups in a downtrend | Lost money or roughly broke even (−0.22R to +0.07R) | **Removed.** When SPY's trend isn't up, hold cash |
| Stop under the swing low, take profit at 2R | A 2-ATR stop plus a 3-ATR trailing stop did better | Changed |
| 0.60–0.70Δ calls, 45–75 DTE | 45 DTE, 0.5–0.7Δ was the best risk-adjusted choice | Narrowed |
| 1% risk per trade | You've chosen 20%. Section 6 shows what that does | Adjusted, with limits |

---

## 3. Market filter (checked first)

Buy only when **SPY is above its 200-day SMA and the 50-day SMA is above the 200-day SMA.**
Otherwise, **don't open new swing trades.** Bearish strategies showed no edge in the test, so
there's no "switch to puts" mode. A falling market means holding cash.

## 4. Momentum Confluence: the entry signal

A stock qualifies when **all** of the following are true on the signal day:
1. **Relative strength:** its 63-day return ranks in the **top 30%** of the universe.
2. **Confluence:** in the last 3 sessions, **at least 2** of these 7 signals fired, and at least one fired **today**:
   - **Base breakout:** after a 20-day range no more than 15% deep, within 5% of the 52-week high, price closes above the 20-day high on volume ≥1.5× the 50-day average
   - **55-day breakout:** close above the prior 55-day high
   - **52-week high:** close above the prior 52-week high
   - **Squeeze breakout:** the Bollinger bandwidth was in the bottom 10% of the past 120 days at some point in the last 5 sessions, and price closes above the upper band
   - **Gap and go:** gaps up more than 3% on volume above 2× average, then closes above the open and in the top 30% of the day's range
   - **EMA cross:** the 20-day EMA crosses above the 50-day EMA
   - **MACD cross:** MACD crosses above its signal line while price is above the 200-day
3. **Volume:** today's volume is at least **1.5×** the 50-day average.

| Rule | Detail |
|---|---|
| **Entry** | The next session, at or near the open (the backtest filled at the next open) |
| **Initial stop (on the stock)** | Signal-day close − **2 × ATR(14)** |
| **Trailing stop** | **3 × ATR** below the highest high since entry, updated daily |
| **Time stop** | Exit after **20 trading days** at most. The average hold was 13 days |

---

## 5. The option to buy

| Choice | Rule | Why |
|---|---|---|
| Expiration | **45 DTE** (30–60 is acceptable) | Holding up to 20 days still leaves time value when you exit |
| Strike | **0.70Δ** (steadier) or **0.50Δ** (more upside) | 0.7Δ: 42% wins, +14% average. 0.5Δ: 39% wins, +20% average |
| Avoid | **Calls below 0.40Δ** and debit spreads | Cheap OTM calls lose 40–60% on the typical trade and blow up the account at 20% sizing. Spreads capped the winners |
| Exit | Sell the option when the **stock** hits its stop, trailing stop or time stop | The decision is based on the stock's chart |
| Earnings | Don't hold through earnings unless that's the plan | IV crush after earnings wasn't modeled |
| Execution | Limit orders at the mid price. Open interest of at least 500, and a bid/ask spread of at most 5% of the mid | Costs were modeled at 1.5–3% each way |

Webull doesn't give me option quotes, so you paste bid / ask / IV / delta for the strikes I
name. Otherwise I estimate them with the model.

---

## 6. Position sizing: your 20%, with limits

"Size" means **premium paid as a % of the account.** A long option's worst case is losing all of it.

| Setting | 1-year median | Chance of losing half the account (at some point) |
|---|---|---|
| **Your plan: 20% per trade, up to 5 open** | **0.55–0.91×** | **69–83%** |
| 20% per trade, **at most 2 open** | 1.05–1.30× | 19–33% |
| **My recommendation: 10% per trade, at most 2 open** | 1.09–1.21× | **0–1%** |
| 10% per trade, up to 5 open (historical replay of real dates) | 4.7× over 3.9 years | 47% max drawdown |

The ranges run from the base case to the case with a 5-point per-trade haircut for
real-world costs. If you trade at 20%:
- **Never have more than 2 swing positions open** (40% of the account in premium at most). The strategy's losses come in clusters, and at 20% × 5 positions one bad month takes half the account.
- **Use 0.6–0.7Δ only.** OTM calls at 20% sizing lost half the account in 93% of simulations.
- **Circuit breaker:** at 30% below the account's peak, cut size in half until it makes a new high.

## 7. 0DTE rules (no edge proven)

- **Result:** across 123 sessions, every 0DTE buying strategy had an average return indistinguishable from zero. The typical trade lost 30–50% of the premium.
- **Best candidates:** the 15-minute opening-range breakout and the VWAP trend entry, **taken only in the direction of SPY's daily trend** (prior close vs its 20-day EMA). They averaged about +15% per trade, but on only 43–60 trades and with a 90% range from −14% to +48%.
- **Rules if you trade them:**
  - Buy the ATM SPY 0DTE.
  - **Opening-range breakout:** enter on a 5-minute close outside the 9:30–9:45 range. Exit if price closes back through the range midpoint.
  - **VWAP trend:** enter at 10:30 if price and VWAP agree with the trend. Exit on a 5-minute close back across VWAP.
  - Out by **3:50 PM ET**. One trade per day at most.
- **Size: at most 5% of the account per 0DTE trade.** At 20%, the median simulated year ended at about breakeven, with a **100%** chance of a 50% drawdown.
- **Iron condors (selling premium):** +5% per trade at an 87% win rate, but one loss wipes out about 4 wins. Marginal, so not recommended.

## 8. What I deliver for each trade

```
TICKER — signals fired: ___ (votes ___) — RS ___ pct — volume ___× — SPY regime UP
Entry:      next session near open, stock ~$___
Stop:       $___ (close − 2 ATR) · Trail: 3 ATR below highest high · Time: 20 trading days
Option:     ___ C $___ strike, exp ___ (45 DTE, ___Δ), limit $___ mid (your quote / est.)
Size:       ___% of account = ___ contracts · open positions after this: ___ / 2
Earnings:   ___ (inside hold window? Y/N)
```

## 9. Keeping it honest

- Log every signal, both taken and skipped. After 30 trades, compare live results with this backtest: a **42% win rate and about +14% per option trade**.
- The rules were chosen from about 200 tested variants, so real-world results will likely be somewhat weaker.
- Re-run `research/` every few months with fresh data.
