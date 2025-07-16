from __future__ import annotations

import finplot as fplt
import pandas as pd


class Plotter:
    def __init__(self, title: str = None, rows: int = 1, live=None) -> None:
        axs = fplt.create_plot(title=title, rows=rows)
        self.axs = axs if isinstance(axs, list) else [axs]
        self.ax = self.axs[0]
        self.lives = fplt.live(live) if live else []
        self.base = fplt

    def set_live(self, index):
        self.base = fplt if index is None else self.lives[index]

    def set_ax(self, index: int, overlay: bool = False, **overlay_kwargs):
        ax = self.axs[index]
        if overlay:
            ax = ax.overlay(**overlay_kwargs)
        self.ax = ax
        return ax

    def marker(self, data, color=None, style=None, legend=None, **kwargs):
        if data.empty:
            return
        return self.base.plot(data, ax=self.ax, color=color, style=style, legend=legend, **kwargs)

    def buy_marker(self, data, **kwargs):
        return self.marker(data, color="#4a5", style="^", legend="buy", width=2, **kwargs)

    def sell_marker(self, data, **kwargs):
        return self.marker(data, color="#cf0e3b", style="v", legend="sell", width=2, **kwargs)

    def line(self, data, color=None, width=1, **kwargs):
        if hasattr(data, "empty") and data.empty:
            return
        return self.base.plot(data, ax=self.ax, color=color, style="-", width=width, **kwargs)

    def h_line(self, time):
        return self.base.add_line((time, 10), (time, 20), color="#993", ax=self.ax)

    def buy_line(self, data, **kwargs):
        return self.line(data, color="#4a5", width=3, **kwargs)

    def sell_line(self, data, **kwargs):
        return self.line(data, color="#cf0e3b", width=3, **kwargs)

    def label(self, data, labels, color=None, **kwargs):
        if data.empty:
            return
        return self.base.labels(data, labels=labels, ax=self.ax, color=color, **kwargs)

    def buy_label(self, data):
        return self.label(data, labels=pd.Series(len(data) * ["Buy"], index=data.index), color="#4a5")

    def sell_label(self, data):
        return self.label(data, labels=pd.Series(len(data) * ["Sell"], index=data.index), color="#cf0e3b")

    def candlestick(self, data, *args, **kwargs):
        return self.base.candlestick_ochl(data["open close high low".split()], ax=self.ax)

    def show(self):
        fplt.show()
