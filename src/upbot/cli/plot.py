from upbot.kline import Kline

def plot(symbol, interval):
    kline = Kline(symbol, interval)
    kline.plot()


def main():
    plot("LINKBTC", "5m")


if __name__ == '__main__':
    main()