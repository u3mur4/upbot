from typing import List, Optional

import typer

from upbot.kline import Kline

app = typer.Typer()


@app.command()
def update(
    quote: str = typer.Option("usdt", help="Specify the quote currency to use."),
    no_progress: bool = typer.Option(False, "--no-progress", help="Disable the progress indicator."),
    symbol: Optional[List[str]] = typer.Option(None, help="Limit to one or more symbols to update."),
    top: Optional[int] = typer.Option(None, help="Limit to the top n symbols by marketcap."),
    top_include_stable: bool = typer.Option(False, "--top-include-stable", help="Include stablecoins in the top list."),
):
    symbols_list = []
    if top:
        symbols_list.extend(Kline.top_by_marketcap(top, quote=quote, exclude_stable=not top_include_stable))
    if symbol:
        symbols_list.extend(symbol)

    Kline.update_batch(quote=quote, no_progress=no_progress, filter_symbols=symbols_list)


if __name__ == "__main__":
    app()
