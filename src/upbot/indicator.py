# from ta.momentum import rsi, stochrsi
import ta.momentum as momentum
import ta.trend as trend
# from ta.trend import ema_indicator, sma_indicator
# from ta.volatility import average_true_range
import ta
import pandas as pd

def ema(close: pd.Series, *args, **kwargs)-> pd.Series:
    return trend.ema_indicator(close, *args, **kwargs)

def sma(close: pd.Series, *args, **kwargs)-> pd.Series:
    return trend.sma_indicator(close, *args, **kwargs)

def rsi(close: pd.Series, *args, **kwargs)-> pd.Series:
    return momentum.rsi(close, *args, **kwargs)

def stochrsi(close: pd.Series, *args, **kwargs) -> tuple[pd.Series, pd.Series]:
    srsi = momentum.StochRSIIndicator(close, *args, **kwargs)
    k, d = srsi.stochrsi_k() * 100, srsi.stochrsi_d() * 100
    return k, d

def average(*datas: tuple[pd.Series]):
    # Ensure all Series have the same index
    for series in datas[1:]:
        if not datas[0].index.equals(series.index):
            raise ValueError("All Series must have the same index")

    # Calculate the average of values across Series
    avg_values = sum(series.values for series in datas) / len(datas)

    return pd.Series(avg_values, index=datas[0].index)

    
def wavetrend(high: pd.Series, low: pd.Series, close: pd.Series) -> tuple[pd.Series, pd.Series]:
    n1 = 10  # Channel Length
    n2 = 21  # Average Length
    ap = (high + low + close) / 3.0
    esa = ema(ap, window=n1)
    d = ema(abs(ap - esa), n1)
    ci = (ap - esa) / (0.015 * d)
    tci = ema(ci, n2)
    wt1 = tci
    wt2 = sma(wt1, 4)
    return wt1, wt2

def pivotlow(x: pd.Series, time_period=14) -> pd.Series:
    result = []
    for index, low in enumerate(x):
        if index < time_period:
            result.append(False)
        else:
            result.append(min(x[index - time_period: index + 1]) == low)
    return pd.Series(result, index=x.index)
    
def pivothigh(x: pd.Series, time_period=14) -> pd.Series:
    result = []
    for index, high in enumerate(x):
        if index < time_period:
            result.append(False)
        else:
            result.append(max(x[index - time_period: index + 1]) == high)

    return pd.Series(result, index=x.index)

def mysignal(high: pd.Series, low: pd.Series, close: pd.Series):
    wt1, wt2 = wavetrend(high, low, close)
    k, d = stochrsi(close)
    plow = pivotlow(low)
    phigh = pivothigh(high)

    avg_wt = average(wt1, wt2)
    avg_kd = average(k, d)

    buy_line_mask = (avg_wt <= -50) & (avg_kd <= 20)
    buy_label_mask = buy_line_mask & plow

    sell_line_mask = (avg_wt >= 50) & (avg_kd >= 75)
    sell_label_mask = sell_line_mask & phigh

    return buy_line_mask, buy_label_mask, sell_line_mask, sell_label_mask