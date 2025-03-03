from __future__ import annotations

import finplot as fplt

from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from upbot.kline import Kline


class Plotter:
    def __init__(self, kline: Kline, rows:int=1) -> None:
        self.kline = kline
        self.df = kline.df

        axs = fplt.create_plot(title=self.kline.symbol, rows=rows)
        self.axs = axs if isinstance(axs, list) else [axs]

    def marker(self, data, color=None, style=None, legend=None, **kwargs):
        fplt.plot(data['date'], data['y'], ax=self.axs[0], color=color, style=style, legend=legend, **kwargs)
    
    def buy_marker(self, data, **kwargs):
        self.marker(data, color='#4a5', style='^', legend='buy', width=2, **kwargs)
    
    def sell_marker(self, data, **kwargs):
        self.marker(data, color='#cf0e3b', style='v', legend='sell', width=2, **kwargs)

    # def label(self, y, text):
    #     df['text'] = pd.Series(["Sell" for _ in self.kline])
    #     fplt.labels(
    #         df[["date", "close", "text"]],
    #         ax=axs,
    #         color="#cf0e3b",
    #     )

    def candlestick(self):
        df = self.df[["date", "open", "close", "high", "low"]]
        fplt.candlestick_ochl(df, ax=self.axs[0])

    def show(self):
        fplt.show()
