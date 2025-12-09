import typer
import finplot as fplt
import pandas as pd
from sklearn.metrics.pairwise import cosine_similarity

from upbot.kline import Kline
from upbot.plot import Plotter
import upbot.indicator as ind

app = typer.Typer()


def cos_similarity(a, b):
    a = a.values.reshape(1, -1)
    b = b.values.reshape(1, -1)
    similarity_matrix = cosine_similarity(a, b)
    return similarity_matrix[0][0]


def find_similarity(main, sub, stride):
    results = []
    window_size = len(sub)
    for i in range(0, len(main), stride):
        part_of_main = main[i : i + window_size]
        if len(part_of_main) != window_size or part_of_main.hasnans:
            continue
        results.append((part_of_main, cos_similarity(sub, part_of_main)))
    results.sort(key=lambda x: x[1], reverse=True)
    return results


def update_plot(plotter: Plotter, predicted: Kline):
    plotter.set_live(0)
    plotter.set_ax(0)
    cp = plotter.candlestick(predicted.df)
    if cp is not None:
        cp.colors.update(dict(bull_body="#bfb", bull_shadow="#ada", bear_body="#fbc", bear_shadow="#dab"))

    plotter.set_live(1)
    plotter.set_ax(1)
    _, wt2 = ind.wavetrend(predicted.highs, predicted.lows, predicted.closes)
    plotter.line(wt2, color="#000000")
    plotter.set_live(None)


def get_predicted_kline(kline: Kline, window_size=100, stride=10, similar_index=0, no_predicted_candles=100):
    _, wt2 = ind.wavetrend(kline.highs, kline.lows, kline.closes)
    last_wt_window = wt2[-window_size:]
    results = find_similarity(wt2[:-window_size], last_wt_window, stride)

    similar_wt = results[similar_index][0]
    similar_end_time = similar_wt.index[-1]
    similar_end_index = kline.find_closest_int_index(similar_end_time)

    predicted_kline = Kline(kline.symbol, kline.interval, load_cache=False)
    scale = kline[-window_size - 1].close / kline[similar_end_time].close
    open_time = kline[-1].open_time
    for bar in kline[similar_end_index : similar_end_index + no_predicted_candles]:
        predicted_kline.append(open_time, bar.open * scale, bar.high * scale, bar.low * scale, bar.close * scale)
        open_time += kline.interval

    return predicted_kline, similar_wt, last_wt_window


@app.command()
def test(
    symbol: str = typer.Argument("LINKUSDT", help="Crypto symbol to test."),
    interval: str = typer.Option("15m", help="Time interval for k-lines."),
    start_date: str = typer.Option("2020.01.01", help="Start date for historical data."),
    end_date: str = typer.Option("2023.11.27", help="End date for historical data."),
    window_size: int = typer.Option(50, help="Window size for similarity analysis."),
    stride: int = typer.Option(10, help="Stride for sliding window."),
    similar_index: int = typer.Option(0, help="Index of similar pattern to use."),
    no_predicted_candles: int = typer.Option(50, help="Number of candles to predict."),
):
    kline = Kline(symbol, interval)
    kline.limit_by_time(start_date, end_date)

    predicted_kline, similar_wt, last_wt_window = get_predicted_kline(
        kline, window_size=window_size, stride=stride, similar_index=similar_index, no_predicted_candles=no_predicted_candles
    )

    original = Kline(kline.symbol, kline.interval)
    while original[-1].open_time < predicted_kline[-1].open_time:
        original.append(original[-1].open_time + original.interval, None, None, None, None)

    plotter = Plotter(rows=2, live=2)
    plotter.candlestick(original.df)

    _, wt2 = ind.wavetrend(original.highs, original.lows, original.closes)
    plotter.set_ax(1)
    plotter.line(wt2, color="#cf0e3b")

    moved_last_window = pd.Series(last_wt_window.values, index=similar_wt.index)
    plotter.line(moved_last_window, color="#000000")
    fplt.add_text((moved_last_window.index[0], moved_last_window[0]), f"{similar_index}", color="#bb7700", ax=plotter.ax)

    update_plot(plotter, predicted_kline)
    plotter.show()


if __name__ == "__main__":
    app()
