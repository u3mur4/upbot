from functools import cached_property, partial
import hashlib
import os
import requests
import pandas as pd
import shutil
import re
import zipfile

from pathlib import Path
from typing import Callable
from datetime import date, timedelta

from concurrent.futures import ThreadPoolExecutor, as_completed
import tempfile
import xml.etree.ElementTree as ET

from upbot.util import timedelta_to_pandas_freq, interval_to_str
from upbot.log import get_logger


class HistoricalDataDownloader:
    def __init__(self, urls: list[str], cache_dir: str | Path, checksum: bool = True) -> None:
        self.urls = urls
        self.checksum = checksum
        self.output_dir = Path(cache_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.log = get_logger("HistoricalDataDownloader")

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
            self.log.info("Downloading data", url=url, save_path=str(save_path))
            # Use a temporary file to avoid partial writes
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
            return True  # Checksumming is disabled, so it's always "valid"

        # TODO: Hack! This is a temporary workaround for a specific file that has an incorrect checksum.
        if data_path.name == "BCHUSDT-1s-2023-04.zip":
            return True

        try:
            with open(data_path, "rb") as f_data:
                calculated_hash = hashlib.sha256(f_data.read()).hexdigest()

            with open(checksum_path, "r") as f_checksum:
                expected_hash = f_checksum.read().strip().split()[0]

            return calculated_hash == expected_hash
        except (IOError, IndexError) as e:
            self.log.error("Failed to validate checksum", path=str(data_path), error=str(e))
            return False


def _list_monthly_s3_files(s3_prefix: str) -> list[str]:
    """Queries the Binance S3 bucket and returns a sorted list of .zip filenames."""
    S3_URL = "https://s3-ap-northeast-1.amazonaws.com/data.binance.vision"
    try:
        response = requests.get(S3_URL, params={"prefix": s3_prefix})
        response.raise_for_status()
        root = ET.fromstring(response.content)
        filenames = [key.text.rsplit("/", 1)[-1] for key in root.findall("{*}Contents/{*}Key") if key.text and key.text.endswith(".zip")]
        filenames.sort()
        return filenames
    except (requests.RequestException, ET.ParseError) as e:
        # log this error
        return []


def _generate_daily_dates_for_current_month() -> list[date]:
    """Generates a list of dates from the 1st of the current month until today."""
    dates = []
    now = date.today()
    current = date(now.year, now.month, 1)
    while current < now:
        dates.append(current)
        current += timedelta(days=1)
    return dates


def _extract_year_month_from_url(url: str) -> str | None:
    """Extracts 'YYYY-MM' from a URL string like '...-2023-05.zip'."""
    # This regex is robust enough to find the year-month part at the end of a URL.
    match = re.search(r"(\d{4}-\d{2})\.zip$", url)
    return match.group(1) if match else None


def _run_build_pipeline(
    monthly_urls: list[str], daily_urls: list[str], cache_dir: Path, checksum: bool, processing_func: Callable, target_interval: timedelta
) -> pd.DataFrame:
    """
    Generic pipeline to download, process, and concatenate data.

    - All monthly files must be present.
    - Daily files are optional, but missing files must be a consecutive block at the end.
    """
    downloader = HistoricalDataDownloader(urls=monthly_urls + daily_urls, cache_dir=cache_dir, checksum=checksum)
    download_results = downloader.run()

    monthly_paths = [download_results.get(url) for url in monthly_urls]
    daily_paths = [download_results.get(url) for url in daily_urls]

    if any(path is None for path in monthly_paths):
        raise ValueError("Not all monthly files were downloaded successfully. Please check the logs.")

    # Check if missing daily files are only at the end
    first_none_after_file = any(path is None and any(p is not None for p in daily_paths[i + 1 :]) for i, path in enumerate(daily_paths))
    if first_none_after_file:
        daily_paths = []  # ignore all daily files
    else:
        # keep daily files up to last non-None
        last_valid = max((i for i, p in enumerate(daily_paths) if p is not None), default=-1) + 1
        daily_paths = daily_paths[:last_valid]

    valid_paths = [p for p in monthly_paths + daily_paths if p is not None]
    if not valid_paths:
        return pd.DataFrame()

    with ThreadPoolExecutor() as executor:
        func = partial(processing_func, interval=target_interval)
        results = list(executor.map(func, valid_paths))

    return pd.concat(results, sort=False) if results else pd.DataFrame()


class KlineBuilder:
    """Builds Kline data. Always downloads 1s source data and resamples."""

    BASE_URL = "https://data.binance.vision/data/spot"
    CACHE_ROOT = Path("/mnt/data/other/binance-history")
    SOURCE_INTERVAL = "1s"  # Design decision: This is now a constant.

    def __init__(self, symbol: str, cache_root: str = None, checksum: bool = True):
        self.symbol = symbol.upper()
        self.cache_dir = Path(cache_root or self.CACHE_ROOT) / "klines" / self.symbol
        self.checksum = checksum
        self.log = get_logger("KlineBuilder").bind(symbol=self.symbol)

    @cached_property
    def monthly_urls(self) -> list[str]:
        monthly_urls = []
        s3_prefix = f"data/spot/monthly/klines/{self.symbol}/{self.SOURCE_INTERVAL}/"
        monthly_filenames = _list_monthly_s3_files(s3_prefix)
        for fname in monthly_filenames:
            monthly_urls.append(f"{self.BASE_URL}/monthly/klines/{self.symbol}/{self.SOURCE_INTERVAL}/{fname}")
        return monthly_urls

    @cached_property
    def daily_urls(self) -> list[str]:
        # 1. Check if there is any monthly data to begin with.
        if not self.monthly_urls:
            return []

        # 2. Get the date from the last available monthly file.
        last_monthly_url = self.monthly_urls[-1]
        last_monthly_date_str = _extract_year_month_from_url(last_monthly_url)

        if not last_monthly_date_str:
            # Could not parse the date, safest to return nothing.
            return []

        # 3. Perform the date comparison.
        last_monthly_period = pd.to_datetime(last_monthly_date_str).to_period("M")
        required_period = (pd.Timestamp.now() - pd.DateOffset(months=1)).to_period("M")

        if last_monthly_period < required_period:
            # The data is stale. Do not include any daily files.
            self.log.debug("Stale monthly data", last_monthly_period=last_monthly_period)
            return []

        # --- If the check passes, generate the daily URLs ---
        daily_urls = []
        for d in _generate_daily_dates_for_current_month():
            filename = f"{self.symbol}-{self.SOURCE_INTERVAL}-{d.year}-{d.month:02d}-{d.day:02d}.zip"
            daily_urls.append(f"{self.BASE_URL}/daily/klines/{self.symbol}/{self.SOURCE_INTERVAL}/{filename}")

        return daily_urls

    def run(self, target_interval: timedelta) -> pd.DataFrame:
        """Downloads 1s data and resamples to the target interval."""
        self.log.info("Starting Kline download", symbol=self.symbol, target_interval=target_interval)
        return _run_build_pipeline(
            monthly_urls=self.monthly_urls,
            daily_urls=self.daily_urls,
            cache_dir=self.cache_dir,
            checksum=self.checksum,
            processing_func=self._process_file,
            target_interval=target_interval,
        )

    def _process_file(self, file_path: Path, interval: timedelta) -> pd.DataFrame:
        self.log.info("Processing file", file_path=str(file_path), interval=interval_to_str(interval))
        df = pd.read_csv(file_path, header=None, usecols=[0, 1, 2, 3, 4, 5])
        df.rename(columns={0: "date", 1: "open", 2: "high", 3: "low", 4: "close", 5: "volume"}, inplace=True)
        # Note: The timestamp for SPOT Data from January 1st 2025 onwards will be in microseconds.
        if df["date"].astype(str).str.len().value_counts().idxmax() == 16:
            df["date"] = pd.to_datetime(df["date"], unit="us", utc=True)
        else:
            df["date"] = pd.to_datetime(df["date"], unit="ms", utc=True)
        df.set_index("date", inplace=True)
        if interval is not None:
            df = df.resample(timedelta_to_pandas_freq(interval)).aggregate({"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"})
        return df


class AggTradeBuilder:
    BASE_URL = "https://data.binance.vision/data/spot"
    CACHE_ROOT = Path("/mnt/data/other/binance-history")

    def __init__(self, symbol: str, cache_root: str = None, checksum: bool = True):
        self.symbol = symbol.upper()
        self.cache_dir = Path(cache_root or self.CACHE_ROOT) / "aggTrades" / self.symbol
        self.checksum = checksum

    @cached_property
    def monthly_urls(self) -> list[str]:
        monthly_urls = []
        s3_prefix = f"monthly/aggTrades/{self.symbol}/"
        monthly_filenames = _list_monthly_s3_files(s3_prefix)
        for fname in monthly_filenames:
            monthly_urls.append(f"{self.BASE_URL}/monthly/aggTrades/{self.symbol}/{fname}")
        return monthly_urls

    @cached_property
    def daily_urls(self) -> list[str]:
        daily_urls = []
        for d in _generate_daily_dates_for_current_month():
            filename = f"{self.symbol}-aggTrades-{d.year}-{d.month:02d}-{d.day:02d}.zip"
            daily_urls.append(f"{self.BASE_URL}/daily/aggTrades/{self.symbol}/{filename}")

        return daily_urls

    def run(self, target_interval: timedelta) -> pd.DataFrame:
        """Downloads aggTrades and optionally resamples them."""
        return _run_build_pipeline(
            monthly_urls=self.monthly_urls,
            daily_urls=self.daily_urls,
            cache_dir=self.cache_dir,
            checksum=self.checksum,
            processing_func=self._process_file,
            target_interval=target_interval,
        )

    def _process_file(self, path: str, interval: timedelta) -> pd.DataFrame:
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
                # Note: The timestamp for SPOT Data from January 1st 2025 onwards will be in microseconds.
                if df["timestamp"].astype(str).str.len().value_counts().idxmax() == 16:
                    df["timestamp"] = pd.to_datetime(df["timestamp"], unit="us", utc=True)
                else:
                    df["timestamp"] = pd.to_datetime(df["timestamp"], unit="ms", utc=True)
                df.set_index("timestamp", inplace=True)

                if interval is not None:
                    df = df.resample(timedelta_to_pandas_freq(interval)).apply({"price": "mean", "quantity": "sum", "cum_vol": "last", "cum_vol_btc": "last"})
                return df
