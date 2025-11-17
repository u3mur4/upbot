from typing import List, Optional
import typer
from upbot.kline import Kline, KlineMeta

def _get_term_lookback_interval(short_term, medium_term, long_term, macro_term, lookback, interval):
    if short_term:
        return "1M", "1h"
    if medium_term:
        return "3M", "4h"
    if long_term:
        return "1y", "1d"
    if macro_term:
        return "3y", "1MS"
    return lookback, interval

def _create_meta_filter(volume, price, bar):
    def meta_filter(meta: KlineMeta) -> bool:
        if volume is not None and volume > meta.avg_volume:
            return False
        if price is not None and price > meta.last_price:
            return False
        if bar is not None and bar > meta.no_of_bars:
            return False
        return True
    return meta_filter

def add_filtering_options(
    quote: str = typer.Option("usdt", help="Specify the quote currency to use."),
    interval: str = typer.Option("5m", help="The time interval between data points."),
    lookback: str = typer.Option("1y", help="The period to look back from the current time."),
    offset: Optional[str] = typer.Option(None, help="The time to offset from the most recent data."),
    volume: Optional[int] = typer.Option(None, help="Filter by minimum volume."),
    price: Optional[float] = typer.Option(None, help="Filter by minimum price."),
    bar: Optional[int] = typer.Option(None, help="Filter by minimum number of bars."),
    symbol: Optional[List[str]] = typer.Option(None, help="Limit to one or more symbols."),
    top: Optional[int] = typer.Option(None, help="Limit to the top n symbols by marketcap."),
    top_include_stable: bool = typer.Option(False, help="Include stablecoins in the top list."),
    short_term: bool = typer.Option(False, "--short-term", help="Use short-term settings (lookback: 1M, interval: 1h)."),
    medium_term: bool = typer.Option(False, "--medium-term", help="Use medium-term settings (lookback: 3M, interval: 4h)."),
    long_term: bool = typer.Option(False, "--long-term", help="Use long-term settings (lookback: 1y, interval: 1d)."),
    macro_term: bool = typer.Option(False, "--macro-term", help="Use macro-term settings (lookback: 3y, interval: 1MS).")
) -> List[Kline]:
    lookback, interval = _get_term_lookback_interval(short_term, medium_term, long_term, macro_term, lookback, interval)
    meta_filter = _create_meta_filter(volume, price, bar)

    symbols_list = []
    if top:
        symbols_list.extend(Kline.top_by_marketcap(top, quote=quote, exclude_stable=not top_include_stable))
    if symbol:
        symbols_list.extend(symbol)

    symbols = Kline.cached_symbols(quote=quote, filter_symbols=symbols_list)
    klines = list(Kline.load(filter_symbols=symbols, interval=interval, quote=quote, meta_filter=meta_filter))

    for kline in klines:
        kline.limit_by_loockback(lookback=lookback, offset=offset)

    return klines
