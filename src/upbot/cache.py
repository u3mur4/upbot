import hashlib
import itertools
import os
import requests
import glob
import pandas as pd

from numba import njit
from pathlib import Path
from datetime import date, timedelta
from multiprocessing.pool import ThreadPool

from upbot.util import first_kline_date

class _BinanceHistoricalDataDownloader:
    def __init__(self, symbol: str, urls: list[str], cache_dir: str, checksum: bool = False) -> None:
        self.symbol = symbol
        self.urls = urls
        self.checksum = checksum

        path = Path(os.path.join(cache_dir, symbol))
        path.mkdir(parents=True, exist_ok=True)
        self.output_dir = path

    @property
    def checksum_urls(self) -> list[str]:
        return [f"{url}.CHECKSUM" for url in self.urls] if self.checksum else []

    def url_to_save_path(self, url: str) -> str:
        file_name = os.path.basename(url)
        return os.path.join(self.output_dir, file_name)

    def _download_file(self, url):
        save_path = self.url_to_save_path(url)
        if os.path.exists(save_path):
            return f"CACHE: {url}"

        try:
            r = requests.get(url)
            if r.status_code != 200:
                return f"STATUS_CODE[{r.status_code}]: {url}"
            with open(save_path, "wb") as f:
                f.write(r.content)
            return f"DOWNLOAD: {url}"
        except Exception as e:
            return f"EXCEPTION: {url}\n{e}"

    def missing_files(self) -> list[str]:
        missing_urls = []
        for url in self.urls:
            save_path = self.url_to_save_path(url)
            if not os.path.exists(save_path):
                missing_urls.append(url)
            elif not self.is_valid_checksum(save_path):
                missing_urls.append(url)

        return missing_urls

    def is_valid_checksum(self, save_path: str) -> bool:
        if self.checksum:
            with open(save_path, "rb") as f:
                calculated_hash = hashlib.sha256(f.read()).hexdigest()
            with open(f"{save_path}.CHECKSUM", "rb") as f:
                line = f.read().decode()
                checksum_hash = line.split()[0]
                return checksum_hash != calculated_hash
        else:
            return True

    def _download(self, urls: list[str]):
        return ThreadPool().imap(self._download_file, urls)

    def _delete_checksum_files(self):
        for checksum_file in glob.glob(os.path.join(self.output_dir, "*.CHECKSUM")):
            os.remove(checksum_file)

    def _delete_old_daily_files(self):
        now = date.today()
        for data_file in glob.glob(os.path.join(self.output_dir, "*.zip")):
            parts = data_file.split("-")
            month_or_year = int(parts[-2])
            if month_or_year >= 1 and month_or_year <= 12 and month_or_year != now.month:
                print("delete old daily file:", data_file)
                os.remove(data_file)
                # os.remove(checksum_file)

    def run(self) -> list[str]:
        self._delete_checksum_files()
        self._delete_old_daily_files()
        urls = self.missing_files()
        retry = 1
        for _ in range(retry):
            for result in itertools.chain(self._download(self.checksum_urls), self._download(urls)):
                print(result)
            urls = self.missing_files()
            if not urls:
                break

        if urls:
            if len(urls) == 1 and self.urls[-1] == urls[0]:
                # if we cannot download the last url we skip it because it may be not updated yet
                self.urls.pop()
            else:
                raise ValueError("cannot download some files:\n" + "\n".join(urls))

        return list(map(self.url_to_save_path, self.urls))


class BinanceMarketDataKlineBuilder:
    BINANCE_MARKET_DATA_CACHE_DIR = "/mnt/data/other/binance-kline-history"

    def __init__(self, symbol: str, checksum: bool = False) -> None:
        self.symbol = symbol
        self.checksum = checksum

    @property
    def monthly_files(self) -> list[str]:
        file_names = []
        current = first_kline_date(self.symbol, "1s").date()
        now = date.today()
        while current < now and (current.year != now.year or current.month != now.month):
            file_name = f"{self.symbol}-1s-{current.year}-{current.month:02d}.zip"
            file_names.append(file_name)
            current = date(current.year + int(current.month / 12), ((current.month % 12) + 1), 1)

        return file_names

    @property
    def daily_files(self) -> list[str]:
        file_names = []
        now = date.today()
        current = date(now.year, now.month, day=1)
        first = first_kline_date(self.symbol, "1s").date()
        if first > current:
            current = first
        while current < now:
            file_name = f"{self.symbol}-1s-{current.year}-{current.month:02d}-{current.day:02d}.zip"
            file_names.append(file_name)
            current += timedelta(days=1)

        return file_names

    @property
    def urls(self) -> list[str]:
        url_paths = []
        for file_name in self.monthly_files:
            url = f"https://data.binance.vision/data/spot/monthly/klines/{self.symbol}/1s/{file_name}"
            url_paths.append(url)
        for file_name in self.daily_files:
            url = f"https://data.binance.vision/data/spot/daily/klines/{self.symbol}/1s/{file_name}"
            url_paths.append(url)
        return url_paths

    def _load_df(self, params) -> pd.DataFrame:
        file_path, interval = params[0], params[1]

        df = pd.read_csv(file_path, header=None, usecols=[0, 1, 2, 3, 4, 5])
        df.rename(columns={0: "date", 1: "open", 2: "high", 3: "low", 4: "close", 5: "volume"}, inplace=True)
        if interval:
            df["date"] = pd.to_datetime(df["date"], unit="ms")
            df.set_index("date", inplace=True)
            df = df.resample(interval).aggregate(
                {"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"}
            )
            df.reset_index(inplace=True)
        df.index = pd.RangeIndex(len(df.index))
        return df

    def _load_all_files(self, files: list[str], interval: str):
        params = zip(files, len(files) * [interval])
        results = ThreadPool().imap(self._load_df, params)
        return pd.concat(results, ignore_index=True, sort=False)

    def run(self, interval="1min"):
        downloader = _BinanceHistoricalDataDownloader(
            self.symbol, self.urls, BinanceMarketDataKlineBuilder.BINANCE_MARKET_DATA_CACHE_DIR, checksum=self.checksum
        )
        files = downloader.run()
        return self._load_all_files(files, interval)


