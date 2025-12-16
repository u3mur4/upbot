from typing import List, Optional
import typer
from upbot.repository import KlineManager
from upbot.symbol_query import SymbolQuery


def kline_selection_args(
    symbols: Optional[List[str]] = typer.Option(
        None, "--symbol", "-s", help="Symbol to select. Can be used multiple times."
    ),
    exclude: Optional[List[str]] = typer.Option(
        None, "--exclude", "-e", help="Symbol to exclude. Can be used multiple times."
    ),
    quote: str = typer.Option("usdt", help="Quote currency to use."),
    top: Optional[int] = typer.Option(
        None,
        "--top",
        "-t",
        help="Top N symbols by market cap. Appends to --symbol.",
    ),
    all_binance: bool = typer.Option(
        False, "--binance", help="Use all symbols from Binance."
    ),
    cached: bool = typer.Option(
        False, "--cached", help="Use all symbols from the local cache."
    ),
    exclude_stables: bool = typer.Option(
        True, help="Exclude stablecoins from the top N list."
    ),
    exclude_rehypothecated: bool = typer.Option(
        True, help="Exclude rehypothecated symbols from the top N list."
    ),
    min_price: Optional[float] = typer.Option(
        None, "--min-price", help="Filter by minimum price."
    ),
    min_volume: Optional[int] = typer.Option(
        None, "--min-volume", help="Filter by minimum volume (in quote currency)."
    ),
    min_bars: Optional[int] = typer.Option(
        None, "--min-bars", help="Filter by minimum number of bars."
    ),
    update: bool = typer.Option(False, "--update", "-u", help="Update the data."),
) -> SymbolQuery:
    """Selects symbols based on various criteria and returns a SymbolQuery object."""

    manager = KlineManager.from_config()
    query = SymbolQuery()

    if top:
        top_query = SymbolQuery.from_top_marketcap_bases(top)
        if exclude_stables:
            top_query = top_query.exclude(SymbolQuery.from_stablecoin_bases())
        if exclude_rehypothecated:
            top_query = top_query.exclude(SymbolQuery.from_rehypothecated_bases())
        query = query.union(top_query.pair_with_quote(quote))

    if symbols:
        # Make sure symbols are uppercased and ends with the quote
        query = query.union(SymbolQuery(symbols).to_bases(quote).pair_with_quote(quote))

    if all_binance:
        query = query.union(SymbolQuery.from_binance_pairs())

    if cached:
        query = query.union(manager.cache.get_cached_symbols())

    if not query:
        typer.echo("No symbols selected. Please use --symbol, --top, --all, or --cached.")
        raise typer.Exit()

    if exclude:
        query = query.exclude(exclude)

    if quote:
        query = query.filter_quote(quote)

    if min_bars or min_price or min_volume:
        query = manager.filter_symbols_by_meta(query, min_bars, min_price, min_volume)

    if not query:
        typer.echo("No symbols remaining after filtering.")
        raise typer.Exit()

    if update:
        manager.update_symbol(query)

    return query
