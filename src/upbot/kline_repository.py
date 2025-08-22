from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone, timedelta
from pathlib import Path
from tempfile import NamedTemporaryFile
import shutil
import glob
import structlog
import tqdm
import time
import pandas as pd
from binance.spot import Spot

from typing import Iterator

from upbot.util import user_cache_dir, interval_to_str
from upbot.symbol_query import SymbolQuery
from upbot.meta import KlineMeta
from upbot.kline import Kline
from upbot.cache import BinanceMarketDataKlineBuilder


class KlineRepository:
    DEFAULT_CACHE_DIR = Path(user_cache_dir("crypto")).joinpath("kline")

    def __init__(self, cache_dir: Path | str = None):
        self.cache_dir = cache_dir or self.DEFAULT_CACHE_DIR
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.log = structlog.get_logger(module="KlineRepository")
        self.spot_client = Spot(show_limit_usage=True)

    def get_cache_file(self, symbol: str) -> Path:
        return self.cache_dir.joinpath(f"{symbol.upper()}.parquet")

    def get_cached_symbols(self) -> SymbolQuery:
        search_path = str(self.get_cache_file("*"))
        symbols = [Path(p).stem for p in glob.glob(search_path)]
        return SymbolQuery(symbols)

    def load_one(self, symbol: str) -> Kline | None:
        """Loads a single Kline object for the given symbol."""
        try:
            df = pd.read_parquet(self.get_cache_file(symbol))
            return Kline.from_df(symbol, df)
        except FileNotFoundError:
            self.log.warn("Cache file not found for symbol", symbol=symbol)
            # The intent is now crystal clear: we are creating an empty Kline.
            return Kline.empty(symbol)
        except Exception:
            self.log.error("Failed to load kline", symbol=symbol, exc_info=True)
            return None

    def load(self, symbols: SymbolQuery | str | list[str] = None) -> Iterator[Kline]:
        if symbols is None:
            symbols = self.get_cached_symbols()

        if not isinstance(symbols, SymbolQuery):
            symbols = SymbolQuery(symbols if isinstance(symbols, list) else [symbols])

        with ThreadPoolExecutor() as executor:
            # We submit the symbol string, and the worker handles the loading.
            future_to_symbol = {executor.submit(self.load_one, symbol): symbol for symbol in symbols}

            for future in as_completed(future_to_symbol):
                try:
                    kline = future.result()
                    if kline:
                        yield kline
                except Exception as exc:
                    symbol = future_to_symbol.get(future, "unknown")
                    self.log.error("Unhandled error in kline loading future", symbol=symbol, exception=str(exc))

    def save(self, kline: Kline, path: Path | str = None) -> None:
        if kline.interval != kline.BASE_INTERVAL and path is None:
            raise ValueError("cannot save resampled data to default location")

        # write to tmp path and move it to location to make sure the file doesn't get corrupted if abnormaly exiting
        tmpPath = NamedTemporaryFile(delete=False)
        tmpPath.close()
        kline.df.to_parquet(tmpPath.name)
        shutil.move(tmpPath.name, path or self.get_cache_file(kline.symbol))

        # dump meta data
        meta = KlineMeta.load(kline.symbol)
        meta.update(kline)
        meta.save()

    def save_many(self, klines: list[Kline]) -> list[str]:
        """
        Saves a list of Kline objects in parallel.

        This is more efficient for saving multiple objects than calling save()
        in a loop. It attempts to save all objects and returns a list of
        any symbols that failed.

        Args:
            klines: A list of Kline objects to save.

        Returns:
            A list of symbols for which the save operation failed.
        """
        failed_symbols = []

        with ThreadPoolExecutor() as executor:
            # Map each future back to the symbol for error reporting
            future_to_symbol = {executor.submit(self.save, kline): kline.symbol for kline in klines}

            for future in as_completed(future_to_symbol):
                symbol = future_to_symbol[future]
                try:
                    future.result()
                except Exception as exc:
                    self.log.error("Failed to save kline for symbol", symbol=symbol, exc_info=True)
                    failed_symbols.append(symbol)

        return failed_symbols

    def update(
        self,
        symbols: str | list[str] | Kline | list[Kline],
        progress=True,
        cache_valid: timedelta | None = None,
        save_if_updated: bool = True,
    ):
        if not isinstance(symbols, list):
            symbols = [symbols]

        pbar = tqdm.tqdm(symbols, disable=not progress, total=len(symbols))
        for symbol_or_kline in pbar:
            kline = self.load_one(symbol_or_kline) if isinstance(symbol_or_kline, str) else symbol_or_kline
            if kline is None:
                self.log.error("Skipping update for symbol that failed to load", symbol=symbol_or_kline)
                continue
            pbar.set_description(f"Updating {kline.symbol}...")
            status = self._update(kline, cache_valid, save_if_updated)
            if status:
                pbar.set_postfix_str(status)

    def _update(
        self,
        kline: Kline,
        cache_valid: timedelta | None = None,
        save_if_updated: bool = True,
    ) -> str | None:
        # use market data builder if kline is empty or older than 14 days
        if kline.empty or datetime.now(timezone.utc) - kline[-1].open_time > timedelta(days=14):
            try:
                builer = BinanceMarketDataKlineBuilder(kline.symbol)
                kline.df = builer.run(kline.interval)
                return "Full update"
            except Exception as e:
                self.log.error("Error while downloading market data", symbol=kline.symbol, exception=str(e))
                return None

        cache_valid = cache_valid or kline.interval

        start_time = kline[-1].open_time
        if datetime.now(timezone.utc) - start_time < cache_valid:
            self.log.info(
                "cache is valid, skipping update",
                start_time=start_time.isoformat(),
                cache_valid=str(cache_valid),
            )
            return "Cache valid"

        # update a previous, it my was a fraction candle not full
        start_time -= kline.interval * 2

        try:
            open_time, open, high, low, close, volume, weights = self._fetch_historical_klines(kline.symbol, kline.interval, start_time)
            kline.update_bars(open_time, open, high, low, close, volume)
        except Exception as e:
            self.log.warn("cache update exception", exception=str(e))
            return

        if not weights:
            weights = (None, None)

        self.log.info("cache updated", start_time=start_time.isoformat(), weight=weights[0])

        if save_if_updated:
            self.save(kline)

        return "Incremental update"


    def _fetch_historical_klines(self, symbol: str, interval: timedelta, start_time: datetime) -> tuple[list, list, list, list, list, list, tuple[int, int]]:
        sleep_weight = 500

        klines_start_time = int(start_time.timestamp() * 1000)
        open_time, open, high, low, close, volume = [], [], [], [], [], []
        while True:
            response = self.spot_client.klines(symbol=symbol, interval=interval_to_str(interval), startTime=klines_start_time, limit=1000)
            usage = response["limit_usage"]
            weight = int(usage["x-mbx-used-weight"])
            weight1m = int(usage["x-mbx-used-weight-1m"])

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

            if weight > sleep_weight or weight1m > sleep_weight:
                time.sleep(1)

        open_time = list(map(lambda timestamp: datetime.fromtimestamp(timestamp, timezone.utc), open_time))

        return open_time, open, high, low, close, volume, (weight, weight1m)
