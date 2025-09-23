from __future__ import annotations

import finplot as fplt
import pandas as pd
from typing import Any

class Plotter:
    """A high-level wrapper around finplot to simplify common financial plotting tasks."""

    # --- Configurable colors and styles as class attributes ---
    BUY_COLOR = "#26a69a"  # Green
    SELL_COLOR = "#ef5350" # Red
    LINE_COLOR = "#0077ff" # Blue
    LABEL_COLOR = "#333333"

    def __init__(self, title: str = None, rows: int = 1, live: bool | int | None = None) -> None:
        """
        Initializes the plot.

        Args:
            title: The title of the plot window.
            rows: The number of stacked axes to create.
            live: If True or an integer, enables live plotting.
        """
        axs = fplt.create_plot(title=title, rows=rows)
        self.axs = axs if isinstance(axs, list) else [axs]
        self.ax = self.axs[0]  # Default to the first axis
        self.lives = fplt.live(live) if live else []
        self.base: Any = fplt  # The current plotting object (fplt or a live instance)

    def set_live(self, index: int | None):
        """
        Selects a live plot instance to draw on.

        Args:
            index: The index of the live plot. If None, reverts to static plotting.
        """
        if index is None:
            self.base = fplt
            return
            
        if not 0 <= index < len(self.lives):
            raise IndexError(f"Live plot index {index} is out of bounds. Available: {len(self.lives)}")
        self.base = self.lives[index]

    def set_ax(self, index: int, overlay: bool = False, **overlay_kwargs) -> fplt.Ax:
        """
        Sets the active axis to draw on.

        Args:
            index: The index of the axis.
            overlay: If True, creates and uses an overlay axis.
        
        Returns:
            The newly active axis object.
        """
        if not 0 <= index < len(self.axs):
            raise IndexError(f"Axis index {index} is out of bounds. Available: {len(self.axs)}")

        ax = self.axs[index]
        if overlay:
            ax = ax.overlay(**overlay_kwargs)
        self.ax = ax
        return ax

    def marker(self, data: pd.Series, style: str, color: str | None = None, legend: str | None = None, **kwargs):
        """Plots markers on the active axis."""
        if data.empty:
            return
        return self.base.plot(data, ax=self.ax, style=style, color=color, legend=legend, **kwargs)

    def buy_marker(self, data: pd.Series, **kwargs):
        """Plots standard 'buy' markers (upward triangles)."""
        return self.marker(data, style="^", color=self.BUY_COLOR, legend="buy", width=2, **kwargs)

    def sell_marker(self, data: pd.Series, **kwargs):
        """Plots standard 'sell' markers (downward triangles)."""
        return self.marker(data, style="v", color=self.SELL_COLOR, legend="sell", width=2, **kwargs)

    def line(self, data: pd.Series | pd.DataFrame, color: str | None = None, width: int = 1, **kwargs):
        """Plots a line on the active axis."""
        if hasattr(data, "empty") and data.empty:
            return
        return self.base.plot(data, ax=self.ax, color=color, style="-", width=width, **kwargs)

    def v_line(self, time: pd.Timestamp, color: str = "#999933"):
        """Draws a vertical line at a specific time."""
        # Get the y-range of the current axis view to draw the line across the full height
        y_min, y_max = self.ax.vb.viewRect().top(), self.ax.vb.viewRect().bottom()
        return self.base.add_line((time, y_min), (time, y_max), color=color, ax=self.ax)

    def h_line(self, price: float, color: str = "#999933"):
        """Draws a horizontal line at a specific price level."""
        # Get the x-range of the current axis view to draw the line across the full width
        x_min, x_max = self.ax.vb.viewRect().left(), self.ax.vb.viewRect().right()
        return self.base.add_line((x_min, price), (x_max, price), color=color, ax=self.ax)

    def label(self, data: pd.Series, labels: pd.Series, color: str | None = None, **kwargs):
        """Places text labels on the plot."""
        if data.empty:
            return
        return self.base.labels(data, labels=labels, ax=self.ax, color=color, **kwargs)

    def buy_label(self, data: pd.Series):
        """Places standard 'Buy' labels."""
        labels = pd.Series(["Buy"] * len(data), index=data.index)
        return self.label(data, labels=labels, color=self.BUY_COLOR)

    def sell_label(self, data: pd.Series):
        """Places standard 'Sell' labels."""
        labels = pd.Series(["Sell"] * len(data), index=data.index)
        return self.label(data, labels=labels, color=self.SELL_COLOR)

    def candlestick(self, data: pd.DataFrame, **kwargs):
        """Plots candlestick data from a DataFrame with [open, close, high, low] columns."""
        # Check for required columns
        required_cols = {"open", "close", "high", "low"}
        if not required_cols.issubset(data.columns):
            raise ValueError(f"Candlestick data must contain columns: {required_cols}")
        
        return self.base.candlestick_ochl(data[["open", "close", "high", "low"]], ax=self.ax, **kwargs)

    def show(self):
        """Displays the plot window."""
        fplt.show()