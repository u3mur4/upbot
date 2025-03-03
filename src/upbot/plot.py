from __future__ import annotations

import mplfinance as fplt

from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from upbot.kline import Kline


class Plotter:
    def __init__(self, kline: Kline) -> None:
        self.kline = kline
        self.rsi = False
        self.stock_rsi = False
        self.wavetrend = False

    def plot(self):
        df = self.kline.df.copy()
        df.set_index('date', inplace=True)
        print(df.head())

        fplt.plot(
            df,
            type="candle",
            style="charles",
            title=f"{self.kline.symbol}",
            ylabel="Price",
        )
