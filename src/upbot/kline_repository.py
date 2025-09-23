from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone, timedelta
from pathlib import Path
from tempfile import NamedTemporaryFile
import shutil
import glob
import structlog
import tqdm
import time
import pickle
import pandas as pd
from binance.spot import Spot
from tqdm.contrib.logging import logging_redirect_tqdm

from typing import Iterator, Iterable

from upbot.util import user_cache_dir, interval_to_str, SizedIterable
from upbot.symbol_query import SymbolQuery
from upbot.meta import KlineMeta
from upbot.kline import Kline
from upbot.cache import KlineBuilder
from upbot.log import get_logger
from enum import Enum, auto


class CacheRepository:
    DEFAULT_CACHE_DIR = Path(user_cache_dir("crypto")).joinpath("kline")

    def __init__(self, cache_dir: Path | str | None = None):
        self.cache_dir = Path(cache_dir or self.DEFAULT_CACHE_DIR)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.log = get_logger("CacheRepository")

    def get_cache_file(self, symbol: str) -> Path:
        return self.cache_dir.joinpath(f"{symbol.upper()}.parquet")

    def get_cached_symbols(self) -> SymbolQuery:
        search_path = str(self.get_cache_file("*"))
        symbols = [Path(p).stem for p in glob.glob(search_path)]
        return SymbolQuery(symbols)

    def load(self, symbol: str) -> Kline | None:
        """Loads a single Kline object for the given symbol."""
        try:
            df = pd.read_parquet(self.get_cache_file(symbol))
            return Kline.from_df(symbol, df)
        except FileNotFoundError:
            self.log.warn("Cache file not found for symbol", symbol=symbol)
            return Kline.empty(symbol)
        except Exception:
            self.log.error("Failed to load kline", symbol=symbol, exc_info=True)
            return None

    def save(self, kline: Kline, path: Path | str | None = None) -> None:
        if kline.interval != kline.BASE_INTERVAL and path is None:
            raise ValueError("cannot save resampled data to default location")

        # write to tmp path and move it to location to make sure the file doesn't get corrupted if abnormaly exiting
        tmpPath = NamedTemporaryFile(delete=False)
        tmpPath.close()
        kline.df.to_parquet(tmpPath.name)
        shutil.move(tmpPath.name, path or self.get_cache_file(kline.symbol))


class MetaRepository:
    DEFAULT_META_DIR = Path(user_cache_dir("crypto")).joinpath("meta")

    def __init__(self, meta_dir: Path | str | None = None):
        self.meta_dir = Path(meta_dir or self.DEFAULT_META_DIR)
        self.meta_dir.mkdir(parents=True, exist_ok=True)
        self.log = get_logger("MetaRepository")

    def get_meta_file(self, symbol: str) -> Path:
        return self.meta_dir.joinpath(f"{symbol.upper()}.pickle")

    def load(self, symbol: str) -> KlineMeta:
        """Loads a single KlineMeta object from its pickle file."""
        try:
            with open(self.get_meta_file(symbol), "rb") as f:
                return pickle.load(f)
        except (FileNotFoundError, EOFError, pickle.UnpicklingError):
            # If file doesn't exist or is corrupt, return a new instance
            return KlineMeta(symbol)

    def save(self, meta: KlineMeta) -> None:
        """Saves a single KlineMeta object to its pickle file."""
        # Use the meta object's symbol and the repository's path method
        path = self.get_meta_file(meta.symbol)
        with open(path, "wb") as f:
            pickle.dump(meta, f)


class UpdateStatus(Enum):
    OK = auto()
    CACHE_VALID = auto()
    ERROR = auto()


