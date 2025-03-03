from __future__ import annotations

import finplot as fplt
import pandas as pd

from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from upbot.kline import Kline


class Plotter:
    def __init__(self, title: str = None, rows:int=1) -> None:
        axs = fplt.create_plot(title=title, rows=rows)
        self.axs = axs if isinstance(axs, list) else [axs]

    def marker(self, data, color=None, style=None, legend=None, **kwargs):
        if data.empty:
            return
        fplt.plot(data, ax=self.axs[0], color=color, style=style, legend=legend, **kwargs)
    
    def buy_marker(self, data, **kwargs):
        self.marker(data, color='#4a5', style='^', legend='buy', width=2, **kwargs)
    
    def sell_marker(self, data, **kwargs):
        self.marker(data, color='#cf0e3b', style='v', legend='sell', width=2, **kwargs)

    def line(self, data, color=None, width=None, ax_index=None, **kwargs):
        if data.empty:
            return
        fplt.plot(data, ax=self.axs[ax_index or 0], color=color, style="-", width=width, **kwargs)
    
    def buy_line(self, data, **kwargs):
        self.line(data, color='#4a5', width=3, **kwargs)
    
    def sell_line(self, data, **kwargs):
        self.line(data, color='#cf0e3b', width=3, **kwargs)

    def label(self, data, labels, color=None):
        if data.empty:
            return
        fplt.labels(data, labels=labels, ax=self.axs[0], color=color)
    
    def buy_label(self, data):
        self.label(data, labels=pd.Series(len(data)*["Buy"], index=data.index), color='#4a5')
    
    def sell_label(self, data):
        self.label(data, labels=pd.Series(len(data)*["Sell"], index=data.index), color='#cf0e3b')

    def candlestick(self, kline: Kline):
        df = kline.df[["date", "open", "close", "high", "low"]]
        fplt.candlestick_ochl(df, ax=self.axs[0])

    def show(self):
        fplt.show()
