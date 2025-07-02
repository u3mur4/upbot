from functools import cache
import scipy.signal
import pandas as pd
import numpy as np
from rich.console import Console
from rich.table import Table
from rich import box

from upbot.kline import Kline


class Drawdown:
    def __init__(self, klines: list[Kline]) -> None:
        self.klines = klines

    @cache
    def df(self) -> pd.DataFrame:
        rows = []
        for kline in self.klines:
            x = kline.highs.to_numpy()

            indexes = scipy.signal.argrelextrema(x, comparator=np.greater, order=12)[0]
            peak_index = indexes[-1]
            for index in reversed(indexes[:-1]):
                if x[index] >= x[peak_index]:
                    peak_index = index
                else:
                    break

            peak = x[peak_index]
            current = x[-1]

            if current >= peak:
                drawdown_pct = (1 - (peak / current)) * 100
            else:
                drawdown_pct = (1 - (current / peak)) * -100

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
        pass

    def show_table(self):
        table = Table(show_header=True, box=box.SIMPLE, header_style="bold magenta")
        table.title = "Drawdowns"
        table.add_column("ID", style="dim")
        table.add_column("Symbol", style="dim")
        table.add_column("Peak", style="dim")
        table.add_column("Current", style="dim")
        table.add_column("Drawdown", style="dim")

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
