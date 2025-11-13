import pandas as pd

def kline_to_bt_columns(df: pd.DataFrame) -> pd.DataFrame:
    """
    Convert DataFrame columns from kline format to backtesting format.
    
    Parameters:
    df (DataFrame): DataFrame with kline columns.
    
    Returns:
    DataFrame: DataFrame with backtesting columns.
    """
    return df.rename(columns={
        'open': 'Open',
        'high': 'High',
        'low': 'Low',
        'close': 'Close',
        'volume': 'Volume'
    })

def create_ternary_signal(buy_signal: pd.Series, sell_signal: pd.Series) -> pd.Series:
    """
    Convert buy and sell signals to a single signal series for backtesting.
    
    Parameters:
    buy_signal (Series): Series with buy signals.
    sell_signal (Series): Series with sell signals.
    
    Returns:
    Series: Series with combined signals.
    """
    signal = pd.Series(0, index=buy_signal.index)
    signal[buy_signal] = 1
    signal[sell_signal] = -1
    return signal

def map_series_to_index(index, series: pd.Series) -> pd.Series:
    """
    Resample a pandas Series to a new index.
    
    Parameters:
    index (Index): New index for resampling.
    series (Series): Series to be resampled.
    
    Returns:
    Series: Resampled Series with the new index.
    """
    return series.reindex(index, method='ffill')  # Forward fill to maintain continuity