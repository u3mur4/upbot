from upbot.kline import Kline, LiveKline
from upbot.plot import Plotter
import upbot.indicator as indicator
import argparse
import datetime
import pandas as pd


def cli_parser():
    parser = argparse.ArgumentParser(
        description="A tool to plot crypto data and apply technical indicators and signals."
    )

    # Required positional argument for the crypto symbol
    parser.add_argument(
        "symbol",
        help="The crypto symbol or ticker to retrieve and plot data for.",
    )

    # Optional argument for data interval
    parser.add_argument(
        "--interval",
        default="5m",
        help="The time interval between data points (e.g., '1m', '5m', '1h', '1d'). Default is '5m'.",
    )

    # Optional argument for lookback period
    parser.add_argument(
        "--lookback",
        default="1y",
        help="The period to look back from the current time (e.g., '1d', '1w', '1m', '1y'). Default is '1y'.",
    )

    # Optional argument for offsetting the time from the most recent data
    parser.add_argument(
        "--offset",
        help="The time to offset from the most recent data (e.g., '1d', '3h').",
    )

    # Optional argument to add an indicator
    parser.add_argument(
        "--indicator",
        action="append",
        nargs="+",
        metavar=("NAME", "PARAM"),
        help="Add a technical indicator to the plot. Can be used multiple times. Format: NAME [PARAM ...]. Examples: 'SMA 20', 'EMA 50'.",
    )

    # Optional argument to add a signal
    parser.add_argument(
        "--signal",
        action="append",
        nargs="+",
        metavar=("NAME", "PARAM"),
        help="Add a signal to the plot. Can be used multiple times. Format: NAME [PARAM ...]. Example: 'BuySignal'.",
    )

    # Optional flag to update kline data
    parser.add_argument("--update", action="store_true", help="Update kline data.")

    # Optional flag to enable live data
    parser.add_argument(
        "--live", action="store_true", help="Enable live data streaming."
    )

    # Optional argument for replay mode
    parser.add_argument(
        "--replay",
        nargs="?",
        const="1x",
        default=None,
        help="Replay mode to simulate historical data. Optional speed can be specified (e.g., '2x'). If no speed is provided, defaults to '1x'.",
    )

    return parser


def plot(
    symbol: str,
    interval: str = "5m",
    lookback: datetime.timedelta | str | None = None,
    offset: datetime.timedelta | str | None = None,
    indicators: list[str] = None,
    signals: list[str] = None,
    update: bool = False,
    live: bool = False,
    replay: int | None = None,
):
    if signals is None:
        signals = []

    if indicators is None:
        indicators = []

    if replay:
        raise NotImplementedError

    if live:
        kline = LiveKline(symbol, interval)
    else:
        kline = Kline(symbol, interval)
        if update:
            kline.update()

    kline.limit_by_loockback(lookback, offset)

    # List of indicators that require new rows
    requires_new_row = ["rsi", "srsi", "wavetrend"]

    # Count the required rows
    required_row_count = sum(
        any(indicator in requires_new_row for indicator in sub_array)
        for sub_array in indicators + signals
    )

    plotter = Plotter(live=live, rows=required_row_count + 1)
    plotter.candlestick(kline.df)

    def parse_kwparams(params):
        return {
            key: (int(value) if value.isdigit() else value)
            for param in params
            for key, value in [param.split("=")]
        }

    for signal_arg in signals:
        name = signal_arg[0]
        # params = signal_arg[1:]
        if name == "mysignal":
            buy_line, buy_label, sell_line, sell_label = indicator.mysignal(
                kline.df.high, kline.df.low, kline.df.close
            )
            plotter.buy_line(kline.df[buy_line]["low"])
            plotter.buy_label(kline.df[buy_label]["low"])
            plotter.sell_line(kline.df[sell_line]["high"])
            plotter.sell_label(kline.df[sell_label]["high"])

            # Plot buy/sell signals on higher time frames
            intervals = [datetime.timedelta(minutes=5), datetime.timedelta(minutes=15), datetime.timedelta(minutes=30), datetime.timedelta(hours=1), datetime.timedelta(hours=4), datetime.timedelta(days=1)]
            kline_interval_index = intervals.index(kline.interval)
            rbuy_line, rsell_line = buy_line.astype(int), sell_line.astype(int)
            for interval in intervals[kline_interval_index+1:]:
                okline = Kline(symbol, interval)
                obuy_line, _, osell_line, _ = indicator.mysignal(
                    okline.df.high, okline.df.low, okline.df.close
                )

                def combine_time_frames(a: pd.Series, b: pd.Series) -> pd.Series:
                    freq_a = a.index.to_series().diff().dropna().mode().iloc[0]
                    freq_b = b.index.to_series().diff().dropna().mode().iloc[0]
                    if freq_a > freq_b:
                        a, b = b, a
                    b_aligned = b.reindex(a.index, method='ffill').fillna(0).astype(int)  # Forward-fill and convert to int
                    return a + b_aligned  # Increment counter for overlapping true values

                rbuy_line = combine_time_frames(rbuy_line, obuy_line.astype(int))
                rsell_line = combine_time_frames(rsell_line, osell_line.astype(int))

            plotter.line(kline.df[rbuy_line  >= 3]["low"] * 0.99, color='blue', width=3)
            plotter.line(kline.df[rsell_line >= 3]["high"] * 1.01, color='blue', width=3)
            # plotter.line(kline.df[rsell_line]["high"] * 1.01, color='blue', width=3)


        else:
            raise ValueError(f"Unknown signal: {name}")

    first_free_row = 1
    for indicator_arg in indicators:
        name = indicator_arg[0]
        params = indicator_arg[1:]
        if name == "sma":
            plotter.set_ax(0)
            plotter.line(indicator.sma(kline.df.close, **parse_kwparams(params)))
        elif name == "ema":
            plotter.set_ax(0)
            plotter.line(indicator.ema(kline.df.close, **parse_kwparams(params)))
        elif name == "rsi":
            plotter.set_ax(first_free_row)
            first_free_row += 1
            plotter.line(indicator.rsi(kline.df.close, **parse_kwparams(params)))
        elif name == "srsi":
            plotter.set_ax(first_free_row)
            first_free_row += 1
            k, d = indicator.stochrsi(kline.df.close, **parse_kwparams(params))
            plotter.line(k, color='blue')
            plotter.line(d, color='red')
        elif name == "wavetrend":
            plotter.set_ax(first_free_row)
            first_free_row += 1
            wt1, wt2 = indicator.wavetrend(kline.df.high, kline.df.low, kline.df.close)
            plotter.line(wt1, color='green')
            plotter.line(wt2, color='red')
        else:
            raise ValueError(f"Unknown indicator: {name}")

    plotter.show()


def main():
    args = cli_parser().parse_args()
    plot(
        args.symbol,
        args.interval,
        lookback=args.lookback,
        offset=args.offset,
        indicators=args.indicator,
        signals=args.signal,
        update=args.update,
        live=args.live,
        replay=args.replay,
    )


if __name__ == "__main__":
    main()
