from __future__ import annotations
from typing import Iterable, Iterator
from upbot.util import coingecko_markets_by_marketcap, cmc_stablecoins, cmc_rehypothecated, filecache
from binance.spot import Spot


class SymbolQuery:
    def __init__(self, symbols: list[str] = None):
        symbols = symbols or []
        # Ensure all symbols are uppercase and unique
        self._symbols = list(dict.fromkeys(s.upper() for s in symbols))

    def filter_quote(self, quote: str) -> "SymbolQuery":
        return SymbolQuery([s for s in self._symbols if s.endswith(quote.upper())])

    def pair_with_quote(self, quote: str) -> "SymbolQuery":
        return SymbolQuery([f"{s}{quote}" for s in self._symbols])

    def to_bases(self, quote: str) -> "SymbolQuery":
        """
        Converts a query of pairs into a query of base assets by removing the specified quote.

        This is the inverse of `pair_with_quote`. It only affects symbols that end with the quote.

        Example:
            SymbolQuery(['BTCUSDT', 'ETHUSDT']).to_bases('USDT')
            # -> SymbolQuery(['BTC', 'ETH'])
        """
        quote = quote.upper()
        new_symbols = [s.removesuffix(quote) for s in self._symbols if s.endswith(quote)]
        return SymbolQuery(new_symbols)

    def filter_function(self, func) -> "SymbolQuery":
        return SymbolQuery(list(filter(func, self._symbols)))

    def limit(self, n: int) -> "SymbolQuery":
        return SymbolQuery(self._symbols[:n])

    def include(self, symbols: Iterable[str]) -> "SymbolQuery":
        """
        A readable alias for union(). Returns a new query that includes
        the given symbols.

        Usage:
            query.include(['BTC', 'ETH'])
        """
        return self.union(symbols)

    def exclude(self, symbols: Iterable[str]) -> "SymbolQuery":
        """
        A readable alias for difference(). Returns a new query that
        excludes the given symbols.

        Usage:
            query.exclude(['USDT', 'BUSD'])
        """
        return self.difference(symbols)

    def intersection(self, other: Iterable[str]) -> "SymbolQuery":
        """
        Returns the intersection of the query with another iterable (e.g., a list or set).

        This is a flexible alternative to the strict '&' operator.
        """
        other_set = set(s.upper() for s in other)
        new_symbols = [s for s in self._symbols if s in other_set]
        return SymbolQuery(new_symbols)

    def union(self, other: Iterable[str]) -> "SymbolQuery":
        """
        Returns the union of the query with another iterable (e.g., a list or set).

        This is a flexible alternative to the strict '|' operator.
        """
        # Just delegate to the robust __init__ method
        return SymbolQuery(self._symbols + list(other))

    def difference(self, other: Iterable[str]) -> "SymbolQuery":
        """
        Returns symbols in this query that are not in the other iterable.
        """
        other_set = set(s.upper() for s in other)
        new_symbols = [s for s in self._symbols if s not in other_set]
        return SymbolQuery(new_symbols)

    def to_list(self) -> list[str]:
        return self._symbols.copy()

    @classmethod
    def from_stablecoin_bases(cls) -> "SymbolQuery":
        return cls(cmc_stablecoins())

    @classmethod
    def from_top_marketcap_bases(cls, n: int = 10) -> "SymbolQuery":
        top_markets = coingecko_markets_by_marketcap()[:n]
        symbols = [market["symbol"] for market in top_markets]
        return cls(symbols)

    @classmethod
    def from_rehypothecated_bases(cls) -> "SymbolQuery":
        """
        Returns a query of rehypothecated assets (Wrapped, Staked, and Restaked).
        """
        return cls(cmc_rehypothecated())

    @classmethod
    @filecache(24 * 60 * 60)
    def from_binance_pairs(cls) -> "SymbolQuery":
        spot = Spot()
        info = spot.exchange_info()
        return cls([s["symbol"] for s in info["symbols"] if s["status"] == "TRADING"])

    def __and__(self, other: "SymbolQuery") -> "SymbolQuery":
        """
        Returns the intersection of two queries (symbols present in both).
        Usage: common_symbols = query1 & query2
        """
        if not isinstance(other, SymbolQuery):
            return NotImplemented

        # Use set intersection for efficiency
        own_set = set(self._symbols)
        other_set = set(other._symbols)
        intersection = own_set & other_set

        # Preserve order from the left-hand operand (self)
        ordered_intersection = [s for s in self._symbols if s in intersection]
        return SymbolQuery(ordered_intersection)

    def __or__(self, other: "SymbolQuery") -> "SymbolQuery":
        """
        Returns the union of two queries (all unique symbols from both).
        Usage: all_symbols = query1 | query2
        """
        if not isinstance(other, SymbolQuery):
            return NotImplemented
        # Simple concatenation; the __init__ will handle deduplication and ordering.
        return SymbolQuery(self._symbols + other._symbols)

    def __sub__(self, other: "SymbolQuery") -> "SymbolQuery":
        """
        Returns the difference of two queries (symbols in self but not in other).
        Usage: unique_symbols = query1 - query2
        """
        if not isinstance(other, SymbolQuery):
            return NotImplemented

        return self.difference(other._symbols)

    def __len__(self) -> int:
        return len(self._symbols)

    def __iter__(self) -> Iterator[str]:
        return iter(self._symbols)

    def __repr__(self) -> str:
        return f"SymbolQuery(count={len(self)})"

    def __str__(self) -> str:
        num_symbols = len(self._symbols)
        if num_symbols == 0:
            return "SymbolQuery([])"

        if num_symbols > 10:
            sample = ", ".join(self._symbols[:5])
            return f"SymbolQuery([{sample}, ...], total={num_symbols})"
        else:
            # For shorter lists, just show all symbols
            return f"SymbolQuery({self._symbols})"
