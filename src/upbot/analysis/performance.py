from functools import cache
import pandas as pd
from scipy import stats
import finplot as fplt
from rich.console import Console
from rich.table import Table
from rich.style import Style
from rich import box
import matplotlib.colors as mcolors

from upbot.kline import Kline


class Performance:
    def __init__(self, klines: list[Kline], remove_underperformes=False) -> None:
        self.klines = klines
        self.remove_underperformers = remove_underperformes

    @cache
    def get(self) -> pd.DataFrame:
        # Initialize an empty list to hold the final performance values for each symbol
        performance_data = []

        # Loop over each kline to compute cumulative product (cumprod) and extract the last value
        for kline in self.klines:
            # Calculate cumulative product based on percentage change of close prices
            cumprod = (kline.df.close.pct_change() + 1).cumprod()

            # Extract the last cumulative performance value
            last_performance = cumprod.iloc[-1]

            # Store the symbol and its final performance
            performance_data.append(
                {"symbol": kline.symbol, "performance": last_performance}
            )

        # Create a DataFrame from the performance data
        data = pd.DataFrame(performance_data)

        # Calculate z-scores for the last performance values
        data["zscore"] = stats.zscore(data["performance"], nan_policy="omit")

        # Filter out underperformers if necessary (symbols with zscore > 0)
        if self.remove_underperformers:
            data = data[data["zscore"] > 0]

        # Sort the DataFrame by performance in descending order
        data = data.sort_values(by="performance", ascending=False).reset_index(
            drop=True
        )

        return data

    def plot(self):
        ax = fplt.create_plot("Outperformers", rows=1)
        df = self.get()
        for kline in self.klines:
            y = df[kline.symbol].performance
            fplt.plot(
                y.index.tolist(),
                y,
                ax=ax,
                legend=kline.symbol,
            )
        fplt.show()

    def show_table(self):
        table = Table(show_header=True, box=box.SIMPLE, header_style="bold magenta")
        table.title = "Market Outtperformers"
        table.add_column("ID")
        table.add_column("Symbol")
        table.add_column("Performance")
        table.add_column("Zscore")

        df = self.get()

        # Determine the min and max performance values for scaling
        min_performance = df["performance"].min()
        max_performance = df["performance"].max()

        def get_color_for_performance(performance, min_perf, max_perf):
            norm_perf = (performance - min_perf) / (max_perf - min_perf)  # Normalize between 0 and 1
        
            if performance >= 1.0:
                # Map normalized performance to a green gradient (from light to dark green)
                green_intensity = mcolors.rgb_to_hsv((0, 1, 0))  # Pure green in RGB
                adjusted_green = mcolors.hsv_to_rgb((green_intensity[0], norm_perf, 1))
                # Convert RGB to Hex
                return '#{:02x}{:02x}{:02x}'.format(int(adjusted_green[0] * 255),
                                                    int(adjusted_green[1] * 255),
                                                    int(adjusted_green[2] * 255))
            else:
                # Map normalized performance to a red gradient (from light to dark red)
                red_intensity = mcolors.rgb_to_hsv((1, 0, 0))  # Pure red in RGB
                adjusted_red = mcolors.hsv_to_rgb((red_intensity[0], norm_perf, 1))
                # Convert RGB to Hex
                return '#{:02x}{:02x}{:02x}'.format(int(adjusted_red[0] * 255),
                                                    int(adjusted_red[1] * 255),
                                                    int(adjusted_red[2] * 255))

        for index, row in df.iterrows():
            # Get the color for each row based on performance
            row_color = get_color_for_performance(
                row.performance, min_performance, max_performance
            )

            table.add_row(
                str(index),
                row.symbol,
                f"{row.performance:0.2f}",
                f"{row.zscore:+0.2f}",
                style=row_color,
            )

        console = Console()
        console.print(table)
