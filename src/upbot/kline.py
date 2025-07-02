import contextlib
import glob
import os
import shutil
import time
import json
import pandas as pd
import structlog
import dateparser


from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Iterator, Self
from pytimeparse.timeparse import timeparse
from tempfile import NamedTemporaryFile
from binance.spot import Spot
from binance.websocket.spot.websocket_stream import (
    SpotWebsocketStreamClient as WebsocketClient,
)
from pathlib import Path
from datetime import timedelta, datetime, date
from bisect import bisect_left
from multiprocessing.pool import ThreadPool
import tqdm


from upbot.bar import Bar
from upbot.meta import KlineMeta
from upbot.cache import BinanceMarketDataKlineBuilder
from upbot.util import user_cache_dir, interval_to_str
from upbot.plot import Plotter
from upbot.util import coingecko_markets, filecache


class Kline:
    def __init__(
        self,
        symbol: str,
        interval: str | timedelta = timedelta(minutes=5),
        load_cache=True,
    ):
        self.log = structlog.get_logger(symbol=symbol)
        self.symbol = symbol.upper()
        # s = time.monotonic()
        self.df = Kline.load_cache(symbol) if load_cache else None
        # print(f"Elapsed time: {time.monotonic()-s:.6f} seconds")
        if self.df is None:
            self.df = pd.DataFrame(columns=["open", "high", "low", "close", "volume"])
        self._interval = None
        self.interval = interval
        self.log = self.log.bind(interval=self.interval_str)

    @staticmethod
    def cache_dir() -> Path:
        cache_dir = Path(user_cache_dir("crypto"))
        cache_dir = cache_dir.joinpath("kline")
        cache_dir.mkdir(parents=True, exist_ok=True)
        return cache_dir

    @staticmethod
    def cache_file(symbol: str) -> Path:
        return Kline.cache_dir().joinpath(f"{symbol.upper()}.parquet")

    @staticmethod
    def cached_symbols(quote: str = None, filter_symbols: list[str] = None) -> list[str]:
        result = []


        for kline_cache_path in glob.glob(str(Kline.cache_file("*"))):
            _, tail = os.path.split(kline_cache_path)
            symbol = tail.removesuffix(".parquet")
            result.append(symbol.upper())

        if quote:
            quote = quote.upper()
            result = list(filter(lambda symbol: symbol.endswith(quote), result))

        if filter_symbols:
            filter_symbols = list(map(str.upper, filter_symbols))
            result = list(
                filter(
                    lambda symbol: symbol in filter_symbols
                    or (symbol.removesuffix(quote) in filter_symbols),
                    result,
                )
            )


        return result

    @staticmethod
    def top_by_marketcap(n: int, quote=None, exclude=None, exclude_stable=True) -> list[str]:
        stable_coin = ["USDT", "USDC", "BUSD", "DAI", "TUSD", "USDP", "USDD", "GUSD", "FEI", "USTC"]
        result = []

        if quote:
            quote_markets = binance_all_trading_symbols(quote=quote)

        for market in coingecko_markets():
            symbol = market["symbol"].upper()
            if exclude and symbol in exclude:
                continue
            if exclude_stable and symbol in stable_coin:
                continue

            if quote:
                market = f"{symbol}{quote}".upper()
                if market not in quote_markets:
                    continue

            result.append(market)

            if len(result) == n:
                break

        return result

    @staticmethod
    def load_cache(symbol) -> pd.DataFrame:
        with contextlib.suppress(FileNotFoundError):
            return pd.read_parquet(Kline.cache_file(symbol))

    @staticmethod
    def load(
        filter_symbols: list[str] = None, interval="5m", quote=None, meta_filter=None, kline_filter=None
    ) -> Iterator["Kline"]:
        symbols = Kline.cached_symbols(quote=quote, filter_symbols=filter_symbols)

        with ThreadPoolExecutor() as executor:
            future_to_symbol = {
                executor.submit(
                    _load_kline_worker, symbol, interval, meta_filter, kline_filter
                ): symbol
                for symbol in symbols
            }

            for future in as_completed(future_to_symbol):
                symbol = future_to_symbol[future]
                future_to_symbol.pop(future)  # remove future for memory saving
                try:
                    kline = future.result()
                    if kline is not None:
                        yield kline
                except Exception as exc:
                    print("%r generated an exception: %s" % (symbol, exc))

    @staticmethod
    def update_batch(quote=None, no_progress=False, filter_symbols=None):
        if quote:
            quote = quote.upper()

        trading_symbols = binance_all_trading_symbols(quote=quote, filter_symbols=filter_symbols)

        def update(symbol: str):
            kline = Kline(symbol)
            return kline.symbol, kline.update()

        results = ThreadPool(2).imap(update, trading_symbols)

        pbar = tqdm.tqdm(results, disable=no_progress, total=len(trading_symbols))
        for return_value in pbar:
            pass

    @property
    def open_times(self) -> pd.DatetimeIndex:
        return self.df.index

    @property
    def opens(self) -> pd.Series:
        return self.df.open

    @property
    def highs(self) -> pd.Series:
        return self.df.high

    @property
    def lows(self) -> pd.Series:
        return self.df.low

    @property
    def closes(self) -> pd.Series:
        return self.df.close

    @property
    def volumes(self) -> pd.Series:
        return self.df.volume

    def clear(self):
        self.df = pd.DataFrame(columns=self.df.columns)

    def to_satoshi(self):
        self.satoshi = True
        self.df[["open", "high", "low", "close"]] *= 100_000_000

    @property
    def interval_str(self) -> str:
        return interval_to_str(self.interval)

    @property
    def interval(self) -> timedelta:
        return self._interval

    @interval.setter
    def interval(self, interval: str | timedelta):
        if interval is None:
            return

        self._resample(interval)

        if len(self) > 2:
            self._interval = self[1].open_time - self[0].open_time
        elif isinstance(interval, timedelta):
            self._interval = interval
        else:
            self._interval = timedelta(seconds=timeparse(interval))

    def _resample(self, interval: timedelta | str):
        if self._interval == interval or len(self) == 0:
            return

        if isinstance(interval, str) and interval.endswith("m"):
            interval = interval + "in"

        logic = {
            "open": "first",
            "high": "max",
            "low": "min",
            "close": "last",
            "volume": "sum",
        }
        self.df = self.df.resample(interval).apply(logic).dropna()

    def save(self, path=None) -> None:
        if self.interval != timedelta(minutes=5) and path is None:
            raise ValueError("cannot save upsampled data to default location")

        # write to tmp path and move it to location to make sure the file doesn't get corrupted if abnormaly exiting
        tmpPath = NamedTemporaryFile(delete=False)
        tmpPath.close()
        self.df.to_parquet(tmpPath.name)
        shutil.move(tmpPath.name, path or Kline.cache_file(self.symbol))

        # dump meta data
        meta = KlineMeta.load(self.symbol)
        meta.update(self)
        meta.save()

    def update(
        self,
        cache_valid: timedelta | None = None,
        spot: Spot | None = None,
        save_if_updated: bool = True,
    ) -> int:
        # use market data builder if kline is empty or older than 30 days
        if not len(self) or datetime.utcnow() - self[-1].open_time > timedelta(days=30):
            try:
                builer = BinanceMarketDataKlineBuilder(self.symbol)
                self.df = builer.run(interval="5min")
            except Exception as e:
                print(f"error while downloading market data {self.symbol}\n{e}")
                return 0

        cache_valid = cache_valid or self.interval

        start_time = self[-1].open_time
        if datetime.utcnow() - start_time < cache_valid:
            self.log.info(
                "cache is valid, skipping update",
                start_time=start_time.isoformat(),
                cache_valid=str(cache_valid),
            )
            return 0

        # update a previous, it my was a fraction candle not full
        start_time -= self.interval * 2

        try:
            open_time, open, high, low, close, volume, weights = _binanace_historical_klines(
                self.symbol, self.interval_str, start_time, spot
            )
            self.extend(open_time, open, high, low, close, volume)
        except Exception as e:
            self.log.warn("cache update exception", exception=str(e))
            return 0, 0

        self.log.info(
            "cache updated", start_time=start_time.isoformat(), weight=weights[0]
        )

        if save_if_updated:
            self.save()

        return weights[0]

    def find_closest_int_index(
        self, value: datetime | timedelta | str | int | float
    ) -> int:
        if isinstance(value, str):
            if seconds := timeparse(value):
                value = timedelta(seconds=seconds)
            elif date_ := dateparser.parse(
                value, settings={"TIMEZONE": "utc", "RETURN_AS_TIMEZONE_AWARE": False}
            ):
                value = date_

        if isinstance(value, timedelta):
            value = self[-1].open_time - value

        if isinstance(value, float):
            value = pd.to_datetime(value, unit="ms")

        if isinstance(value, date) and not isinstance(value, datetime):
            # Convert date to datetime
            value = datetime.combine(value, datetime.min.time())

        if isinstance(value, datetime):
            # Find the closest row to the specified datetime
            value = int(self.df.index.get_indexer([value], method="nearest")[0])

        if isinstance(value, int):
            return value

        raise ValueError("invalid value")

    def _parse_time_delta(self, time_str: str) -> timedelta:
        """
        Helper function to parse strings like '1d', '3h' into timedelta objects.

        Parameters:
        - time_str: A string representing a time period (e.g., '1d', '3h').

        Returns:
        - A timedelta object representing the time delta.
        """
        unit = time_str[-1]  # Get the unit (e.g., 'd', 'h', 'm')
        amount = int(time_str[:-1])  # Get the number part of the string
        if unit == "d":
            return timedelta(days=amount)
        elif unit == "h":
            return timedelta(hours=amount)
        elif unit == "m":
            return timedelta(minutes=amount)
        elif unit == "M":  # mounth
            return timedelta(weeks=4 * amount)
        elif unit == "w":
            return timedelta(weeks=amount)
        elif unit == "y":
            return timedelta(weeks=52 * amount)
        else:
            raise ValueError(f"Unrecognized time unit: {unit}")

    def limit_by_loockback(
        self, lookback: timedelta | str | None, offset: timedelta | str | None = None
    ):
        """
        Applies a time filter based on the lookback period and offset to limit the data.

        Parameters:
        - lookback: Time range to look back from the most recent data (e.g., '1d', '1w', '1m'). Defaults to first candle.
        - offset: Time to offset from the most recent data (e.g., '1d', '3h'). Defaults to None.
        """
        if len(self) == 0:
            return

        # Get the current most recent time in the dataset
        most_recent_time = self.df.index[-1]

        # Parse lookback and offset into timedelta objects if they are strings
        lookback_delta = (
            self._parse_time_delta(lookback) if isinstance(lookback, str) else lookback
        )
        offset_delta = (
            self._parse_time_delta(offset) if isinstance(offset, str) else offset
        )

        # Apply offset (if any) to the most recent time
        if offset_delta is not None:
            most_recent_time -= offset_delta

        # Determine the start time by subtracting the lookback period from the (possibly offset) most recent time
        if lookback_delta is not None:
            start_time = most_recent_time - lookback_delta
        else:
            start_time = None  # If no lookback is provided, start at the beginning of the dataset

        # Use the `limit` function to filter the DataFrame based on start and most recent times
        self.limit_by_time(start=start_time, end=most_recent_time)

    def limit_by_time(
        self,
        start: datetime | timedelta | str | int,
        end: datetime | timedelta | str | int = None,
    ):
        start_index = self.find_closest_int_index(start) if start is not None else 0
        end_index = (
            self.find_closest_int_index(end) if end is not None else len(self) - 1
        )
        self.df = self.df.iloc[start_index : end_index + 1]

    def append(
        self,
        open_time: datetime,
        open_price: float,
        high_price: float,
        low_price: float,
        close_price: float,
        volume: float = 0,
    ):
        self.df.loc[open_time] = [
            open_price,
            high_price,
            low_price,
            close_price,
            volume,
        ]

    def extend(self, open_time, open_price, high_price, low_price, close_price, volume):
        if not isinstance(open_price, list):
            open_time, open_price, high_price, low_price, close_price, volume = (
                [open_time],
                [open_price],
                [high_price],
                [low_price],
                [close_price],
                [volume],
            )

        if not open_time:
            return

        # self.log.info("extending kline", bars=len(open_time))

        # update bars that is already is in
        while open_time:
            index = self.find_closest_int_index(open_time[0])
            if index >= len(self) or self[index].open_time != open_time[0]:
                break

            bar = Bar(self, index)
            bar.open = open_price[0]
            bar.high = high_price[0]
            bar.low = low_price[0]
            bar.close = close_price[0]
            bar.volume = volume[0]

            # remove it
            open_time = open_time[1:]
            open_price = open_price[1:]
            high_price = high_price[1:]
            low_price = low_price[1:]
            close_price = close_price[1:]
            volume = volume[1:]

        df1 = pd.DataFrame(
            dict(
                open=open_price,
                high=high_price,
                low=low_price,
                close=close_price,
                volume=volume,
            ),
            index=open_time,
        )

        self.df = pd.concat([self.df, df1])

    def plot(self):
        plotter = Plotter()
        plotter.candlestick(self.df)
        plotter.show()

    def __iter__(self):
        return iter(Bar(self, 0))

    def __len__(self) -> int:
        return len(self.df)

    def copy(self) -> "Kline":
        other = Kline(self.symbol, interval=self.interval, load_cache=False)
        other.df = self.df.copy()
        return other

    def __getitem__(self, index) -> Bar | list[Bar]:
        if isinstance(index, slice):
            start = self.find_closest_int_index(index.start)
            stop = self.find_closest_int_index(index.stop) if index.stop else index.stop
            start, stop, step = slice(start, stop, index.step).indices(len(self))
            return [Bar(self, index) for index in range(start, stop, step)]
        else:
            return Bar(self, self.find_closest_int_index(index))


