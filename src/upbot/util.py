from functools import cache
import hashlib
import os
import pickle
import time
import tempfile
import requests
import pandas as pd
from collections.abc import Iterable, Iterator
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
def coingecko_markets_by_marketcap() -> list[str]:
    params = {"vs_currency": "usd", "order": "market_cap_desc", "per_page": "100", "page": "1", "sparkline": "false"}
    return requests.get("https://api.coingecko.com/api/v3/coins/markets", params=params).json()


@filecache(24 * 60 * 60)
def cmc_get_by_category(category_id: str, api_key: str = None) -> list[str]:
    api_key = os.environ.get('CMC_API_KEY', api_key)
    if not api_key:
        raise ValueError("Error: CMC_API_KEY environment variable not set.")

    base_url = 'https://pro-api.coinmarketcap.com/v1/cryptocurrency/'
    headers = {
        'Accepts': 'application/json',
        'X-CMC_PRO_API_KEY': api_key,
    }
    session = requests.Session()
    session.headers.update(headers)

    try:
        category_url = base_url + 'category'
        parameters = {
            'id': category_id,
            # 'limit': 100 # Set a high limit to get all coins in the category
        }
        response = session.get(category_url, params=parameters)
        response.raise_for_status()
        data = response.json()

        coins = data['data']['coins']

        # Step 3: Extract the symbols from the list of coins
        symbols = [coin['symbol'] for coin in coins]
        return symbols
    except requests.exceptions.RequestException as e:
        print(f"Error fetching coins for category ID {category_id}: {e}")
        return []

def cmc_stablecoins() -> list[str]:
    """
    Fetches the list of all fiat-backed stablecoin symbols from CoinMarketCap.

    This function first finds the category ID for "Fiat-backed Stablecoin" and then
    uses that ID to retrieve all cryptocurrencies in that category, returning a list
    of their symbols.

    The CoinMarketCap API key must be available in the environment variable
    'CMC_API_KEY'.

    Returns:
        list: A list of strings, where each string is a stablecoin symbol (e.g., ['USDT', 'USDC']).
              Returns an empty list if the API key is not found or an error occurs.

    Raises:
        ValueError: If the API key environment variable is not set.
        ConnectionError: If there is a network problem.
        Exception: For other API-related errors (e.g., invalid key, bad request).
    """

    # curl -H "X-CMC_PRO_API_KEY: $CMC_API_KEY" -H "Accept: application/json" \
    # -G "https://pro-api.coinmarketcap.com/v1/cryptocurrency/categories" \
    # | jq '.data[] | select(.name == "Fiat Stablecoin")'
    stablecoin_category_id = "6634dccba7b6f0637eec196a"
    return cmc_get_by_category(stablecoin_category_id)

def cmc_rehypothecated() -> list[str]:
    """
    Fetches the list of rehypothecated assets (Wrapped, Staked, and Restaked) from CoinMarketCap.

    This function retrieves the symbols of rehypothecated assets by querying the
    "Rehypothecated Assets" category on CoinMarketCap.

    The CoinMarketCap API key must be available in the environment variable
    'CMC_API_KEY'.

    Returns:
        list: A list of strings, where each string is a rehypothecated asset symbol.
              Returns an empty list if the API key is not found or an error occurs.

    Raises:
        ValueError: If the API key environment variable is not set.
        ConnectionError: If there is a network problem.
        Exception: For other API-related errors (e.g., invalid key, bad request).
    """
    rehypothecated_category_id = "663dd07040575e0870396c23"
    return cmc_get_by_category(rehypothecated_category_id)

def timedelta_to_pandas_freq(delta: timedelta) -> str:
    """
    Converts a timedelta object to a pandas-compatible frequency string.
    
    This is necessary because pandas resample() uses specific frequency
    aliases (like 'T' for minutes) that differ from common short-forms.

    Args:
        delta: The timedelta to convert.

    Returns:
        A string suitable for use in pandas.DataFrame.resample().

    Raises:
        ValueError: If the timedelta does not correspond to a simple,
                    supported frequency (e.g., a mix of days and seconds).
    """
    total_seconds = delta.total_seconds()

    if total_seconds == 0:
        raise ValueError("Timedelta cannot be zero")

    # Check for common, simple units first
    if total_seconds % (60 * 60 * 24) == 0: # Days
        days = int(total_seconds / (60 * 60 * 24))
        return f"{days}D"
    if total_seconds % (60 * 60) == 0: # Hours
        hours = int(total_seconds / (60 * 60))
        return f"{hours}H"
    if total_seconds % 60 == 0: # Minutes
        minutes = int(total_seconds / 60)
        return f"{minutes}T" # 'T' is the alias for minutes
    if total_seconds < 60 and 60 % total_seconds == 0: # Seconds
        return f"{int(total_seconds)}S"

    # For more complex or monthly/yearly frequencies, pandas can often infer
    # from the timedelta object directly, but it's less common for klines.
    # If the simple checks fail, try the direct conversion.
    try:
        # This works for standard frequencies like weeks ('W')
        freq = pd.tseries.frequencies.to_offset(delta).freqstr
        if freq:
            return freq
    except ValueError:
        pass # Fall through to the error

    raise ValueError(f"Could not convert complex timedelta '{delta}' to a simple pandas frequency string.")

class SizedIterable(Iterable):
    """
    A wrapper for an iterable that provides a __len__ method.
    This allows iterators/generators to be used with progress bars
    like tqdm without first converting them to a list.
    """
    def __init__(self, iterable: Iterable, length: int):
        self._iterable = iterable
        self._length = length

    def __iter__(self) -> Iterator:
        """Returns an iterator for the wrapped iterable."""
        return iter(self._iterable)

    def __len__(self) -> int:
        """Returns the pre-defined length."""
        return self._length