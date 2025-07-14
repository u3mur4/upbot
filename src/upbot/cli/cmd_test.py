from upbot.kline import Kline
from upbot.plot import Plotter
import finplot as fplt
import upbot.indicator as ind
import numpy as np
import pandas as pd

from sklearn.metrics.pairwise import cosine_similarity


def cos_similarity(a, b):
    # Reshape the data for cosine similarity calculation
    a = a.values.reshape(1, -1)
    b = b.values.reshape(1, -1)

    # Calculate cosine similarity
    similarity_matrix = cosine_similarity(a, b)

    return similarity_matrix[0][0]


def float_similarity(list1, list2):
    array1 = np.array(list1)
    array2 = np.array(list2)

    # Calculate the absolute difference between corresponding elements
    abs_diff = np.abs(array1 - array2)

    # Normalize the differences and calculate the average
    similarity = 1 - np.mean(abs_diff / np.maximum(np.abs(array1), np.abs(array2)))

    return similarity


def find_similarity(main, sub, stride):
    results = []

    window_size = len(sub)
    for i in range(0, len(main), stride):
        part_of_main = main[i : i + window_size]
        if len(part_of_main) != window_size:
            break
        if part_of_main.hasnans:
            continue
        results.append((part_of_main, cos_similarity(sub, part_of_main)))

    results.sort(key=lambda x: x[1], reverse=True)
    return results


def update_plot(plotter: Plotter, predicted: Kline):
    # update predicted candlestick
    plotter.set_live(0)
    plotter.set_ax(0)
    cp = plotter.candlestick(predicted.df)
    if cp is not None:
        cp.colors.update(dict(bull_body="#bfb", bull_shadow="#ada", bear_body="#fbc", bear_shadow="#dab"))

    # update wt
    plotter.set_live(1)
    plotter.set_ax(1)
    _, wt2 = ind.wavetrend(predicted.highs, predicted.lows, predicted.closes)
    plotter.line(wt2, color="#000000")

    plotter.set_live(None)


def get_predicted_kline(kline: Kline, window_size=100, stride=10, similar_index=0, no_predicted_candles=100):
    # find similiar wt values to last_wt_window
    _, wt2 = ind.wavetrend(kline.highs, kline.lows, kline.closes)
    last_wt_window = wt2[-window_size:]
    results = find_similarity(wt2[:-window_size], last_wt_window, stride)
    # for result in results[:10]:
    #     print(f'{result[1]:0.2f} {result[0].index[0]}')

    similar_wt = results[similar_index][0]
    similar_end_time = similar_wt.index[-1]
    similar_end_index = kline.find_closest_int_index(similar_end_time)

    # create kline with scaled candles
    predicted_kline = Kline(kline.symbol, kline.interval, load_cache=False)
    scale = kline[-window_size - 1].close / kline[similar_end_time].close
    open_time = kline[-1].open_time
    for bar in kline[similar_end_index : similar_end_index + no_predicted_candles]:
        predicted_kline.append(open_time, bar.open * scale, bar.high * scale, bar.low * scale, bar.close * scale)
        open_time += kline.interval

    return predicted_kline, similar_wt, last_wt_window


def similiar():
    # kline = Kline("LINKUSDT", "5m")
    # kline.update()
    # return

    window_size = 50
    stride = 10
    no_predicted_candles = 50
    similiar_index = 0

    kline = Kline("LINKUSDT", "15m")
    kline.limit_by_time("2020.01.01", "2023.11.27")

    predicted_kline, similar_wt, last_wt_window = get_predicted_kline(
        kline, window_size=window_size, stride=stride, similar_index=similiar_index, no_predicted_candles=no_predicted_candles
    )

    original = Kline(kline.symbol, kline.interval)

    # add fake prediction candle to make sure plotting will work
    while original[-1].open_time < predicted_kline[-1].open_time:
        original.append(original[-1].open_time + original.interval, None, None, None, None)

    plotter = Plotter(rows=2, live=2)

    plotter.candlestick(original.df)

    _, wt2 = ind.wavetrend(original.highs, original.lows, original.closes)
    plotter.set_ax(1)
    plotter.line(wt2, color="#cf0e3b")
    # plotter.line(similar_wt, color='#000000')

    # plot first X prediction wt in differrent color
    for i in range(1):
        # similiar_wt = results[i][0].copy()
        moved_last_window = pd.Series(last_wt_window.values, index=similar_wt.index)
        plotter.line(moved_last_window, color="#000000")
        fplt.add_text((moved_last_window.index[0], moved_last_window[0]), f"{i}", color="#bb7700", ax=plotter.ax)

    update_plot(plotter, predicted_kline)

    # def callback_click(x, y):
    #     nonlocal similiar_index
    #     similiar_index += 1
    #     print(similiar_index)
    #     predicted_kline, similar_wt, last_wt_window = get_predicted_kline(kline, window_size=window_size, stride=stride, similar_index=similiar_index, no_predicted_candles=no_predicted_candles)
    #     update_plot(plotter, predicted_kline)
    # fplt.set_mouse_callback(callback_click)
    # # fplt.timer_callback(lambda: update(), 3)

    plotter.show()

    # pl.h_line(kline[-window_size].open_time)


def main():
    similiar()


if __name__ == "__main__":
    main()