@njit
def cumcustom(quantity, maker):
    running_total = 0.0
    total = []
    for q, m in zip(quantity, maker):
        #  On the opposite isBuyerMaker=false trade will qualify as BUY and highlight greenish.
        if m:
            running_total -= q
        else:
            running_total += q
        total.append(running_total)
    return total


class BinanceMarketDataAggTradeBuilder:
    BINANCE_MARKET_DATA_CACHE_DIR = "/mnt/data/other/binance-agg-trade-history"

    def __init__(self, symbol: str, checksum: bool = False) -> None:
        self.symbol = symbol
        self.checksum = checksum

    @property
    def monthly_files(self) -> list[str]:
        file_names = []
        current = date(year=2017, month=9, day=1)
        now = date.today()
        while current < now and (current.year != now.year or current.month != now.month):
            file_name = f"{self.symbol}-aggTrades-{current.year}-{current.month:02d}.zip"
            file_names.append(file_name)
            current = date(current.year + int(current.month / 12), ((current.month % 12) + 1), 1)

        return file_names

    @property
    def daily_files(self) -> list[str]:
        file_names = []
        now = date.today()
        current = date(now.year, now.month, day=1)
        first = first_kline_date(self.symbol, "1s").date()
        if first > current:
            current = first
        while current < now:
            file_name = f"{self.symbol}-aggTrades-{current.year}-{current.month:02d}-{current.day:02d}.zip"
            file_names.append(file_name)
            current += timedelta(days=1)

        return file_names

    @property
    def urls(self) -> list[str]:
        url_paths = []
        for file_name in self.monthly_files:
            url = f"https://data.binance.vision/data/spot/monthly/aggTrades/{self.symbol}/{file_name}"
            url_paths.append(url)
        for file_name in self.daily_files:
            url = f"https://data.binance.vision/data/spot/daily/aggTrades/{self.symbol}/{file_name}"
            url_paths.append(url)
        return url_paths

    def _load_df(self, path: str) -> pd.DataFrame:
        return pd.read_csv(path, header=None, usecols=[1, 2, 5, 6])

    def _load_all_files(self, files: list[str], interval: str):
        results = ThreadPool().imap(self._load_df, files)
        return pd.concat(results, ignore_index=True, sort=False)

    def run(self, interval="1min"):
        downloader = _BinanceHistoricalDataDownloader(
            self.symbol,
            self.urls,
            BinanceMarketDataAggTradeBuilder.BINANCE_MARKET_DATA_CACHE_DIR,
            checksum=self.checksum,
        )
        files = downloader.run()
        df = self._load_all_files(files, interval)

        # https://github.com/binance/binance-public-data
        df.rename(
            columns={
                0: "agg_trade_id",
                1: "price",
                2: "quantity",
                3: "first_id",
                4: "last_id",
                5: "timestamp",
                6: "maker",
                7: "best_price_match",
            },
            inplace=True,
        )
        df["cum_vol"] = cumcustom(df["quantity"].to_numpy(), df["maker"].to_numpy())
        df["cum_vol_btc"] = cumcustom(df["quantity"].to_numpy() * df["price"].to_numpy(), df["maker"].to_numpy())
        df["timestamp"] = pd.to_datetime(df["timestamp"], unit="ms")
        df.set_index("timestamp", inplace=True)
        df = df.resample(interval).apply(
            {"price": "mean", "quantity": "sum", "cum_vol": "last", "cum_vol_btc": "last"}
        )
        df.reset_index(inplace=True)
        df.index = pd.RangeIndex(len(df.index))
        return df

