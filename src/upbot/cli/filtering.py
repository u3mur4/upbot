from dataclasses import dataclass
from typing import Annotated, List, Optional
import typer

from upbot.symbol_query import SymbolQuery

@dataclass
class SymbolQueryArgs:
    """Arguments for selecting and filtering symbols from various sources."""

    symbols: Optional[List[str]] = None
    exclude: Optional[List[str]] = None
    quote: str = "usdt"
    top: Optional[int] = None
    all_binance: bool = False
    cached: bool = False
    exclude_stables: bool = True
    exclude_rehypothecated: bool = True
    min_price: Optional[float] = None
    min_volume: Optional[int] = None
    min_bars: Optional[int] = None
    update: bool = False

    def build(self) -> "SymbolQuery":
        """Construct and return a SymbolQuery based on the configured filters."""
        from upbot.repository import KlineManager
        from upbot.symbol_query import SymbolQuery
        import typer

        manager = KlineManager.from_config()
        query = SymbolQuery()

        if self.top:
            top_query = SymbolQuery.from_top_marketcap_bases(self.top)
            if self.exclude_stables:
                top_query = top_query.exclude(SymbolQuery.from_stablecoin_bases())
            if self.exclude_rehypothecated:
                top_query = top_query.exclude(SymbolQuery.from_rehypothecated_bases())
            query = query.union(top_query.pair_with_quote(self.quote))

        if self.symbols:
            query = query.union(
                SymbolQuery(self.symbols)
                .to_bases(self.quote)
                .pair_with_quote(self.quote)
            )

        if self.all_binance:
            query = query.union(SymbolQuery.from_binance_pairs())

        if self.cached:
            query = query.union(manager.cache.get_cached_symbols())

        if not query:
            typer.echo(
                "No symbols selected. Please use --symbol, --top, --binance, or --cached."
            )
            raise typer.Exit()

        if self.exclude:
            query = query.exclude(self.exclude)

        if self.quote:
            query = query.filter_quote(self.quote)

        if self.min_bars or self.min_price or self.min_volume:
            query = manager.filter_symbols_by_meta(
                query, self.min_bars, self.min_price, self.min_volume
            )

        if not query:
            typer.echo("No symbols remaining after filtering.")
            raise typer.Exit()

        if self.update:
            manager.update_symbol(query)

        return query

def get_symbol_query_args(
    symbols: Annotated[Optional[List[str]], typer.Option("--symbol", "-s", help="Symbol to select. Can be used multiple times.")] = None,
    exclude: Annotated[Optional[List[str]], typer.Option("--exclude", "-e", help="Symbol to exclude. Can be used multiple times.")] = None,
    quote: Annotated[str, typer.Option(help="Quote currency to use.")] = "usdt",
    top: Annotated[Optional[int], typer.Option("--top", "-t", help="Top N symbols by market cap. Appends to --symbol.")] = None,
    all_binance: Annotated[bool, typer.Option("--binance", help="Use all symbols from Binance.")] = False,
    cached: Annotated[bool, typer.Option("--cached", help="Use all symbols from the local cache.")] = False,
    exclude_stables: Annotated[bool, typer.Option(help="Exclude stablecoins from the top N list.")] = True,
    exclude_rehypothecated: Annotated[bool, typer.Option(help="Exclude rehypothecated symbols from the top N list.")] = True,
    min_price: Annotated[Optional[float], typer.Option("--min-price", help="Filter by minimum price.")] = None,
    min_volume: Annotated[Optional[int], typer.Option("--min-volume", help="Filter by minimum volume (in quote currency).")] = None,
    min_bars: Annotated[Optional[int], typer.Option("--min-bars", help="Filter by minimum number of bars.")] = None,
    update: Annotated[bool, typer.Option("--update", "-u", help="Update the data.")] = False,
) -> SymbolQueryArgs:
    return SymbolQueryArgs(
        symbols=symbols,
        exclude=exclude,
        quote=quote,
        top=top,
        all_binance=all_binance,
        cached=cached,
        exclude_stables=exclude_stables,
        exclude_rehypothecated=exclude_rehypothecated,
        min_price=min_price,
        min_volume=min_volume,
        min_bars=min_bars,
        update=update,
    )
