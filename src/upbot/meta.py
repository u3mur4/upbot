import contextlib
import pickle

from pathlib import Path
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Type, Dict
from concurrent.futures import ThreadPoolExecutor, as_completed

from upbot.util import user_cache_dir


@dataclass
class KlineMeta:
    symbol: str
    no_of_bars: int = 0
    avg_volume: float = 0.0
    first_open_time: datetime | None = None
    last_open_time: datetime | None = None
    last_price: float = 0.0

    @classmethod
    def load(cls: Type["KlineMeta"], symbol: str) -> "KlineMeta":
        """Loads a single KlineMeta object from its pickle file."""
        try:
            with open(cls.cache_file(symbol), "rb") as f:
                return pickle.load(f)
        except (FileNotFoundError, EOFError, pickle.UnpicklingError):
            # If file doesn't exist or is corrupt, return a new instance
            return cls(symbol)

    @classmethod
    def load_many(
        cls: Type["KlineMeta"],
        symbols: list[str],
        max_workers: int = 16
    ) -> Dict[str, "KlineMeta"]:
        """
        Loads multiple KlineMeta objects in parallel using a thread pool.

        This is significantly faster for large numbers of symbols than loading
        them one by one, as it parallelizes the I/O-bound file reading.

        Args:
            symbols: A list of symbol strings to load.
            max_workers: The maximum number of threads to use.

        Returns:
            A dictionary mapping each symbol to its loaded KlineMeta instance.
        """
        results = {}
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            # Create a mapping of future -> symbol to track which result belongs to which symbol
            future_to_symbol = {
                executor.submit(cls.load, symbol): symbol for symbol in symbols
            }

            # Process futures as they complete
            for future in as_completed(future_to_symbol):
                symbol = future_to_symbol[future]
                try:
                    # .result() gets the return value from cls.load()
                    # It also re-raises any exception that occurred in the thread
                    results[symbol] = future.result()
                except Exception as exc:
                    # Log the error and create a default object so the program can continue
                    print(f"Error loading metadata for {symbol}: {exc}")
                    results[symbol] = cls(symbol)

        return results

    @staticmethod
    def cache_dir() -> Path:
        meta_dir = Path(user_cache_dir("crypto"))
        meta_dir = meta_dir.joinpath("kline_meta")
        meta_dir.mkdir(parents=True, exist_ok=True)
        return meta_dir

    @staticmethod
    def cache_file(symbol: str) -> Path:
        return KlineMeta.cache_dir().joinpath(f"{symbol.upper()}-meta.pickle")

    def filter_func(self, min_bars=200, min_price=500, min_volume=100) -> bool:
        if self.no_of_bars < min_bars:
            return True

        if self.last_price < min_price / 100_000_000:
            return True

        if self.avg_volume < min_volume:
            return True

        return False

    def update(self, kline):
        startbar = kline[-1] - timedelta(days=7)
        sum_volume = 0.0
        for bar in startbar:
            sum_volume += bar.close * bar.volume

        timediff = kline[-1].open_time - startbar.open_time
        days = timediff.days or 1

        self.no_of_bars = len(kline)
        self.avg_volume = sum_volume / days
        self.first_open_time = kline[0].open_time
        self.last_open_time = kline[-1].open_time
        self.last_price = kline[-1].close

    def save(self):
        with open(KlineMeta.cache_file(self.symbol), "wb") as f:
            pickle.dump(self, f)
