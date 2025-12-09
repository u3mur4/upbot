from functools import cache
import pandas as pd

from upbot.strategy.util import create_ternary_signal, map_series_to_index
from upbot.indicator import reverso


# @cache
def reverso_signal(ohlc: pd.DataFrame, period: str) -> tuple[pd.Series, pd.Series]:
    ohcl_daily = ohlc.resample(period).agg({"Open": "first", "High": "max", "Low": "min", "Close": "last"}).dropna()

    buy_line, buy_label, sell_line, sell_label = reverso(ohcl_daily["High"], ohcl_daily["Low"], ohcl_daily["Close"])

    label_signal = create_ternary_signal(buy_label, sell_label)
    label = map_series_to_index(ohlc.index, label_signal)

    line_signal = create_ternary_signal(buy_line, sell_line)
    line = map_series_to_index(ohlc.index, line_signal)

    return label, line
