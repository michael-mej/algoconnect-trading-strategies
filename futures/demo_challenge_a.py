"""Present the saved Challenge A stop-fill sensitivity runs."""

import csv
from pathlib import Path


def filled_trades(path):
    with path.open(newline="") as file:
        return [row for row in csv.DictReader(file) if row["filled"] == "True"]


def main():
    results = Path(__file__).resolve().with_name("results")
    baseline = filled_trades(results / "risk_limited_long.csv")
    extra_tick = filled_trades(results / "extra_stop_tick.csv")

    print("Challenge A — What does one extra tick cost?")
    print("E-mini S&P 500 | Saved 2022–2025 backtest runs\n")
    print(f"{'Stop-fill assumption':<26}{'Trades':>8}{'Net P&L':>14}")
    for label, trades in [("Baseline", baseline), ("One extra tick worse", extra_tick)]:
        pnl = sum(float(trade["net"]) for trade in trades)
        print(f"{label:<26}{len(trades):>8}{f'${pnl:,.2f}':>14}")

    first_trade = baseline[0]
    stressed_trade = next(trade for trade in extra_tick if trade["session"] == first_trade["session"])
    print(f"\nFirst trade ({first_trade['session']})")
    print(f"  Stop level        {float(first_trade['stop_price']):,.2f}")
    print(f"  Baseline fill     {float(first_trade['exit_fill']):,.2f}")
    print(f"  Extra-tick fill   {float(stressed_trade['exit_fill']):,.2f}")
    print("  One ES tick is 0.25 index points, worth $12.50 per contract.")


if __name__ == "__main__":
    main()