class BinanceRepository:
    def __init__(self):
        self.log = get_logger("BinanceRepository")
        self.spot_client = Spot(show_limit_usage=True)

    def update(
        self,
        kline: Kline,
        cache_valid: timedelta | None = None,
    ) -> UpdateStatus | None:
        log = self.log.bind(symbol=kline.symbol, interval=kline.interval_str)

        # use market data builder if kline is empty or older than 14 days
        if not kline or datetime.now(timezone.utc) - kline[-1].open_time > timedelta(days=14):
            try:
                builer = KlineBuilder(kline.symbol)
                kline.df = builer.run(kline.interval)
            except Exception as e:
                log.error("Error while downloading market data", exception=str(e))
                return UpdateStatus.ERROR

        cache_valid = cache_valid or kline.interval

        start_time = kline[-1].open_time
        if datetime.now(timezone.utc) - start_time < cache_valid:
            log.info(
                "cache is valid, skipping update",
                start_time=start_time.isoformat(),
                cache_valid=interval_to_str(cache_valid),
            )
            return UpdateStatus.CACHE_VALID

        # update a previous, it my was a fraction candle not full
        start_time -= kline.interval * 2

        try:
            open_time, open, high, low, close, volume, weights = self._fetch_historical_klines(kline.symbol, kline.interval, start_time)
            kline.update_bars(open_time, open, high, low, close, volume)
        except Exception as e:
            log.warn("cache update exception", exception=str(e))
            return UpdateStatus.ERROR

        if not weights:
            weights = (None, None)

        log.info("cache updated", start_time=start_time.isoformat(), weight=weights[0])
        return UpdateStatus.OK

    def _fetch_historical_klines(self, symbol: str, interval: timedelta, start_time: datetime) -> tuple[list, list, list, list, list, list, tuple[int, int]]:
        sleep_weight = 500

        klines_start_time = int(start_time.timestamp() * 1000)
        open_time, open, high, low, close, volume = [], [], [], [], [], []
        while True:
            interval_str = interval_to_str(interval)
            response = self.spot_client.klines(symbol=symbol, interval=interval_str, startTime=klines_start_time, limit=1000)
            usage = response["limit_usage"]
            weight = int(usage["x-mbx-used-weight"])
            weight1m = int(usage["x-mbx-used-weight-1m"])
            self.log.debug("Fetching klines", symbol=symbol, interval=interval_str, start_time=start_time.isoformat(), weight=weight, weight1m=weight1m)

            if not response or not response["data"]:
                break
            for data in response["data"]:
                open_time.append(data[0] / 1000.0)
                open.append(float(data[1]))
                high.append(float(data[2]))
                low.append(float(data[3]))
                close.append(float(data[4]))
                volume.append(float(data[5]))

            interval_ms = interval.total_seconds() * 1000
            klines_start_time = int(open_time[-1] * 1000 + interval_ms)

            now_utc_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
            if klines_start_time >= now_utc_ms:
                self.log.debug("Caught up to the present time.",
                              symbol=symbol, last_kline_time=datetime.fromtimestamp(open_time[-1], timezone.utc).isoformat())
                break

            if weight > sleep_weight or weight1m > sleep_weight:
                time.sleep(1)

        open_time = list(map(lambda timestamp: datetime.fromtimestamp(timestamp, timezone.utc), open_time))

        return open_time, open, high, low, close, volume, (weight, weight1m)


