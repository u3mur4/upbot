from upbot.pnl import calculator_main
import argparse


def cli_parser():
    parser = argparse.ArgumentParser(description="pnl calculator")

    # Required positional argument for the crypto symbol
    parser.add_argument(
        "symbol",
        type=str,
        help="The crypto symbol or ticker to calculate pnl for.",
    )

    return parser


def main():
    args = cli_parser().parse_args()
    calculator_main(args.symbol)


if __name__ == "__main__":
    main()
