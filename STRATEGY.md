# Trading Strategy: Trend Pullbacks & Breakouts, Expressed with Options

This is the playbook Claude follows when you ask it to analyze a trade or find setups.
It replaces the TradeIQ app's scoring. Section 1 explains why the app's logic was dropped,
and sections 2–11 are the rules.

> No strategy picks winners most of the time. This one is built to make money with a
> 40–50% win rate: winners have to be at least twice the size of losers, every trade has
> its stop set in advance, and no single trade can do real damage. These rules have not
> been backtested yet (see section 12). Treat it as decision support, not financial advice.

---

## 1. What TradeIQ actually did, and what I'm keeping

References are to `!DOCTYPE html.txt`, the last complete copy of the app.

| TradeIQ component | What the code really does | Verdict |
|---|---|---|
| "Technical" score, 30% weight (`scoreTechnical`, line ~8251) | Grades the **option contract** on its DTE, delta, moneyness and raw IV. It never looks at the stock's price, trend, support or volume. | Replaced with real price-action rules |
| Vega/theta bonus (line 8262) | Theta is hard-coded to `0` (line 8684), so this check always passes and adds +12 to **every** trade. | Bug: dropped |
| Options "flow", 25% weight (`generateSeedFlow`, line ~5387) | Shows hard-coded May 2026 trades plus random sizes, then reads the score back out of the page's HTML. | Fake data: replaced with Webull unusual-activity alerts, used only as a tiebreaker |
| News and macro, 30% combined | An AI web search returns a guessed score. Defaults are 50 and 55 when it fails. | Kept only as a check: is there a catalyst or event risk? |
| "Pattern", 15% weight (`detectPattern`) | Built from IV/DTE thresholds. It is not a chart pattern. | Replaced with two defined chart setups |
| IV Rank (line 8473) | A fixed baseline IV × 0.5 and × 1.8 stands in for the 52-week range, so it's a made-up number. | Replaced with real IV vs 20-day historical volatility |
| Expected value and R:R (`computeEV`, `computeRiskReward`) | Both are computed **from the score itself**: score 80 is assumed to mean a +200% average win. This is circular. | Replaced with R:R measured from chart levels |
| AI Picks and Screener (lines 5577, 9155) | Hard-coded May 2026 lists with "95% confidence", or AI-generated JSON whose entry, stop and target come from a language model. | Dropped. No pick comes without a stated rule |
| Charts and indicators (`generateCandles`, line 7128) | **Random candles.** RSI, MACD and Bollinger Bands are computed on fake data. | Replaced with real Webull bars |
| Black-Scholes, Greeks, IV solver, breakeven, probability of profit | Mathematically sound. | **Kept** |
| Avoid 0DTE; DTE "sweet spot"; buy when IV is low, use spreads or sell premium when IV is high; news fades over time | Good instincts. | **Kept and tightened** |
| Position sizing, exit management, tracking results | Missing entirely. | **Added** |

---

## 2. Data I use

From the Webull connection, all confirmed working:
- Daily, weekly and intraday bars for stocks, ETFs and indexes → trend, moving averages, RSI, ATR, volume, historical volatility, relative strength
- Fear & Greed index; macroeconomic calendar; earnings calendar; news; analyst ratings; unusual-activity alerts
- The options contract list (strikes and expirations)

**Not available:** option prices, IV, Greeks and open interest. Your Webull account isn't
subscribed to US options market data (`MARKET_DATA_NOT_SUBSCRIBED`). Until it is, for the
2–4 contracts I name, you paste **bid / ask / IV / delta / open interest** from the Webull app.
If you don't, I estimate the premium with Black-Scholes at 1.1 × the 20-day historical
volatility and label it **ESTIMATE**.

---

## 3. Step 1: Market regime (checked before any trade)

Based on SPY's daily chart, with QQQ as confirmation:

