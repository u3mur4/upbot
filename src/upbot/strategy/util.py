import pandas as pd
import seaborn as sns
import matplotlib.pyplot as plt


def kline_to_bt_columns(df: pd.DataFrame) -> pd.DataFrame:
    """
    Convert DataFrame columns from kline format to backtesting format.

    Parameters:
    df (DataFrame): DataFrame with kline columns.

    Returns:
    DataFrame: DataFrame with backtesting columns.
    """
    return df.rename(columns={"open": "Open", "high": "High", "low": "Low", "close": "Close", "volume": "Volume"})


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
    return series.reindex(index, method="ffill")  # Forward fill to maintain continuity


def plot_optimization_heatmap(optimization_stats):
    """
    Generates and displays a 2D heatmap from backtesting.py optimization results.

    This function intelligently handles results from optimizations with 2 or 3 parameters.
    - For 2 params, it plots a direct heatmap.
    - For 3+ params, it finds the best value of the first param and plots a
      heatmap of the remaining two.
    """
    try:
        results = optimization_stats["_results"]

        # Get the names of the parameters that were optimized
        param_names = [
            col for col in results.columns if col not in ["_equity_final", "_equity_peak", "_trade_id", "Sharpe Ratio"]
        ]  # Add other metrics if you use them

        if len(param_names) < 2:
            print("Need at least 2 parameters to plot a heatmap.")
            return

        # For 3+ params, slice by the best value of the first parameter
        if len(param_names) > 2:
            best_params = optimization_stats["_strategy"]
            first_param_name = param_names[0]
            best_value = getattr(best_params, first_param_name)

            results = results[results[first_param_name] == best_value]

            x_param, y_param = param_names[2], param_names[1]
            title = f"Sharpe Ratio Heatmap ({first_param_name} = {best_value})"
        else:
            # For 2 params, use them directly
            x_param, y_param = param_names[1], param_names[0]
            title = "Sharpe Ratio Heatmap"

        heatmap_data = results.pivot_table(index=y_param, columns=x_param, values="Sharpe Ratio")

        plt.figure(figsize=(10, 8))
        sns.heatmap(heatmap_data, annot=True, cmap="viridis", fmt=".2f")
        plt.title(title)
        plt.show()

    except Exception as e:
        print(f"Could not generate heatmap: {e}")
