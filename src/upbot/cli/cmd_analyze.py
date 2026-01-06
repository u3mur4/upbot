from typing import Annotated
import typer
from typer_di import Depends
import pandas as pd

from upbot.analysis.drawdown import Drawdown
from upbot.analysis.coorelation import Coorelation
from upbot.analysis.performance import Performance
from upbot.analysis.wick import Wick
from upbot.analysis.insight import Insight
from upbot.cli.filtering import SymbolQueryArgs, get_symbol_query_args


def run_analyze(
    sqa: SymbolQueryArgs = Depends(get_symbol_query_args),
    metric: str = typer.Option(
        "growth", help="Metric to identify outperformers (e.g., drawdown, coorelation, performance, wick, insight)."
    ),
    plot: bool = typer.Option(False, "--plot", help="Display a visual plot of the market analysis."),
    keep_underperformers: bool = typer.Option(False, "--keep-underperformers",
                                              help="Keep underperforming markets instead of removing them."),
):
    query = sqa.build()
    print(query)
    return

    klines = []

    if metric == "drawdown":
        analyzer = Drawdown(klines)
    elif metric == "coorelation":
        analyzer = Coorelation(klines)
    elif metric == "performance":
        analyzer = Performance(klines)
    elif metric == "wick":
        analyzer = Wick(klines)
    elif metric == "insight":
        analyzer = Insight(klines)
    else:
        raise ValueError(f"Invalid metric: {metric}")

    if hasattr(analyzer, "show_table"):
        analyzer.show_table()
    else:
        pd.set_option("display.max_columns", None)
        pd.set_option("display.expand_frame_repr", False)
        df = analyzer.get()
        print(df)

    if plot:
        if hasattr(analyzer, "plot"):
            analyzer.plot()
        else:
            print("Metric does not support plotting.")


if __name__ == "__main__":
    app()
