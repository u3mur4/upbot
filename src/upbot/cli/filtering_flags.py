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
    
    # Optional argument for filtering by symbols
    filtering_group.add_argument(
        "--symbol",
        nargs="+",
        help="Limit to one or more symbols to update kline data for (e.g., 'BTC', 'ETH')."
    )
    
    # Optional argument for filtering by marketcap
    filtering_group.add_argument(
        "--top",
        type=int,
        help="Limit to the top n symbols by marketcap."
    )
    
    filtering_group.add_argument(
        "--top-include-stable",
        action="store_true",
        help="Include stablecoins in the top list."
    )


def apply_filtering_flags(args) -> list[Kline]:
    def meta_filter(meta: KlineMeta) -> bool:
        if args.volume is not None:
            return args.volume <= meta.avg_volume
        if args.price is not None:
            return args.price < meta.last_price
        if args.bar is not None:
            return args.bar < meta.no_of_bars
        return False

    top = []
    if args.top:
        top = Kline.top_by_marketcap(args.top, quote=args.quote, exclude_stable=not args.top_include_stable)
    symbols = []
    if args.symbol:
        symbols = args.symbol

    symbols = Kline.cached_symbols(quote=args.quote, filter_symbols=symbols + top)

    klines = list(
        Kline.load(filter_symbols=symbols, interval=args.interval, quote=args.quote, meta_filter=meta_filter)
    )

    for kline in klines:
        kline.limit_by_loockback(lookback=args.lookback, offset=args.offset)

    return klines
