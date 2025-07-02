import argparse
from upbot.kline import Kline

def cli_parser():
    parser = argparse.ArgumentParser(description="Update kline data.")
    
    parser.add_argument(
        "--quote",
        default="usdt",
        help="Specify the quote currency to use (default: 'usdt')."
    )
    
    parser.add_argument(
        "--no-progress",
        action="store_true",
        help="Disable the progress indicator during the update process."
    )
    
    parser.add_argument(
        "--symbol",
        nargs="+",
        help="Limit to one or more symbols to update kline data for (e.g., 'BTC', 'ETH')."
    )
    
    parser.add_argument(
        "--top",
        type=int,
        help="Limit to the top n symbols by marketcap."
    )
    
    parser.add_argument(
        "--top-include-stable",
        action="store_true",
        help="Include stablecoins in the top list."
    )

    return parser

def main():
    args = cli_parser().parse_args()
    top = []
    if args.top:
        top = Kline.top_by_marketcap(args.top, quote=args.quote, exclude_stable=not args.top_include_stable)
    symbols = []
    if args.symbol:
        symbols = args.symbol
    Kline.update_batch(quote=args.quote, no_progress=args.no_progress, filter_symbols=symbols + top)

if __name__ == "__main__":
    main()