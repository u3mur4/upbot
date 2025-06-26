from upbot.kline import Kline

def main():
    kline = Kline("LINKBTC")

    print(kline.symbol)
    print(kline.interval)
    print(kline.interval_str)
    print(f'len: {len(kline)}')
    print(kline[0])
    print(kline[0] + kline.interval)
    print(kline[-1])

    for bar in kline[5:10]:
        print(bar)

    print(Kline.cache_dir())
    print(Kline.cache_file(kline.symbol))

    print("interval")
    kline.interval = "1h"
    print(kline[0])
    print(kline[1])
    print(kline[-1])
    print(f'len: {len(kline)}')


    print("limit")
    kline.limit_by_time("2023.01.01")
    print(kline[0])
    print(kline[-1])
    print(f'len: {len(kline)}')

    kline.plot()

    # kline.update()



if __name__ == '__main__':
    main()