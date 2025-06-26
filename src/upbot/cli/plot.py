from upbot.kline import Kline
import argparse
import datetime


def cli_parser():
    parser = argparse.ArgumentParser(
        description="A tool to plot crypto data and apply technical indicators and signals."
    )

    # Required positional argument for the crypto symbol
    parser.add_argument(
        "symbol",
        type=str,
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
    live: bool = False,
    replay: int | None = None,
):
    kline = Kline(symbol, interval)
    kline.limit_by_loockback(lookback, offset)
    kline.plot()


def main():
    args = cli_parser().parse_args()
    plot(args.symbol, args.interval)


if __name__ == "__main__":
    main()