| Regime | Condition | Allowed |
|---|---|---|
| **Bull** | SPY > 50-day SMA > 200-day SMA, and the 50-day is rising | Calls and bull call spreads, full size |
| **Correction** | SPY < 50-day but > 200-day | Only A-grade longs at half size, or stand aside |
| **Bear** | SPY < 50-day < 200-day | Puts and bear put spreads only, half size |
| **Chop** | SPY has crossed the 50-day 3+ times in 20 sessions | Stand aside or defined-risk spreads only |

Modifiers:
- **Fear & Greed below 25 in a Bull regime** means a pullback opportunity: longs are fine. **Above 75** means no chasing breakouts; take pullback setups only.
- **Event days:** no new entries before FOMC (2 PM ET), CPI or the jobs report (8:30 AM ET) on the day of release. I check the macro calendar first.

---

## 4. Step 2: Universe and relative strength

- **Liquid names only:** stock above $20; 50-day average volume above 2M shares; weekly options available.
- **Relative strength:** the stock's 63-day return minus SPY's 63-day return. Longs come from the **top 20%**, shorts from the bottom 20%.
- **The stock's sector ETF** (XLK, XLF, XLE, SMH, etc.) must be trending the same way.

---

## 5. Step 3: Only two entry setups

### Setup A: Trend pullback (primary)
1. Price is above a rising 50-day SMA, and the 20-day EMA is above the 50-day SMA.
2. Price pulls back into the **20-day EMA to 50-day SMA zone** (within 1 ATR of either).
3. RSI(14) cools to **40–50**. Below 35 means the trend is damaged: skip.
4. The pullback happens on **below-average volume** (sellers aren't aggressive).
5. **Trigger:** a daily close back above the prior day's high. Buy the trigger, not the dip itself.

### Setup B: Base breakout
1. The stock consolidates for **15 days or more** in a range at most 15% deep, within 5% of its 52-week high.
2. **Trigger:** a daily close above the range high on volume of at least **1.5×** the 50-day average.
3. If the breakout day closes more than 1.5 ATR above the range, don't chase: wait for a retest of the breakout level.

**Bear regime:** the same two setups, mirrored (rally into a falling 20-day EMA / 50-day SMA, or a breakdown below a base) → puts.

### Automatic disqualifiers
- **Earnings within 10 trading days**, or before the option's expiration. IV crush and gap risk would ruin the planned R:R.
- Price is more than 2 ATR above the 20-day EMA (too extended), or RSI above 75 at entry.
- The distance to the stop is more than 2.5 ATR (stop too wide to size properly).
- Reward to the **nearest real resistance** is less than **2× the risk**.

---

## 6. Step 4: Stops and targets (set on the stock's price, not the option's)

Options prices are noisy. The decision is made on the stock's chart, and the option follows it.

- **Entry:** the trigger price.
- **Stop:** below the pullback's swing low (Setup A) or below the midpoint of the base (Setup B), minus a buffer of **0.25 ATR**. If the **daily close** is at or below the stop, exit. Intraday wicks don't count, except that a gap past the stop means exit at the open.
- **R** = entry − stop (the risk per share).
- **Target 1** = entry + 2R. It must be at or below the next resistance level; otherwise, skip the trade.
- **At T1:** sell half and move the stop to breakeven.
- **The remaining half:** trail with a **daily close below the 20-day EMA** (Setup A) or below the 10-day EMA (Setup B). Final target is 3–4R or the next major resistance.
- **Time stop:** if the trade hasn't reached +1R within **10 trading days**, close it. Theta is costing money.

Option-specific safety nets:
- Close any long option that has lost **50% of its premium**, even if the stock stop hasn't hit.
- Close or roll when **21 days to expiration** remain. Never hold into the last week.

---

## 7. Step 5: Choosing the option contract

First compare implied volatility (IV) with the stock's 20-day historical volatility (HV20).

| IV conditions | Structure | Contract choice |
|---|---|---|
| IV ≤ 1.2 × HV20 (options cheap) | **Long call or put** | Delta **0.60–0.70** (slightly in the money), **45–75 DTE** |
| IV 1.2–1.5 × HV20 | **Debit vertical spread** | Buy the 0.60-delta strike, sell a strike near Target 1. Pay **no more than 50%** of the spread's width |
| IV > 1.5 × HV20 | Spread only, or skip | For experienced traders: a bull put credit spread with the short strike **below the stop** |

Why this differs from TradeIQ (which favored at-the-money, 15–45 DTE): an in-the-money,
longer-dated option tracks the stock more closely and loses less value to time each day.
A 10-day hold still leaves 30+ days to expiration when you exit.

**Liquidity gate:** open interest of at least 500 at the strike, and a bid/ask spread of at most
5% of the mid price (≤ $0.10 on options under $2). **Always use limit orders at the mid price.**
Never 0DTE, and never a swing trade with fewer than 21 DTE.

---

## 8. Step 6: Position sizing and risk limits

- **Risk per trade = 1% of the account** (2% only for A-grade trades in a Bull regime).
  - Contracts = (account × 1%) ÷ (estimated loss per contract if the stock hits the stop). I estimate the option's value at the stop price using Black-Scholes.
  - Also, total premium paid on one trade must stay **≤ 3% of the account**, because a gap can take an option to near zero.
- **Portfolio limits:** at most 5 open positions; at most 2 in the same sector; total premium at risk at most 12% of the account.
- **Circuit breaker:** after 3 losses in a row, or a drawdown of 6% in a month, **cut size in half** until the next winning trade.

*Example:* $25,000 account → 1% = $250 of risk. A 0.65-delta call costs $6.00, and its estimated
value at the stock stop is $3.80, so the loss per contract is $220 → **1 contract**.
Premium paid is $600 (2.4% of the account), which is within the 3% cap.

---

## 9. Step 7: Grading (replaces the 0–100 "conviction score")

Every **gate** must pass: the regime allows the direction · the stock passes the liquidity test ·
R:R is at least 2 to resistance · there are no earnings in the window · the stop is no more than 2.5 ATR.

Then 1 point for each of the following:
1. Relative strength in the top 10% (instead of the top 20%)
2. The weekly chart trend agrees (price above a rising 10-week MA)
3. Trigger-day volume is at least 1.5× average
4. A fresh catalyst in the last 5 days (upgrade, guidance raise, contract win), or no negative news
5. Unusual options activity in the same direction (Webull alerts)
6. The sector ETF is itself in its top 3 by relative strength

| Grade | Points | Action |
|---|---|---|
| **A** | 5–6 | Full size |
| **B** | 3–4 | Half size |
| **C** | 0–2 | Pass, and log it as a skipped setup |

---

## 10. Entry timing

- Daily-close triggers are confirmed **in the last 30 minutes (3:30–4:00 PM ET)**. Enter then, or the next day **after 10:00 AM ET**, once the opening swings and wide option spreads have settled.
- On a breakout, an entry during the day is allowed after 10:00 AM if volume is on pace for 1.5× average and price holds above the level for 30 minutes or more.
- Avoid opening a trade at 9:30–10:00 AM, on Friday afternoons (weekend time decay on short-dated options), and before scheduled macro releases.

---

## 11. What I deliver for each trade

```
TICKER — Setup A/B — Grade A/B/C — Regime
Trigger:    close > $___ (when and how to enter)
Stop:       daily close < $___ (R = $___ / ___ ATR)
Targets:    T1 $___ (2R, sell 1/2) · T2 $___ / trail with 20-day EMA
Contract:   ___ C/P $___ strike, exp ___ (delta ___, IV ___ vs HV20 ___)
Limit:      $___ mid · Size: __ contracts (risk $___ = __% of account)
Time stop:  ___ (10 trading days)   ·   Option safety net: −50% / 21 DTE
Invalidates if: ___
```

## 12. Proving it works (to-do)

1. **Backtest** setups A and B on the stocks alone (results measured in R) over 3–5 years of daily bars for the universe, before trusting the win-rate assumptions.
2. **Log every signal**, taken or skipped: grade, entry, stop, exit, result in R.
3. After 30 or more trades, compute **expectancy = win% × average win (R) − loss% × average loss (R)** by setup and by grade. Drop any setup whose expectancy is negative.
