# Challenge A — When to go long on the E-mini S&P 500

I wanted to know whether a five-session move in the E-mini S&P 500 futures contract (ES) could help me choose when to buy. From January 2022 through December 2025, the strategy took 313 trades in a simulated $25,000 account and earned $14,897.50 after costs. What surprised me was where that profit came from: 31 weekly fallback trades earned $14,220. The 282 trades that actually had a signal earned $677.50 between them.

## The trade

I grouped the Databento minute bars into Chicago trading sessions. Bars from 5 p.m. onward belong to the following session date. When the next quarterly contract traded more volume than the current one over a completed session, I switched contracts for the following session.

Before entry, I compounded the last five completed sessions’ open-to-close returns to measure the move. I used the sample standard deviation of those same five returns to measure volatility, then compared it with the median of the previous 60 volatility readings.

| Five-session volatility | Minimum five-session move in either direction |
|---|---:|
| At least 0.10 percentage points below the median | 0.25% |
| At least 0.10 percentage points above the median | 0.50% |
| Between those levels | No signal |

**Entry.** I checked the first and third sessions of each week, provided the next session was still in that week. On either date, a signal could trigger a purchase of one ES contract at the open. If the third session arrived with no signal and no trade yet that week, I could still buy as a fallback. Every entry had to pass the same margin check.

**Exit.** I placed a sell stop when I entered. I budgeted 1% of pre-trade equity for the loss, deducted expected round-trip costs, then rounded the remaining price risk down to whole ticks. If a minute bar touched the stop, I sold. If the bar opened below the stop, I used that lower price and applied sell-side slippage. A gap could therefore push the actual loss above 1%. Unless the stop or a maintenance-margin breach triggered an earlier exit, I sold at the following session’s close.

**Costs and margin.** One ES tick is 0.25 index points, worth $12.50 per contract. I assumed one tick of slippage and $2.50 in fees each time I bought or sold, for $30 per round trip. I kept 10% of account equity in reserve. The remainder had to cover initial margin and the opening cost. For each session, I used the higher available long maintenance margin for the two nearest ES expirations in the latest CME table dated before that session. I set initial margin to 110% of that figure as an estimate of broker requirements. [CME historical margin tables](https://www.cmegroup.com/solutions/risk-management/margin-services/historical-margins.html)

## What happened

Each row starts with its own $25,000. Gains and losses affect which later trades the account can afford. Maximum drawdown is the largest drop from an earlier equity peak, measured at minute closes and fills.

| Rule | Trades | Net P&L | Ending equity | Maximum drawdown | Weeks with 1–4 trades |
|---|---:|---:|---:|---:|---:|
| Original long signal with scheduled exit and margin liquidation | 4 | −$14,082.50 | $10,917.50 | $17,425.00 | 3 / 209 |
| **Long signal, weekly fallback and stop** | **313** | **+$14,897.50** | **$39,897.50** | **$15,212.50** | **209 / 209** |
| Buy at both weekly opportunities with the same stop and margin rules | 304 | −$6,857.50 | $18,142.50 | $16,222.50 | 152 / 209 |
| Final rule with one extra tick of slippage on stop exits | 313 | +$7,422.50 | $32,422.50 | $20,110.00 | 209 / 209 |

The rule took one trade in 105 weeks and two in 104 weeks. The stop closed 275 trades, 38 reached their scheduled exit and none were liquidated for insufficient margin. The scheduled benchmark skipped 114 of its 418 opportunities because it lacked the margin to enter.

| Entry year | Trades | Net P&L |
|---|---:|---:|
| 2022 | 89 | +$7,430.00 |
| 2023 | 73 | +$6,060.00 |
| 2024 | 78 | +$9,510.00 |
| 2025 | 73 | −$8,102.50 |

The rule met the weekly target, but about 95% of its profit came from fallback trades. Removing them would require a separate replay because each trade changes the equity used to set the next stop. Execution also mattered: selling just one tick lower on stop exits roughly halved the profit. A fresh period would let me test whether the result holds up after fixing the rules.

## One trade from the log

On January 5, 2022, the account had skipped the first weekly entry and the third-session signal was off, so the fallback bought one contract. The session had started the previous evening in Chicago. The $25,000 account had a $250 loss budget. After allowing $30 for costs, 17 whole ticks of price risk fit inside it ($212.50).

ES opened at 4783.50 and the simulated buy filled at 4783.75. The stop triggered at 4779.25 and the sell filled at 4779.00. Including fees, the trade lost $242.50 and left the account at $24,757.50.

## Run the backtest

Use Python 3.9 or newer with NumPy and pandas. Keep `es_long_margins.csv` beside `challenge_a.py`. From that folder, run the following command if your minute-bar CSV is one directory above it. Otherwise, substitute the path to your file.

```bash
python3 challenge_a.py ../ESH8_sample.csv
```

The input uses UTC timestamps and prices in index points. It needs the columns `timestamp_utc`, `instrument_id`, `open`, `high`, `low`, `close` and `volume`. The run uses data from July 2021 to build the signal history and reads through January 2, 2026 to cover the final exit. The script also accepts a ZIP with `ESH8_sample.csv` at its root. The trade logs and summary in `results/` are the outputs of the reported run.
