import argparse
from upbot.cli.filtering_flags import add_filtering_flags, apply_filtering_flags
from upbot.analysis.drawdown import Drawdown


def cli_parser():
    parser = argparse.ArgumentParser(
        description="Identify outperformer markets based on specified criteria."
    )

    parser.add_argument(
        "--metric",
        choices=["drawdown", "price", "volume", "growth"],
        default="growth",
        help="Specify the metric to identify outperformers (e.g., 'price', 'volume', or 'growth'). Default is 'growth'.",
    )

    parser.add_argument(
        "--plot",
        action="store_true",
        help="Display a visual plot of the market analysis.",
    )

    parser.add_argument(
        "--keep-underperformers",
        action="store_true",
        help="Keep underperforming markets instead of removing them (default is to remove).",
    )

    add_filtering_flags(parser, lookback="2w")

    return parser


def main():
    args = cli_parser().parse_args()
    klines = apply_filtering_flags(args)

    if args.metric == "drawdown":
        analyzer = Drawdown(klines)
    else:
        raise ValueError(f"Invalid metric: {args.metric}")

    analyzer.show_table()

    if args.plot:
        analyzer.plot()

if __name__ == "__main__":
    main()
