from typing import List, Optional

import typer

from upbot.kline import Kline, LiveKline
from upbot.plot import Plotter
import upbot.indicator as indicator

app = typer.Typer()


def _parse_kwparams(params):
    return {key: (int(value) if value.isdigit() else value) for param in params for key, value in [param.split("=")]}


def _add_signals(plotter, kline, signals):
    if not signals:
        return
    for signal_arg in signals:
        name, *params = signal_arg.split()
        if name == "mysignal":
            buy_line, buy_label, sell_line, sell_label = indicator.reverso(kline.df.high, kline.df.low, kline.df.close)
            plotter.buy_line(kline.df[buy_line]["low"])
            plotter.buy_label(kline.df[buy_label]["low"])
            plotter.sell_line(kline.df[sell_line]["high"])
            plotter.sell_label(kline.df[sell_label]["high"])
        else:
            raise ValueError(f"Unknown signal: {name}")


def _add_indicators(plotter, kline, indicators):
    if not indicators:
        return
    first_free_row = 1
    for indicator_arg in indicators:
        name, *params = indicator_arg.split()
        if name == "sma":
            plotter.set_ax(0)
            plotter.line(indicator.sma(kline.df.close, **_parse_kwparams(params)))
        elif name == "ema":
            plotter.set_ax(0)
            plotter.line(indicator.ema(kline.df.close, **_parse_kwparams(params)))
        elif name == "rsi":
            plotter.set_ax(first_free_row)
            first_free_row += 1
            plotter.line(indicator.rsi(kline.df.close, **_parse_kwparams(params)))
        elif name == "srsi":
            plotter.set_ax(first_free_row)
            first_free_row += 1
            k, d = indicator.stochrsi(kline.df.close, **_parse_kwparams(params))
            plotter.line(k, color="blue")
            plotter.line(d, color="red")
        elif name == "wavetrend":
            plotter.set_ax(first_free_row)
            first_free_row += 1
            wt1, wt2 = indicator.wavetrend(kline.df.high, kline.df.low, kline.df.close)
            plotter.line(wt1, color="green")
            plotter.line(wt2, color="red")
        else:
            raise ValueError(f"Unknown indicator: {name}")


@app.command()
def plot(
    symbol: str = typer.Argument(..., help="The crypto symbol or ticker to plot."),
    interval: str = typer.Option("5m", help="The time interval between data points."),
    lookback: str = typer.Option("1y", help="The period to look back from the current time."),
    offset: Optional[str] = typer.Option(None, help="The time to offset from the most recent data."),
    indicators: Optional[List[str]] = typer.Option(None, "--indicator", help="Add a technical indicator to the plot."),
    signals: Optional[List[str]] = typer.Option(None, "--signal", help="Add a signal to the plot."),
    update: bool = typer.Option(False, "--update", help="Update kline data."),
    live: bool = typer.Option(False, "--live", help="Enable live data streaming."),
    replay: Optional[str] = typer.Option(None, help="Replay mode to simulate historical data."),
):
    if replay:
        raise NotImplementedError

    if live:
        kline = LiveKline(symbol, interval)
    else:
        kline = Kline(symbol, interval)
        if update:
            kline.update()

    kline.limit_by_loockback(lookback, offset)

    requires_new_row = ["rsi", "srsi", "wavetrend"]
    required_row_count = sum(any(indicator in requires_new_row for indicator in sub_array)
                             for sub_array in (indicators or []) + (signals or []))

    plotter = Plotter(live=live, rows=required_row_count + 1)
    plotter.candlestick(kline.df)

    _add_signals(plotter, kline, signals)
    _add_indicators(plotter, kline, indicators)

    plotter.show()


if __name__ == "__main__":
    app()
