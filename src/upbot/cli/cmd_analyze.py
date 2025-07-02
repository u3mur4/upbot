import argparse
from upbot.cli.filtering_flags import add_filtering_flags, apply_filtering_flags
from upbot.analysis.drawdown import Drawdown
from upbot.analysis.coorelation import Coorelation
from upbot.analysis.performance import Performance
from upbot.analysis.wick import Wick
from upbot.analysis.insight import Insight


def cli_parser():
    parser = argparse.ArgumentParser(
        description="Identify outperformer markets based on specified criteria."
    )

    choices = ["drawdown", "coorelation", "performance", "wick", "insight"]
    parser.add_argument(
        "--metric",
        choices=choices,
        default="growth",
        help=f"Specify the metric to identify outperformers (e.g., {", ".join(choices)}). Default is 'growth'.",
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
    elif args.metric == "coorelation":
        analyzer = Coorelation(klines)
    elif args.metric == "performance":
        analyzer = Performance(klines)
    elif args.metric == "wick":
        analyzer = Wick(klines)
    elif args.metric == "insight":
        analyzer = Insight(klines)
    else:
        raise ValueError(f"Invalid metric: {args.metric}")

    if hasattr(analyzer, "show_table"):
        analyzer.show_table()
    else:
        # Set options to display all columns
        import pandas as pd
        pd.set_option('display.max_columns', None)  # Show all columns
        pd.set_option('display.expand_frame_repr', False)  # Prevent wrapping to new lines
        df = analyzer.get()
        print(df)

    if args.plot:
        if hasattr(analyzer, "plot"):
            analyzer.plot()
        else:
            print("Metric does not support plotting.")

if __name__ == "__main__":
    main()
