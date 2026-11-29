"""Short TSLA for one session after two rising XOM closes."""
import argparse
from pathlib import Path
import pandas as pd
from market_data import load_bars


def make_sessions(bars):
    xom = bars[bars.symbol == "XOM"].groupby("date").close.last()
    tesla = bars[bars.symbol == "TSLA"]
    days = tesla.groupby("date").agg(open=("open", "first"), close=("close", "last"),
                                     entry_minute=("minute", "first"), exit_minute=("minute", "last"))
    if not days.index.equals(xom.index):
        raise ValueError("Different session calendars for TSLA and XOM")
    # Everything used to qualify or size the opening order comes from earlier sessions.
    rising = xom.diff() > 0
    days["xom_two_day_return"] = xom.pct_change(2).shift(1)
    days["signal"] = rising.shift(1, fill_value=False) & rising.shift(2, fill_value=False) & (
        days.xom_two_day_return >= 0.02 - 1e-12)
    first_minutes = tesla[tesla.minute < 585].groupby("date")
    min_volume = first_minutes.volume.min().where(first_minutes.minute.nunique() == 15)
    days["share_cap"] = (min_volume.reindex(days.index).shift(1) * 0.01).fillna(0).astype(int)
    return days.loc["2022-01-03":"2026-11-20"]


def replay(days, cost):
    equity = 50_000.0
    rows = []
    for day in days.itertuples():
        shares = min(int(0.20 * equity / (day.open * (1 + cost))), day.share_cap)
        if shares <= 0:
            continue
        sell = day.open * (1 - cost)
        cover = day.close * (1 + cost)
        pnl = shares * (sell - cover)
        equity += pnl
        rows.append(dict(date=day.Index, shares=shares, xom_two_day_return=day.xom_two_day_return,
                         short_fill=sell, cover_fill=cover, entry_minute=day.entry_minute,
                         exit_minute=day.exit_minute, net_pnl=pnl, equity=equity,
                         return_bps=10000 * (sell - cover) / day.open))
    return pd.DataFrame(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dbn", type=Path)
    parser.add_argument("--output-dir", type=Path, default=Path("results"))
    args = parser.parse_args()
    days = make_sessions(load_bars(args.dbn))
    summaries, logs = [], []
    for bps in [0, 5, 10]:
        signal = replay(days[days.signal], bps / 10000)
        other = replay(days[~days.signal], bps / 10000)
        # Give the comparison the same mix of calendar months as the signal trades.
        monthly_mean = other.groupby(other.date.dt.to_period("M")).return_bps.mean()
        benchmark = monthly_mean.reindex(signal.date.dt.to_period("M"))
        if benchmark.isna().any():
            raise ValueError("Missing same-month comparison")
        for name, trades in [("Signal", signal), ("No signal", other)]:
            logs.append(trades.assign(rule=name, cost_bps_per_side=bps))
            summaries.append(dict(rule=name, cost_bps_per_side=bps, trades=len(trades),
                                  net_pnl=trades.net_pnl.sum(), ending_equity=trades.equity.iloc[-1],
                                  average_bps=trades.return_bps.mean(),
                                  matched_no_signal_bps=benchmark.mean() if name=="Signal" else None,
                                  max_drawdown_close=(trades.equity.cummax().clip(lower=50000)-trades.equity).max()))
    args.output_dir.mkdir(exist_ok=True, parents=True)
    report = pd.DataFrame(summaries).round(4)
    report.to_csv(args.output_dir / "summary.csv", index=False)
    pd.concat(logs, ignore_index=True).to_csv(args.output_dir / "trades.csv", index=False)
    print(report.to_string(index=False))


if __name__ == "__main__":
    main()
