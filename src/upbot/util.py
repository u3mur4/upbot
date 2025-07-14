from functools import cache
import hashlib
import os
import pickle
import time
import tempfile
import requests

from binance.spot import Spot
from datetime import datetime, timedelta


def filecache(seconds_of_validity=86400):  # 1 day (24 hours * 60 minutes * 60 seconds)
    def decorator(func):
        def wrapper(*args, **kwargs):
            arg_str = str(args) + str(kwargs)
            hash_key = hashlib.sha256(arg_str.encode()).hexdigest()
            file_path = os.path.join(tempfile.gettempdir(), f"{func.__name__}_cache_{hash_key}.pkl")

            if os.path.exists(file_path):
                file_modified_time = os.path.getmtime(file_path)
                current_time = time.time()
                time_diff = current_time - file_modified_time

                if time_diff <= seconds_of_validity:
                    with open(file_path, "rb") as file:
                        cached_data = pickle.load(file)
                    return cached_data

            result = func(*args, **kwargs)
            with open(file_path, "wb") as file:
                pickle.dump(result, file)
            return result

        return wrapper

    return decorator


def interval_to_str(interval: timedelta) -> str:
    seconds = interval.seconds
    if seconds > 0:
        if seconds < 3600:
            return f"{seconds // 60}m"
        elif seconds < 3600 * 24:
            return f"{seconds // 60**2}h"
        elif seconds < 3600 * 24 * 30:
            return f"{seconds // 60 // 60 // 30}d"

    days = interval.days
    if days < 7:
        return f"{days}d"
    elif days < 30:
        return f"{days // 7}w"
    else:
        return f"{days // 30}M"


@cache
def first_kline_date(symbol: str, interval: str, spot: Spot = None) -> datetime:
    spot = spot or Spot()
    response = spot.klines(symbol=symbol, interval=interval, startTime=0, limit=1)
    open_time = response[0][0] / 1000.0
    return datetime.fromtimestamp(open_time)


def user_cache_dir(appname=None):
    """
    Return the user-specific cache directory path according to XDG Base Directory Specification.

    Parameters:
        appname (str): Name of the application. If None, the default cache directory will be returned.

    Returns:
        str: Path to the user-specific cache directory.
    """
    cache_home = os.environ.get("XDG_CACHE_HOME", os.path.expanduser("~/.cache"))

    return os.path.join(cache_home, appname) if appname else cache_home


@filecache(24 * 60 * 60)
def coingecko_markets():
    params = {"vs_currency": "usd", "order": "market_cap_desc", "per_page": "100", "page": "1", "sparkline": "false"}
    return requests.get("https://api.coingecko.com/api/v3/coins/markets", params=params).json()
