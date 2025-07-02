from functools import cache
import pandas as pd
import numpy as np
from rich.console import Console
from rich.table import Table
from rich import box

from upbot.kline import Kline
from upbot.plot import Plotter


class Drawdown:
    def __init__(self, klines: list[Kline]) -> None:
        self.klines = klines

    @cache
    def df(self) -> pd.DataFrame:
        rows = []
        for kline in self.klines:
            x = kline.highs.to_numpy()

            peak_index = np.argmax(x)

            peak = x[peak_index]
            current = x[-1]
            drawdown_pct = -((peak - current) / peak) * 100

            rows.append(
                {
                    "symbol": kline.symbol,
                    "peak": x[peak_index],
                    "peak_index": int(peak_index),
                    "current": x[-1],
                    "drawdown": drawdown_pct,
                }
            )

        df = pd.DataFrame(rows)
        df = df.sort_values(by=["drawdown"], ignore_index=True)
        return df

    def plot(self):
        plotter = Plotter(title="Drawdowns")

        def find_kline(symbol):
            for kline in self.klines:
                if kline.symbol == symbol:
                    return kline

        for id, row in self.df().iterrows():
            kline = find_kline(row["symbol"])
            data = kline.df.close.pct_change().cumsum() * 100
            line = plotter.line(data, legend=kline.symbol)
            plotter.label(
                data.iloc[[row["peak_index"]]],
                labels=pd.Series(len(data) * ["Peak"], index=data.index),
                color=line.opts['pen'].color(),
            )

        plotter.show()

    def show_table(self):
        table = Table(show_header=True, box=box.SIMPLE, header_style="bold magenta")
        table.title = "Drawdowns"
        table.add_column("ID")
        table.add_column("Symbol")
        table.add_column("Peak")
        table.add_column("Current")
        table.add_column("Drawdown")

        for id, row in self.df().iterrows():
            table.add_row(
                str(id),
                row["symbol"],
                f"{row['peak']:0.8f}",
                f"{row['current']:0.8f}",
                f"{row['drawdown']:+0.2f}%",
            )

        console = Console()
        console.print(table)
