from ta.momentum import rsi, stochrsi
# from ta.trend import ema_indicator, sma_indicator
# from ta.volatility import average_true_range
import ta
import pandas as pd

def rsi(close: pd.Series, *args, **kwargs)-> pd.Series:
    return ta.momentum.rsi(close, *args, **kwargs)

# def stochrsi(close: pd.Series, *args, **kwargs) -> pd.Series:
#     return ta.momentum.stochrsi(close, *args, **kwargs)