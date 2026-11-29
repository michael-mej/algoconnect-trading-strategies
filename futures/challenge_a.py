"""Backtest the long-only ES swing strategy on one-minute futures bars."""
import argparse
from math import floor
from pathlib import Path
from zipfile import ZipFile

import numpy as np
import pandas as pd

# Outright identifiers in expiry order from the original Databento mappings.
# Start in July 2021 (September contract) to warm up the 2022 indicators.
EXPIRIES = [1030, 8858, 5782, 3403, 97042, 206323, 206299, 95414, 3445,
            314863, 17077, 5602, 118, 183748, 5002, 4916, 14160, 294973, 42140878]
START = pd.Timestamp("2022-01-01")
END = pd.Timestamp("2026-01-01")
TICK = 0.25


def read_bars(path):
    def read_rows(stream):
        kept = []
        for chunk in pd.read_csv(stream, chunksize=250_000):
            dates = chunk["timestamp_utc"].str[:10]
            kept.append(chunk.loc[dates.between("2021-07-01", "2026-01-03")
                                  & chunk.instrument_id.isin(EXPIRIES)])
        return pd.concat(kept, ignore_index=True)

    if path.suffix == ".zip":
        with ZipFile(path) as z, z.open("ESH8_sample.csv") as stream:
            bars = read_rows(stream)
    else:
        bars = read_rows(path)
    bars["timestamp_utc"] = pd.to_datetime(bars.timestamp_utc, utc=True)
    local = bars.timestamp_utc.dt.tz_convert("America/Chicago").dt.tz_localize(None)
    bars["session"] = local.dt.normalize() + pd.to_timedelta((local.dt.hour >= 17).astype(int), unit="D")
    bars = bars.sort_values("timestamp_utc")
    if bars.empty or bars.session.min() > pd.Timestamp("2021-09-01") or bars.session.max() < pd.Timestamp("2026-01-02"):
        raise ValueError("Expected the original export, including warm-up and the final exit.")
    if bars[["open", "high", "low", "close"]].isna().any().any():
        raise ValueError("Missing OHLC values.")
    if bars.duplicated(["instrument_id", "timestamp_utc"]).any():
        raise ValueError("Duplicate contract-minute found.")
    return bars


def build_calendar(bars):
    daily = bars.groupby(["session", "instrument_id"]).agg(
        opening=("open", "first"), closing=("close", "last"), volume=("volume", "sum"))
    volumes = daily.volume.unstack()
    active = []
    rank = 0
    for day, volume in volumes.iterrows():
        contract = EXPIRIES[rank]
        active.append((day, contract))
        if rank + 1 < len(EXPIRIES) and volume[EXPIRIES[rank + 1]] > volume[contract]:
            rank += 1  # Today's completed volume selects tomorrow's contract.
    cal = daily.loc[active].reset_index("instrument_id")
    factor = cal.closing / cal.opening
    trend = (factor.rolling(5).apply(np.prod, raw=True).shift(1) - 1) * 100
    vol = ((factor - 1) * 100).shift(1).rolling(5).std()
    median = vol.shift(1).rolling(60).median()
    cal["signal"] = ((vol <= median - 0.10) & (trend.abs() >= 0.25)
                     | (vol >= median + 0.10) & (trend.abs() >= 0.50))
    cal["week"] = cal.index.to_period("W-FRI")
    cal["slot"] = cal.groupby("week").cumcount() + 1
    cal["exit_session"] = cal.index.to_series().shift(-1)
    window = (cal.index >= START) & (cal.index < END)
    if median.loc[window].isna().any():
        raise ValueError("Incomplete volatility history.")
    weeks = cal.loc[window, "week"].unique()
    slots = cal.loc[window & cal.slot.isin([1, 3]) & cal.week.eq(cal.week.shift(-1))]
    return slots, weeks


