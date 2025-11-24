'''
CLI command for generating and displaying a Time Profile plot.
'''

import pandas as pd
import typer

from upbot.analysis.residence import PriceResidence
from upbot import KlineManager
from upbot.pto_plot import show_pto_plot

app = typer.Typer()


@app.command()
def pto_plot(
    symbol: str = typer.Argument(..., help="The crypto symbol (e.g., 'BTCUSDT')"),
    interval: str = typer.Option(
        "4h", "--interval", "-i", help="The main interval for the profile candles (e.g., '4h', '1D')"
    ),
    buckets: int = typer.Option(
        10, "--buckets", "-b", help="Number of vertical price buckets per candle"
    ),
):
    """
    Generates and displays a Time Profile plot for a given symbol.

    This command fetches historical data, calculates the price residence for each
    time interval, and then visualizes it as a time profile chart.
    """
    # 1. Fetch the data
    # We need fine-grained data to build the profiles, so we fetch 5-minute klines.
    kline_manager = KlineManager()
    kline = kline_manager.load_kline(symbol)
    # kline = kline["2025-06-01":]
    df = kline.df

    if df.empty:
        print(f"No data found for symbol {symbol} with interval 5m.")
        raise typer.Exit()

    # 2. Calculate the price residence profiles
    residence_analyzer = PriceResidence(df)
    residence_data = residence_analyzer.calculate(
        target_interval=interval, num_buckets=buckets
    )
    print(f"Generated {len(residence_data)} time profile data entries for {symbol} with interval {interval}.")
    print(residence_data[list(residence_data.keys())[0]])

    if not residence_data:
        print(
            f"Could not generate any time profile data for {symbol} with interval {interval}."
        )
        raise typer.Exit()

    # 3. Show the plot
    interval_duration = pd.to_timedelta(interval)
    show_pto_plot(
        residence_data,
        interval_duration,
        title=f"{symbol} {interval} Time Profile",
        ohlc=kline.resample(interval).df
    )


if __name__ == "__main__":
    app()
