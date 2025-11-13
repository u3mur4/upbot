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