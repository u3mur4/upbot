
from upbot.kline import Kline

def test():
    kline = Kline("LINKBTC")
    # kline.update()
    print(len(kline))
    # kline.limit("2023.01.01")
    print(kline[0])
    print(kline["2023-01-01T00:51:00"])
    print(kline[-1])


def main():
    test()


if __name__ == '__main__':
    main()