def one_trade(held, equity, margin, point_value, fee, use_stop, extra_stop_ticks):
    # Each side pays one tick of slippage plus a per-contract cash fee.
    raw_entry = held.open.iat[0]
    entry = raw_entry + TICK
    friction = 2 * (TICK * point_value + fee)
    stop_ticks = floor((0.01 * equity - friction) / (TICK * point_value))
    if use_stop and stop_ticks < 1:
        raise ValueError("Insufficient equity for a one-tick stop.")
    stop = raw_entry - stop_ticks * TICK if use_stop else -np.inf
    opens = held.open.to_numpy()
    lows = held.low.to_numpy()
    closes = held.close.to_numpy()
    maintenance = margin.loc[held.session, "maintenance"].to_numpy()
    adverse_equity = equity - fee + (lows - entry) * point_value

    # Standing stop executes on a touch. A gap fills at the worse bar open.
    # A margin breach schedules liquidation at the next observed bar open.
    stop_hits = np.flatnonzero(lows <= stop)
    breaches = np.flatnonzero(adverse_equity < maintenance)
    i_stop = int(stop_hits[0]) if len(stop_hits) else len(held)
    i_breach = int(breaches[0]) if len(breaches) else len(held)
    if i_stop < len(held) and i_stop <= i_breach:
        i = i_stop
        raw_exit = min(stop, opens[i])
        mark_count = i
        reason = "stop"
    elif i_breach + 1 < len(held):
        i = i_breach + 1
        raw_exit = opens[i]
        mark_count = i
        reason = "margin exit"
    else:
        i = len(held) - 1
        raw_exit = closes[i]
        mark_count = i + 1
        reason = "scheduled close"
    exit_fill = raw_exit - TICK
    if reason == "stop":
        exit_fill -= extra_stop_ticks * TICK
    net = (exit_fill - entry) * point_value - 2 * fee
    path = np.r_[equity, equity - fee - TICK * point_value,
                 equity - fee + (closes[:mark_count] - entry) * point_value, equity + net]
    return dict(entry_fill=entry, stop_price=stop if use_stop else np.nan,
                exit_fill=exit_fill, exit_time_utc=held.timestamp_utc.iat[i],
                exit_reason=reason, net=net), path


def replay(slots, weeks, groups, margin, rule, point_value=50, fee=2.5, use_stop=True, extra_stop_ticks=0):
    equity = peak = 25_000.
    drawdown = 0.
    rows = []
    last_filled_week = None
    for day, s in slots.iterrows():
        fallback = rule == "signal + weekly fallback" and s.slot == 3 and last_filled_week != s.week
        participate = rule == "scheduled long" or s.signal or fallback
        opening_margin = margin.at[day, "initial"]
        rec = dict(session=day, week=str(s.week), slot=s.slot, signal=bool(s.signal),
                   instrument_id=s.instrument_id, equity_before=equity, initial_margin=opening_margin,
                   entry_reason="signal" if s.signal else ("weekly fallback" if fallback else "scheduled"),
                   filled=False, net=0., exit_reason="signal skip")
        if participate:
            rec["exit_reason"] = "margin skip"
            if equity * 0.9 >= opening_margin + TICK * point_value + fee:
                held = pd.concat([groups.get_group((day, s.instrument_id)),
                                  groups.get_group((s.exit_session, s.instrument_id))])
                result, path = one_trade(held, equity, margin, point_value, fee, use_stop, extra_stop_ticks)
                peak_path = np.maximum.accumulate(np.r_[peak, path])[1:]
                drawdown = max(drawdown, (peak_path - path).max())
                peak = peak_path[-1]
                equity += result["net"]
                last_filled_week = s.week
                rec.update(result, filled=True)
        rec["equity_after"] = equity
        rows.append(rec)
    log = pd.DataFrame(rows)
    counts = log.groupby("week").filled.sum().reindex(weeks.astype(str), fill_value=0)
    summary = dict(trades=int(log.filled.sum()), net=equity-25_000, ending_equity=equity,
                   max_drawdown=drawdown, margin_skips=int(log.exit_reason.eq("margin skip").sum()),
                   stop_exits=int(log.exit_reason.eq("stop").sum()),
                   margin_exits=int(log.exit_reason.eq("margin exit").sum()),
                   weeks=len(weeks), zero_weeks=int(counts.eq(0).sum()),
                   weeks_1_to_4=int(counts.between(1,4).sum()))
    return log, summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bars", type=Path, help="ESH8_sample.csv or its ZIP")
    parser.add_argument("--out", type=Path, default=Path("results"))
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    bars = read_bars(args.bars)
    slots, weeks = build_calendar(bars)
    groups = bars.groupby(["session", "instrument_id"], sort=False)
    margin = pd.read_csv(Path(__file__).with_name("es_long_margins.csv"),
                         parse_dates=["session_date"]).set_index("session_date")
    summaries = []
    for name, rule, stop, extra_ticks in [
        ("original_long", "signal only", False, 0),
        ("risk_limited_long", "signal + weekly fallback", True, 0),
        ("scheduled_benchmark", "scheduled long", True, 0),
        ("extra_stop_tick", "signal + weekly fallback", True, 1),
    ]:
        log, result = replay(slots, weeks, groups, margin, rule, use_stop=stop,
                             extra_stop_ticks=extra_ticks)
        log.to_csv(args.out / (name + ".csv"), index=False)
        summaries.append(dict(model=name, **result))
    table = pd.DataFrame(summaries)
    table.to_csv(args.out / "summary.csv", index=False)
    print(table.to_string(index=False))


if __name__ == "__main__":
    main()
