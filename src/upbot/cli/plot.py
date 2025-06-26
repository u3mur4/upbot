from upbot.kline import Kline
import argparse


def cli_parser():
    parser = argparse.ArgumentParser(description="plot")
    parser.add_argument("symbol", type=str)
    parser.add_argument("--interval", type=str, default="5m")
    return parser


def plot(args):
    kline = Kline(args.symbol, args.interval)
    kline.plot()


def main():
    plot(cli_parser().parse_args())


if __name__ == "__main__":
    main()