class KlineManager:
    def __init__(self, cache: CacheRepository = None, binance: BinanceRepository = None, meta: MetaRepository = None):
        self.cache = cache or CacheRepository()
        self.meta = meta or MetaRepository()
        self.binance = binance or BinanceRepository()
        self.log = get_logger("KlineManager")

    @classmethod
    def from_config(cls) -> "KlineManager":
        """Creates a KlineManager instance from config."""
        # TODO : Load configuration from a config file or environment variables
        cache = CacheRepository()
        meta = MetaRepository()
        binance = BinanceRepository()
        return cls(cache, binance, meta)

    def load_kline(self, symbol: str) -> Kline:
        """Loads a single Kline object for the given symbol."""
        try:
            return self.cache.load(symbol)
        except Exception as e:
            self.log.error("Failed to load kline", symbol=symbol, exception=str(e))
            return None

    def load_kline_many(self, symbols: SymbolQuery | str | list[str] = None) -> SizedIterable:
        """
        Loads multiple Kline objects concurrently and returns a SizedIterable.
        """
        if symbols is None:
            symbols = self.get_cached_symbols()

        if not isinstance(symbols, SymbolQuery):
            symbols = SymbolQuery(symbols if isinstance(symbols, list) else [symbols])

        # We need a concrete list of symbols to get the length and to submit to the executor.
        # This is a small memory cost (list of strings) compared to a list of Kline objects.
        symbols_list = list(symbols)
        total_symbols = len(symbols_list)

        def kline_generator() -> Iterator[Kline]:
            """A generator function to be wrapped by SizedIterable."""
            if not symbols_list:
                return # Yield nothing if the list is empty

            with ThreadPoolExecutor() as executor:
                future_to_symbol = {executor.submit(self.load_kline, symbol): symbol for symbol in symbols_list}

                for future in as_completed(future_to_symbol):
                    try:
                        kline = future.result()
                        if kline is not None:
                            yield kline
                    except Exception as exc:
                        symbol = future_to_symbol.get(future, "unknown")
                        self.log.error("Unhandled error in kline loading future", symbol=symbol, exception=str(exc))

        # Wrap the generator in SizedIterable, providing the known length.
        return SizedIterable(kline_generator(), total_symbols)

    def load_meta(self, symbol: str) -> KlineMeta:
        """Loads a single KlineMeta object for the given symbol."""
        try:
            return self.meta.load(symbol)
        except Exception as e:
            self.log.error("Failed to load metadata", symbol=symbol, exception=str(e))
            return KlineMeta(symbol)

    def load_meta_many(self, symbols: SymbolQuery | str | list[str]) -> dict[str, KlineMeta]:
        if not isinstance(symbols, SymbolQuery):
            symbols = SymbolQuery(symbols if isinstance(symbols, list) else [symbols])

        results = {}
        with ThreadPoolExecutor() as executor:
            # Create a mapping of future -> symbol to track which result belongs to which symbol
            future_to_symbol = {executor.submit(self.load_meta, symbol): symbol for symbol in symbols}

            # Process futures as they complete
            for future in as_completed(future_to_symbol):
                symbol = future_to_symbol[future]
                try:
                    # .result() gets the return value from cls.load()
                    # It also re-raises any exception that occurred in the thread
                    results[symbol] = future.result()
                except Exception as exc:
                    # Log the error and create a default object so the program can continue
                    self.log.error("Error loading metadata", symbol=symbol, exc=str(exc))
                    results[symbol] = self.load_meta(symbol)

        return results

    def filter_symbols_by_meta(self, symbols: SymbolQuery, min_bars=200, min_price=500, min_volume=100) -> SymbolQuery:
        """
        Filters a SymbolQuery based on criteria from their metadata.
        This is a data-driven filtering operation.
        """
        self.log.debug("Filtering symbols by metadata criteria...")

        all_metas = self.load_meta_many(symbols)

        # Perform the filtering logic.
        filtered_symbols = [symbol for symbol, meta in all_metas.items() if not meta.filter_func(min_bars, min_price, min_volume)]

        original_count = len(symbols)
        filtered_count = len(filtered_symbols)
        self.log.info("Metadata filtering complete", original_count=original_count, filtered_count=filtered_count)

        # 3. Return a new, smaller SymbolQuery.
        return SymbolQuery(filtered_symbols)

    @logging_redirect_tqdm()
    def update_kline(self, klines: Iterable[Kline], progress=True, cache_valid: timedelta | None = None, save_if_updated: bool = True) -> None:
        """Updates a single or multiple Kline objects."""
        if not isinstance(klines, Iterable) or isinstance(klines, Kline) or isinstance(klines, (str, bytes)):
            klines = [klines]

        pbar = tqdm.tqdm(klines, disable=not progress)
        for kline in pbar:
            pbar.set_description(f"Updating {kline.symbol}...")
            status = self.binance.update(kline, cache_valid)
            if status:
                pbar.set_postfix_str(str(status.name))
            if save_if_updated and status not in (UpdateStatus.ERROR, UpdateStatus.CACHE_VALID):
                self.save(kline)

    def update_symbol(
        self, symbols: SymbolQuery | str | list[str] | None = None, progress=True, cache_valid: timedelta | None = None, save_if_updated: bool = True
    ) -> None:
        """Updates multiple symbols' Kline objects."""
        if symbols is None:
            symbols = self.cache.get_cached_symbols()

        klines = self.load_kline_many(symbols)
        self.update_kline(klines, progress, cache_valid, save_if_updated)

    def save(self, kline: Kline, path: Path | str | None = None) -> None:
        """Saves a single Kline object to the cache."""
        try:
            # Save the kline data to the cache
            self.cache.save(kline, path)
            # Update the metadata for the kline and save it
            meta = self.meta.load(kline.symbol)
            meta.update(kline)
            self.meta.save(meta)
        except Exception as e:
            self.log.error("Failed to save kline", symbol=kline.symbol, exception=str(e))
            raise

    def save_many(self, klines: list[Kline], path: Path | str) -> list[str]:
        failed_symbols = []
        with ThreadPoolExecutor() as executor:
            future_to_symbol = {executor.submit(self.save, kline, path): kline.symbol for kline in klines}

            for future in as_completed(future_to_symbol):
                symbol = future_to_symbol[future]
                try:
                    future.result()
                except Exception as exc:
                    self.log.error("Failed to save kline for symbol", symbol=symbol, exc_info=True)
                    failed_symbols.append(symbol)

        return failed_symbols