class LiveKline(Kline):
    def __init__(self, *arg, **kwargs) -> None:
        super().__init__(*arg, **kwargs)
        self.update()
        self.ws_client = WebsocketClient(on_message=self.__kline_updater)
        # self.ws_client.daemon = True
        # self.ws_client.start()

        self.ws_client.kline(self.symbol, self.interval_str)

        self.on_update = None
        self.on_new_bar = None

    def __kline_updater(self, _, msg):
        msg = json.loads(msg)

        if msg.get("k") is None:
            return

        prev_len = len(self)
        self.extend(
            open_time=datetime.utcfromtimestamp(msg["k"]["t"] / 1000),
            open_price=float(msg["k"]["o"]),
            high_price=float(msg["k"]["h"]),
            low_price=float(msg["k"]["l"]),
            close_price=float(msg["k"]["c"]),
            volume=float(msg["k"]["v"]),
        )
        if self.on_update is not None:
            self.on_update(self)
        if self.on_new_bar is not None and len(self) != prev_len:
            self.on_new_bar(self)


def _binanace_historical_klines(
    symbol: str, interval: str, start_time: datetime, spot: Spot = None
) -> tuple[list, list, list, list, list, list, tuple[int, int]]:
    spot = spot or Spot(show_limit_usage=True)
    sleep_weight = 500

    klines_start_time = int(start_time.timestamp() * 1000)
    open_time, open, high, low, close, volume = [], [], [], [], [], []
    while True:
        response = spot.klines(
            symbol=symbol, interval=interval, startTime=klines_start_time, limit=1000
        )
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

        klines_start_time = int(open_time[-1] * 1000 + timeparse(interval) * 1000)

        if weight > sleep_weight or weight1m > sleep_weight:
            time.sleep(1)

    open_time = list(
        map(lambda timestamp: datetime.utcfromtimestamp(timestamp), open_time)
    )

    return open_time, open, high, low, close, volume, (weight, weight1m)


def _load_kline_worker(symbol, interval, meta_filter, kline_filter):
    meta = KlineMeta.load(symbol)

    if (
        meta_filter is None
        and meta.default_filter()
        or meta_filter is not None
        and meta_filter(meta)
    ):
        return

    kline = Kline(symbol, interval)
    if kline_filter is not None and kline_filter(kline):
        return
    return kline


@filecache(24 * 60 * 60)
def binance_all_trading_symbols(quote=None, filter_symbols=None):
    spot = Spot()
    info = spot.exchange_info()

    symbols = info["symbols"]
    symbols = list(filter(lambda symbol: symbol["status"] == "TRADING", symbols))
    if quote:
        symbols = list(
            filter(lambda symbol: symbol["quoteAsset"] == str(quote).upper(), symbols)
        )

    symbols = [symbol["symbol"] for symbol in symbols]

    if filter_symbols:
        filter_symbols = list(map(str.upper, filter_symbols))
        symbols = list(
            filter(
                lambda symbol: symbol in filter_symbols
                or (symbol.removesuffix(quote) in filter_symbols),
                symbols,
            )
        )


    return symbols

