import pandas as pd
import numpy as np
import plotly.express as px
from functools import cache
from upbot.kline import Kline
from rich.table import Table
from rich.console import Console


class Coorelation:
    def __init__(self, klines: list[Kline]) -> None:
        self.klines = klines

    @cache
    def get(self) -> pd.DataFrame:
        klines = sorted(self.klines, key=lambda kline: kline.symbol)

        df = pd.DataFrame()
        for kline in klines:
            df[kline.symbol] = kline.closes

        return df.corr(method="pearson")

    def plot(self):
        df = self.get()

        # Generate the mask for the upper triangle, similar to seaborn's behavior
        mask = np.triu(np.ones_like(df, dtype=bool))

        # Apply the mask to the dataframe by converting masked values to NaN
        df_masked = df.mask(mask)

        # Plotly heatmap
        fig = px.imshow(
            df_masked,
            text_auto=True,  # Automatically adds text annotations to each cell
            zmin=-1,
            zmax=1,  # Set limits for color scale
            color_continuous_scale="RdYlGn",  # Color scale
            labels=dict(x="Symbols", y="Symbols", color="Correlation"),
        )

        fig.update_layout(
            title="Interactive Correlation Matrix",
            xaxis_nticks=len(df.columns),  # Ensures all x-ticks are shown
            yaxis_nticks=len(df.index),  # Ensures all y-ticks are shown
            autosize=True,
            height=800,  # Adjust height if needed
        )

        fig.update_xaxes(tickangle=90)  # Rotate x-axis labels
        fig.show()

    def show_table(self):
        def colorize_value(val):
            """Returns the color markup based on the correlation value."""
            if val >= 0.75:
                return f"[green]{val:.2f}[/green]"
            elif val <= -0.75:
                return f"[red]{val:.2f}[/red]"
            elif val > 0:
                return f"[yellow]{val:.2f}[/yellow]"
            elif val < 0:
                return f"[cyan]{val:.2f}[/cyan]"
            else:
                return f"{val:.2f}"  # No markup for neutral values (0 or NaN)

        # Get the correlation matrix
        df = self.get()

        # Generate the mask for the upper triangle, similar to seaborn's behavior
        mask = np.triu(np.ones_like(df, dtype=bool))

        # Apply the mask to the dataframe by converting masked values to NaN
        df = df.mask(mask)

        # Create a rich Table
        table = Table(title="Correlation Matrix", show_lines=True)

        # Add columns
        table.add_column("Symbol", style="bold", justify="center")
        for col in df.columns:
            table.add_column(col, justify="center")

        # Add rows with colorized values
        for idx, row in df.iterrows():
            row_data = [str(idx)]  # Start with the index (symbol)
            for val in row:
                # Append each cell value with the corresponding color markup
                row_data.append(colorize_value(val))
            table.add_row(*row_data)

        # Print the table
        console = Console()
        console.print(table)
