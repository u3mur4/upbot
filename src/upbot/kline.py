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
from binance.websocket.spot.websocket_stream import SpotWebsocketStreamClient as WebsocketClient
from pathlib import Path
from datetime import timedelta, datetime
from bisect import bisect_left


from upbot.bar import Bar
from upbot.meta import KlineMeta
from upbot.cache import BinanceMarketDataKlineBuilder
from upbot.util import user_cache_dir, interval_to_str
from upbot.plot import Plotter


class Kline:
    def __init__(self, symbol: str, interval: str | timedelta = timedelta(minutes=5)):
        self.log = structlog.get_logger(symbol=symbol)
        self.symbol = symbol.upper()
        # s = time.monotonic()
        self.df = Kline.load_cache(symbol)
        # print(f"Elapsed time: {time.monotonic()-s:.6f} seconds")
        if self.df is None:
            self.df = pd.DataFrame()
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
    def load_cache(symbol) -> pd.DataFrame:
        with contextlib.suppress(FileNotFoundError):
            return pd.read_parquet(Kline.cache_file(symbol))

    @property
    def open_times(self) -> pd.Series:
        return self.df.date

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

        df = self.df.set_index("date")
        logic = {"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"}
        df = df.resample(interval).apply(logic)
        df = df.dropna()
        df = df.reset_index(level=0)

        self.df = df

    def save(self, path=None) -> None:
        if self.interval != timedelta(minutes=5) and path is None:
            raise ValueError("cannot save upsampled data to default location")

        df = self.df.copy()

        # write to tmp path and move it to location to make sure the file doesn't get corrupted if abnormaly exiting
        tmpPath = NamedTemporaryFile(delete=False)
        df.to_parquet(tmpPath)
        shutil.move(tmpPath.name, path or Kline.cache_file(self.symbol))

        # dump meta data
        meta = KlineMeta.load(self.symbol)
        meta.update(self)
        meta.save()

    def update(
        self, cache_valid: timedelta | None = None, spot: Spot | None = None, save_if_updated: bool = True
    ) -> int:
        # empty
        if not len(self):
            try:
                builer = BinanceMarketDataKlineBuilder(self.symbol)
                self.df = builer.run()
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

        self.log.info("updating cache", start_time=start_time.isoformat())

        try:
            open_time, open, high, low, close, volume, weights = historical_klines(
                self.symbol, self.interval_str, start_time, spot
            )
            self.extend(open_time, open, high, low, close, volume)
        except Exception as e:
            self.log.warn("cache update exception", exception=str(e))
            return 0, 0

        if save_if_updated:
            self.save()

        return weights[0]

    def time_to_index(self, time: datetime) -> int:
        if isinstance(time, float):
            time = datetime.fromtimestamp(time)
        return bisect_left(self.df.date, time)

    def _calc_index(self, value: datetime | timedelta | str | int) -> int:
        if value is None:
            return None
        if isinstance(value, str):
            if seconds := timeparse(value):
                value = timedelta(seconds=seconds)
            elif date := dateparser.parse(value, settings={"TIMEZONE": "utc", "RETURN_AS_TIMEZONE_AWARE": False}):
                value = date
        if isinstance(value, timedelta):
            return self.time_to_index(self.open_times.iloc[-1] - value)
        if isinstance(value, datetime):
            return self.time_to_index(value)
        if isinstance(value, int):
            return value
        raise ValueError("invalid index value")

    def limit(self, start: datetime | timedelta | str | int, end: datetime | timedelta | str | int = None):
        start_index = self._calc_index(start) or 0
        if start_index == len(self):
            raise ValueError("invalid start date")
        end_index = self._calc_index(end) or len(self)

        self.df = self.df[start_index:end_index].reset_index(drop=True)

    def append(
        self,
        open_time: datetime,
        open_price: float,
        high_price: float,
        low_price: float,
        close_price: float,
        volume: float = 0,
    ):
        row = pd.Series([open_time, open_price, high_price, low_price, close_price, volume], index=self.df.columns)
        self.df = self.df.append(row, ignore_index=True)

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
            index = self.time_to_index(open_time[0])
            if index >= len(self):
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
                date=open_time,
                open=open_price,
                high=high_price,
                low=low_price,
                close=close_price,
                volume=volume,
            )
        )

        self.df = pd.concat([self.df, df1], ignore_index=True, sort=False)

    def plot(self):
        plotter = Plotter()
        plotter.candlestick(self)
        plotter.show()

    def __iter__(self):
        return iter(Bar(self, 0))

    def __len__(self) -> int:
        return len(self.df)

    def copy(self) -> 'Kline':
        other = Kline(self.symbol, interval=self.interval)
        other.df = self.df.copy()
        return other

    def __getitem__(self, index) -> Bar | list[Bar]:
        if isinstance(index, int):
            if index < 0:
                index = len(self) + index
            if index >= len(self):
                raise IndexError
            return Bar(self, index)
        elif isinstance(index, slice):
            start, stop, step = index.indices(len(self))
            return [Bar(self, index) for index in range(start, stop, step)]
        else:
            return Bar(self, self._calc_index(index))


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


def cached_symbols(quote_asset: str | None = None) -> list[str]:
    result = []

    for coin_path in glob.glob(str(Kline.cache_dir().joinpath("*.parquet"))):
        _, tail = os.path.split(coin_path)
        symbol = tail.removesuffix(".parquet")
        result.append(symbol)

    if quote_asset:
        quote_asset = quote_asset.upper()
        result = list(filter(lambda symbol: symbol.endswith(quote_asset), result))

    return result


def historical_klines(
    symbol: str, interval: str, start_time: datetime, spot: Spot = None
) -> tuple[list, list, list, list, list, list, tuple[int, int]]:
    spot = spot or Spot(show_limit_usage=True)
    sleep_weight = 500

    klines_start_time = int(start_time.timestamp() * 1000)
    open_time, open, high, low, close, volume = [], [], [], [], [], []
    while True:
        response = spot.klines(symbol=symbol, interval=interval, startTime=klines_start_time, limit=1000)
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

    open_time = list(map(lambda timestamp: datetime.utcfromtimestamp(timestamp), open_time))

    return open_time, open, high, low, close, volume, (weight, weight1m)


def load_klines(symbols: list[str] = None, interval="5m", meta_filter=None, kline_filter=None) -> Iterator[Kline]:
    if symbols is None:
        symbols = cached_symbols(quote_asset="BTC")

    with ThreadPoolExecutor() as executor:
        future_to_symbol = {
            executor.submit(__load_kline_worker, symbol, interval, meta_filter, kline_filter): symbol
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


def __load_kline_worker(symbol, interval, meta_filter, kline_filter):
    meta = KlineMeta.load(symbol)

    if meta_filter is None and meta.default_filter() or meta_filter is not None and meta_filter(meta):
        return

    kline = Kline(symbol, interval)
    if kline_filter is not None and kline_filter(kline):
        return
    return kline
