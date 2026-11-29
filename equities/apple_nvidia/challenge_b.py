"""Intraday Apple/Nvidia relative strength. All times are New York time."""

import argparse
from math import floor
from pathlib import Path

import pandas as pd

from market_data import load_bars


def get_setups(bars):
    """Measure both stocks before considering an entry in either one."""
    rows = []
    for date, morning in bars.groupby("date"):
        opening = morning[morning.minute.between(570, 584)]
        by_stock = opening.groupby("symbol")
        if not by_stock.minute.nunique().reindex(["AAPL", "NVDA"]).eq(15).all():
            continue
        moves = by_stock.close.last() / by_stock.open.first() - 1
        for stock, peer in [("AAPL", "NVDA"), ("NVDA", "AAPL")]:
            if moves[stock] < 0:
                continue
            session = morning[morning.symbol == stock].set_index("minute", verify_integrity=True)
            if 586 not in session.index:
                continue
            exits = session.loc[630:]
            if exits.empty:
                raise ValueError(f"Missing same-day exit for {stock} on {date.date()}")
            exit_minute = exits.index[0]
            rows.append(dict(date=date, symbol=stock, stock_move=moves[stock], peer_move=moves[peer],
                             rule="Signal" if moves[peer] < 0 else "Comparison",
                             raw_buy=session.at[586, "open"], raw_sell=exits.open.iloc[0],
                             exit_minute=exit_minute, share_cap=floor(by_stock.volume.min()[stock] * 0.01),
                             prior_exit_volume=session.volume.get(exit_minute - 1, float("nan"))))
    return pd.DataFrame(rows)


def replay(setups, fee_bps):
    equity = 50_000.0
    cost = fee_bps / 10_000
    trades = []
    for date, morning in setups.groupby("date"):
        budget = 0.20 * equity
        for row in morning.itertuples():
            buy = row.raw_buy * (1 + cost)
            sell = row.raw_sell * (1 - cost)
            shares = min(floor(budget / buy), row.share_cap)
            if shares <= 0:
                continue
            pnl = shares * (sell - buy)
            equity += pnl
            trades.append(dict(date=date, symbol=row.symbol, stock_opening_return=row.stock_move,
                               peer_opening_return=row.peer_move, entry_minute=586, exit_minute=row.exit_minute,
                               shares=shares, buy_fill=buy, sell_fill=sell, net_pnl=pnl,
                               exit_volume_flag=pd.isna(row.prior_exit_volume) or shares > 0.01 * row.prior_exit_volume))
    return pd.DataFrame(trades)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dbn", type=Path)
    parser.add_argument("--output-dir", type=Path, default=Path("results"))
    args = parser.parse_args()
    setups = get_setups(load_bars(args.dbn))
    windows = [("2022-2024", 2022, 2024), ("2025", 2025, 2025), ("2026 YTD", 2026, 2026)]
    logs, summaries = [], []
    for period, first, last in windows:
        sample = setups[setups.date.dt.year.between(first, last)]
        for rule in ["Signal", "Comparison"]:
            for cost in [0, 5, 10]:
                log = replay(sample[sample.rule == rule], cost)
                if log.empty:
                    summaries.append(dict(period=period, rule=rule, cost_bps_per_side=cost, trades=0,
                                          net_pnl=0, ending_equity=50000, max_drawdown=0))
                    continue
                logs.append(log.assign(period=period, rule=rule, cost_bps_per_side=cost))
                daily = log.groupby("date").net_pnl.sum().cumsum()
                summaries.append(dict(period=period, rule=rule, cost_bps_per_side=cost, trades=len(log),
                                      net_pnl=daily.iloc[-1], ending_equity=50000 + daily.iloc[-1],
                                      avg_pnl=log.net_pnl.mean(), avg_return_bps=(log.sell_fill/log.buy_fill-1).mean()*10000,
                                      max_drawdown=(daily.cummax().clip(lower=0)-daily).max(),
                                      exit_volume_flags=log.exit_volume_flag.sum()))
    summary = pd.DataFrame(summaries).round(2)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    summary.to_csv(args.output_dir / "summary.csv", index=False)
    pd.concat(logs, ignore_index=True).to_csv(args.output_dir / "trades.csv", index=False)
    print(summary[summary.cost_bps_per_side == 5].to_string(index=False))


if __name__ == "__main__":
    main()
