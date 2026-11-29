# Challenge B — Does an Exxon rally tell me when to short Tesla?

I picked ExxonMobil (XOM) and Tesla (TSLA) because I wondered whether strength in oil and gas could show up as weakness in electric vehicles. I narrowed that down to a question I could test: after Exxon rises for two days, does Tesla tend to fall during the next session? I wanted the trade to make money after costs **and** beat shorting Tesla on comparable days without the signal. Testing these two stocks can tell me about this trade. It can’t establish a negative correlation between the two industries.

## The trade

After each close, I check whether Exxon closed higher twice in a row and gained at least 2% across those two sessions. If it did, I short Tesla at the next regular-session open and buy it back at the close that day. The two-day lookback is what gives me the signal. The position itself lasts one session.

I started with $50,000 and limited each trade to 20% of current equity. I also capped the share count at 1% of the smallest one-minute Tesla volume in the previous session’s first 15 minutes. That gives me a sizing limit I could have known before placing the order. I used the supplied Nasdaq minute bars and charged 0.05% on entry and again on exit. The fills use the first bar’s open and the last bar’s close, including on early-close days. The simulation assumes shares were available to short and omits borrowing fees.

## What happened

| January 3, 2022 through November 20, 2026 | Short TSLA after the signal | Short TSLA on all other days |
|---|---|---|
| Trades | 224 | 1,003 |
| Net P&L | +$1,222.47 | −$12,900.36 |
| Ending equity | $51,222.47 | $37,099.64 |

Each column starts with its own $50,000. The right column traded much more often, so I used **average return per trade in the same months** to judge timing. For each signal trade I took the average return from shorting Tesla on the other days in its calendar month. The signal averaged **+0.068%** after costs against **−0.004%** for that comparison.

The rule passed both of my checks in this sample. The margin was small. Its largest drop from a previous account high, measured at daily closes, was $6,037.89. Raising costs from 0.05% to 0.10% per side turned the overall profit into a **$1,096.08 loss**.

## Reproduce the results

From the extracted Challenge-B folder, put the supplied equity data file alongside the scripts, or use its actual path. Run the following commands with Python 3.9 or newer:

```bash
python3 -m pip install numpy pandas zstandard
python3 challenge_b.py 'xnas-itch-20211122-20261121.ohlcv-1m (1).dbn.zst'
python3 apple_nvidia/challenge_b.py 'xnas-itch-20211122-20261121.ohlcv-1m (1).dbn.zst' --output-dir apple_nvidia/results
```

Each strategy folder contains its code, a summary and a trade log. In either log, filter to `rule = Signal` and `cost_bps_per_side = 5` for the main run. The broader idea that one industry’s returns may carry information about another market has been studied before. The choice of Exxon, Tesla and the 2% cutoff is mine. [Hong, Torous and Valkanov, *Do industries lead stock markets?*](https://www.sciencedirect.com/science/article/pii/S0304405X06001383)

## A second idea — Apple and Nvidia

I saw Apple and Nvidia as different bets on technology. If one fell in the first 15 minutes while the other held up, I bought the one that held up at 9:46 and sold at 10:30. For comparison, I bought the stocks that held up on mornings when both did. With each period starting at $50,000, signal P&L versus comparison P&L was **−$3,067 vs −$3,414** in 2022–2024, **−$637 vs −$2,821** in 2025 and **−$253 vs −$2,083** in 2026 through November 20. The groups had different trade counts. On a per-trade basis the signal did worse in the first period and better in the last two. I concluded that the fewer trades rather than the signal minimized losses, and moved on.
