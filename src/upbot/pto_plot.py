import numpy as np
import pandas as pd
import pyqtgraph as pg
from pyqtgraph.Qt import QtWidgets
from typing import Dict

def show_pto_plot(
    residence_data: Dict[pd.Timestamp, pd.DataFrame],
    interval_duration: pd.Timedelta,
    *,
    ohlc: pd.DataFrame = None,
    min_frac: float = 0.1,
    max_frac: float = 1.0,
    outline: bool = False,
    title: str = "Time Profile",
):
    """
    Fast Time\u2011Profile plot with green/red coloring driven by an OHLC DataFrame.

    Parameters
    ----------
    residence_data : dict[pd.Timestamp, DataFrame]
        Each DF must have columns
        ['price_bucket','bucket_height','time_spent_ratio'].
    interval_duration : pd.Timedelta
        Full candle width on the time axis.
    ohlc : pd.DataFrame, optional
        Must have index = the same pd.Timestamp keys as residence_data,
        and columns ['open', 'high', 'low', 'close', 'volume'].
        Bars with close>open will be green, else red.
    min_frac, max_frac : float
        Minimum/maximum bar\u2010width as fraction of interval_duration.
    outline : bool
        If True, draws a white outline around each candle.
    title : str
        Window title.
    """
    # helper to convert Timestamp \u2192 seconds
    to_secs = lambda ts: ts.value * 1e-9

    # setup PyQtGraph
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    win = pg.GraphicsLayoutWidget(show=True, title=title)
    plt = win.addPlot()
    plt.showGrid(x=True, y=True)
    plt.setLabel('bottom','Time')
    plt.setLabel('left','Price')
    date_axis = pg.graphicsItems.DateAxisItem.DateAxisItem(orientation='bottom')
    plt.setAxisItems({'bottom': date_axis})

    span = to_secs(interval_duration)
    half = span / 2.0

    # prepare two buckets: up vs down
    up_x, up_w, up_y0, up_h = [], [], [], []
    dn_x, dn_w, dn_y0, dn_h = [], [], [], []

    # iterate each interval
    for t, df in residence_data.items():
        if df.empty:
            continue

        df = df.sort_values('price_bucket')
        ratios = df['time_spent_ratio'].to_numpy()
        lo, hi = ratios.min(), ratios.max()
        if hi > lo:
            widths = min_frac*span + (ratios - lo)/(hi - lo)*(max_frac - min_frac)*span
        else:
            widths = np.full_like(ratios, 0.5*(min_frac + max_frac)*span)

        # determine up/down from OHLC DataFrame
        if ohlc is not None and t in ohlc.index:
            o = ohlc.at[t, 'open']
            c = ohlc.at[t, 'close']
            is_up = (c > o)
        else:
            # default if no OHLC provided or missing row
            is_up = True

        t_sec = to_secs(t)
        bottoms = df['price_bucket'].to_numpy() - df['bucket_height'].to_numpy()/2
        heights = df['bucket_height'].to_numpy()

        # dispatch into up or down lists
        target_x, target_w, target_y0, target_h = \
            (up_x, up_w, up_y0, up_h) if is_up else (dn_x, dn_w, dn_y0, dn_h)

        target_x.extend([t_sec]*len(widths))
        target_w.extend(widths)
        target_y0.extend(bottoms)
        target_h.extend(heights)

        # optional white outline per candle
        if outline:
            y0 = bottoms.min()
            rect = QtWidgets.QGraphicsRectItem(t_sec-half, y0, span, heights.sum())
            rect.setPen(pg.mkPen('w'))
            rect.setBrush(pg.mkBrush(0,0,0,0))
            plt.addItem(rect)

    # draw green (up) bars
    if up_x:
        plt.addItem(pg.BarGraphItem(
            x=np.array(up_x),
            height=np.array(up_h),
            width=np.array(up_w),
            y0=np.array(up_y0),
            brush=pg.mkBrush(0,200,0,200),
            pen=None
        ))

    # draw red (down) bars
    if dn_x:
        plt.addItem(pg.BarGraphItem(
            x=np.array(dn_x),
            height=np.array(dn_h),
            width=np.array(dn_w),
            y0=np.array(dn_y0),
            brush=pg.mkBrush(200,0,0,200),
            pen=None
        ))

    win.show()
    app.exec()
