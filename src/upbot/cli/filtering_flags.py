import argparse

from upbot.kline import Kline, KlineMeta


def add_filtering_flags(
    parser: argparse.ArgumentParser, interval=None, lookback=None, offset=None
):
    # Create a group for filtering-related arguments
    filtering_group = parser.add_argument_group("Filtering Options")

    # Optional argument for the quote currency
    filtering_group.add_argument(
        "--quote",
        default="usdt",
        help="Specify the quote currency to use (default: 'usdt').",
    )

    # Optional argument for data interval
    filtering_group.add_argument(
        "--interval",
        default=interval or "5m",
        help=f"The time interval between data points (e.g., '1m', '5m', '1h', '1d'). Default is '{interval or '5m'}'.",
    )

    # Optional argument for lookback period
    filtering_group.add_argument(
        "--lookback",
        default=lookback or "1y",
        help=f"The period to look back from the current time (e.g., '1d', '1w', '1m', '1y'). Default is '{lookback or '1y'}'.",
    )

    # Optional argument for offsetting the time from the most recent data
    filtering_group.add_argument(
        "--offset",
        default=offset,
        help="The time to offset from the most recent data (e.g., '1d', '3h').",
    )

    # Optional argument for filtering by minimum volume
    filtering_group.add_argument(
        "--volume",
        type=int,
        help="Filter data points based on minimum volume. Provide an integer value.",
    )

    # Optional argument for filtering by minimum price
    filtering_group.add_argument(
        "--price",
        type=float,
        help="Filter data points based on minimum price.",
    )

    # Optional argument for filtering by minimum number of bars
    filtering_group.add_argument(
        "--bar",
        type=int,
        help="Filter data points based on minimum number of bars. Provide an integer value.",
    )


def apply_filtering_flags(opts) -> list[Kline]:
    def meta_filter(meta: KlineMeta) -> bool:
        print(meta.symbol, meta.last_price, meta.avg_volume, meta.no_of_bars)
        if opts.volume is not None:
            return opts.volume <= meta.avg_volume
        if opts.price is not None:
            return opts.price < meta.last_price
        if opts.bar is not None:
            return opts.bar < meta.no_of_bars
        return False

    klines = list(
        Kline.load(interval=opts.interval, quote=opts.quote, meta_filter=meta_filter)
    )

    for kline in klines:
        kline.limit_by_loockback(lookback=opts.lookback, offset=opts.offset)

    return klines
