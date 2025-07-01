import argparse
from upbot.kline import update_klines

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

    return parser

def main():
    args = cli_parser().parse_args()
    update_klines(quote=args.quote, no_progress=args.no_progress, symbols=args.symbol)

if __name__ == "__main__":
    main()