import hashlib
import os
import requests
import structlog
import pandas as pd
import shutil

from pathlib import Path
from datetime import date, timedelta
from multiprocessing.pool import ThreadPool

from upbot.util import first_kline_date, timedelta_to_pandas_freq
import zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed
import tempfile
import xml.etree.ElementTree as ET


class HistoricalDataDownloader:
    def __init__(self, urls: list[str], cache_dir: str | Path, checksum: bool = True) -> None:
        self.urls = urls
        self.checksum = checksum
        self.output_dir = Path(cache_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.log = structlog.get_logger(module="HistoricalDataDownloader")

    def checksum_url(self, url) -> str:
        return f"{url}.CHECKSUM"

    def url_to_save_path(self, url: str) -> Path:
        file_name = os.path.basename(url)
        return self.output_dir.joinpath(file_name)

    def _download_url(self, url: str) -> Path | None:
        save_path = self.url_to_save_path(url)
        if save_path.exists():
            return save_path

        try:
            r = requests.get(url)
            if r.status_code != 200:
                self.log.error("Failed to download data", url=url, status_code=r.status_code)
                return None
            with tempfile.NamedTemporaryFile(delete=False) as tmp_file:
                tmp_file.write(r.content)
                tmp_file_path = tmp_file.name
            shutil.move(tmp_file_path, save_path)
            return save_path
        except Exception as e:
            self.log.error("Failed to download data", url=url, exception=str(e))
            return None


    def _download_url_many(self, urls: list[str]) -> dict[str, Path | None]:
        results = {}
        with ThreadPoolExecutor() as executor:
            future_to_url = {executor.submit(self._download_url, url): url for url in urls}
            for future in as_completed(future_to_url):
                url = future_to_url[future]
                try:
                    results[url] = future.result()
                except Exception as exc:
                    self.log.error(f"Error downloading {url}: {exc}")
                    results[url] = None
        return results

    def _delete_old_daily_files(self):
        now = date.today()
        for data_file in self.output_dir.glob("*-*-*.zip"):
            try:
                parts = data_file.name.split("-")
                year = int(parts[-3])
                month = int(parts[-2])
                if year != now.year or month != now.month:
                    self.log.info("Deleting old daily file", file=str(data_file))
                    data_file.unlink()
            except (ValueError, IndexError):
                continue

    def run(self) -> dict[str, Path | None]:
        """
        Downloads and validates all required files.

        Returns:
            A dictionary mapping each original data URL to its valid local Path,
            or None if the download or checksum validation failed.
        """
        self.log.info("Starting download process...")
        self._delete_old_daily_files()

        # 1. Determine all files that need to be downloaded
        urls_to_download = self._get_files_to_download()

        # 2. Download all missing files (data and checksums) in one batch
        self.log.info("Downloading missing files", count=len(urls_to_download))
        self._download_url_many(urls_to_download)

        # 3. Validate and build the final results
        final_results = {}
        for data_url in self.urls:
            data_path = self.url_to_save_path(data_url)
            checksum_url = self.checksum_url(data_url)
            checksum_path = self.url_to_save_path(checksum_url)
            if data_path.exists() and self._is_checksum_valid(data_path, checksum_path):
                final_results[data_url] = data_path
            else:
                final_results[data_url] = None
                self.log.warn("Validation failed for file", url=data_url)

        self.log.info("Download process finished.")
        return final_results


    def _get_files_to_download(self) -> list[str]:
        """Identifies data and checksum files that are missing or invalid."""
        missing_urls = []
        for data_url in self.urls:
            data_path = self.url_to_save_path(data_url)
            checksum_url = self.checksum_url(data_url)
            checksum_path = self.url_to_save_path(checksum_url)

            # Check if data file or its checksum is missing, or if checksum is invalid
            if not data_path.exists() or (self.checksum and not checksum_path.exists()):
                missing_urls.append(data_url)
                if self.checksum:
                    missing_urls.append(checksum_url)
            elif self.checksum and not self._is_checksum_valid(data_path, checksum_path):
                # If checksum is invalid, we need to re-download both data and checksum
                self.log.warn("Invalid checksum, scheduling for re-download", file=data_path.name)
                missing_urls.append(data_url)
                missing_urls.append(checksum_url)

        # Return unique list of URLs
        return list(dict.fromkeys(missing_urls))

    def _is_checksum_valid(self, data_path: Path, checksum_path: Path) -> bool:
        """Checks if the checksum for a given data file is valid."""
        if not self.checksum:
            return True # Checksumming is disabled, so it's always "valid"

        try:
            with open(data_path, "rb") as f_data:
                calculated_hash = hashlib.sha256(f_data.read()).hexdigest()

            with open(checksum_path, "r") as f_checksum:
                expected_hash = f_checksum.read().strip().split()[0]

            return calculated_hash == expected_hash
        except (IOError, IndexError) as e:
            self.log.error("Failed to validate checksum", path=str(data_path), error=str(e))
            return False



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
        downloader = HistoricalDataDownloader(
            self.symbol, self.urls, BinanceMarketDataKlineBuilder.BINANCE_MARKET_DATA_CACHE_DIR, checksum=self.checksum
        )
        files = downloader.run()
        return self._load_all_files(files, interval)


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
        downloader = HistoricalDataDownloader(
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
