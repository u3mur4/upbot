import hashlib
import itertools
import os
import requests
import glob
import pandas as pd

# from numba import njit
from pathlib import Path
from datetime import date, timedelta
from multiprocessing.pool import ThreadPool

from upbot.util import first_kline_date, timedelta_to_pandas_freq
import zipfile
import xml.etree.ElementTree as ET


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

        # could not download some files
        if urls:
            first_index = self.urls.index(urls[0])
            # return only the files that were downloaded
            return list(map(self.url_to_save_path, self.urls[:first_index]))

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
        # Note: The timestamp for SPOT Data from January 1st 2025 onwards will be in microseconds.
        if df["date"].astype(str).str.len().value_counts().idxmax() == 16:
            df["date"] = pd.to_datetime(df["date"], unit="us")
        else:
            df["date"] = pd.to_datetime(df["date"], unit="ms")
        df.set_index("date", inplace=True)
        df = df.resample(timedelta_to_pandas_freq(interval)).aggregate({"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"})
        return df

    def _load_all_files(self, files: list[str], interval: timedelta):
        params = zip(files, len(files) * [interval])
        results = ThreadPool().imap(self._load_df, params)
        return pd.concat(results, sort=False)

    def run(self, interval: timedelta):
        downloader = _BinanceHistoricalDataDownloader(
            self.symbol, self.urls, BinanceMarketDataKlineBuilder.BINANCE_MARKET_DATA_CACHE_DIR, checksum=self.checksum
        )
        files = downloader.run()
        return self._load_all_files(files, interval)


# @njit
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

    # Use a class-level constant for the S3 bucket URL.
    _BASE_URL = "https://s3-ap-northeast-1.amazonaws.com/data.binance.vision"

    def __init__(self, symbol: str, checksum: bool = False) -> None:
        self.symbol = symbol
        self.checksum = checksum

    @property
    def monthly_files(self) -> list[str]:
        """
        Fetches the list of monthly aggTrades .zip files for the symbol
        by querying the S3 bucket index.

        This operation makes a single network request and is cached after the
        first access.

        Returns:
            A list of file names (e.g., ['LINKUSDT-aggTrades-2019-01.zip', ...])
            or an empty list if the request fails or no files are found.
        """
        # 1. Construct the request parameters
        # The prefix defines the 'directory' in the S3 bucket to list.
        prefix = f"data/spot/monthly/aggTrades/{self.symbol}/"
        params = {"delimiter": "/", "prefix": prefix}

        file_names = []
        try:
            # 2. Make the HTTP GET request to the S3 bucket URL
            response = requests.get(self._BASE_URL, params=params)

            # Raise an exception for bad status codes (4xx or 5xx)
            response.raise_for_status()

            # 3. Parse the XML response
            # Use response.content for robust encoding handling
            root = ET.fromstring(response.content)

            # 4. Find all <Key> elements and extract the file names
            # The S3 response may include a namespace, which ElementTree requires.
            # A common one is 'http://s3.amazonaws.com/doc/2006-03-01/'.
            # We will search for tags ignoring the namespace for simplicity and robustness.
            for contents in root.findall("{*}Contents"):
                key_element = contents.find("{*}Key")
                if key_element is not None and key_element.text:
                    key_text = key_element.text
                    # We only want the .zip files, not the .CHECKSUM files
                    if key_text.endswith(".zip"):
                        # The key is the full path, so we split by '/' and take the last part
                        filename = key_text.rsplit("/", 1)[-1]
                        file_names.append(filename)

        except requests.RequestException as e:
            # log.error(f"Failed to fetch file list for {self.symbol}: {e}")
            # Return an empty list to indicate failure
            return []
        except ET.ParseError as e:
            # log.error(f"Failed to parse XML response for {self.symbol}. Response text: {response.text[:500]}... Error: {e}")
            return []

        # The files are often not sorted in the XML response, so we sort them.
        file_names.sort()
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

    def _url_is_valid(self, url: str) -> bool:
        r = requests.head(url)
        return r.status_code == 200

    def get_monthly_file_url(self, file_name: str) -> str:
        return f"https://data.binance.vision/data/spot/monthly/aggTrades/{self.symbol}/{file_name}"

    def get_daily_file_url(self, file_name: str) -> str:
        return f"https://data.binance.vision/data/spot/daily/aggTrades/{self.symbol}/{file_name}"

    @property
    def urls(self) -> list[str]:
        url_paths = []
        for file_name in self.monthly_files:
            url_paths.append(self.get_monthly_file_url(file_name))
        for file_name in self.daily_files:
            url_paths.append(self.get_daily_file_url(file_name))
        return url_paths

    def _load_df(self, path: str, interval: str = None) -> pd.DataFrame:
        with zipfile.ZipFile(path, "r") as z:
            # Assuming the first file in the zip is the one to read
            file_name = z.namelist()[0]
            with z.open(file_name) as f:
                df = pd.read_csv(f, header=None, usecols=[1, 2, 5, 6])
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
                # df["cum_vol"] = cumcustom(df["quantity"].to_numpy(), df["maker"].to_numpy())
                # df["cum_vol_btc"] = cumcustom(df["quantity"].to_numpy() * df["price"].to_numpy(), df["maker"].to_numpy())
                # Note: The timestamp for SPOT Data from January 1st 2025 onwards will be in microseconds.
                if df["timestamp"].astype(str).str.len().value_counts().idxmax() == 16:
                    df["timestamp"] = pd.to_datetime(df["timestamp"], unit="us")
                else:
                    df["timestamp"] = pd.to_datetime(df["timestamp"], unit="ms")
                # df.set_index("timestamp", inplace=True)

                if interval is not None:
                    df = df.resample(interval).apply({"price": "mean", "quantity": "sum", "cum_vol": "last", "cum_vol_btc": "last"})
                return df

    def _load_all_files(self, files: list[str], interval: str):
        results = ThreadPool().imap(self._load_df, files)
        return pd.concat(results, ignore_index=True, sort=False)

    def get_files(self):
        downloader = _BinanceHistoricalDataDownloader(
            self.symbol,
            self.urls,
            BinanceMarketDataAggTradeBuilder.BINANCE_MARKET_DATA_CACHE_DIR,
            checksum=self.checksum,
        )
        return downloader.run()

    def run_yields(self, interval="1min"):
        for file in self.get_files():
            yield (file, self._load_df(file, interval=interval))

    def run(self, interval="1min"):
        df = self._load_all_files(self.get_files(), interval)
        return df
