import requests
from binance.spot import Spot

from upbot.util import filecache


@filecache()
def trading_symbols(quote_asset=None):
    spot = Spot()
    info = spot.exchange_info()

    symbols = info["symbols"]
    symbols = list(filter(lambda symbol: symbol["status"] == "TRADING", symbols))

    if quote_asset:
        symbols = list(filter(lambda symbol: symbol["quoteAsset"] == str(quote_asset).upper(), symbols))

    return [symbol["symbol"] for symbol in symbols]


@filecache()
def _coingecko_markets():
    params = {"vs_currency": "usd", "order": "market_cap_desc", "per_page": "100", "page": "1", "sparkline": "false"}
    return requests.get("https://api.coingecko.com/api/v3/coins/markets", params=params).json()


@filecache()
def _coingecko_stablecoins():
    params = {"vs_currency": "usd", "order": "market_cap_desc", "per_page": "100", "page": "1", "sparkline": "false", "category": "stablecoins"}
    return requests.get("https://api.coingecko.com/api/v3/coins/markets", params=params).json()


def top_markets(n: int = 10, quote=None, exclude=None, exclude_stable=True):
    stable_coin = []
    if exclude_stable:
        stable_coin = [data["symbol"].upper() for data in _coingecko_stablecoins()]
    result = []

    if quote:
        quote_markets = trading_symbols(quote_asset=quote)

    for market in _coingecko_markets():
        symbol = market["symbol"].upper()
        if exclude and symbol in exclude:
            continue
        if symbol in stable_coin:
            continue
        if quote:
            if symbol == quote:
                continue
            symbol = f"{symbol}BTC"
            if symbol not in quote_markets:
                continue

        result.append(symbol)

        if len(result) == n:
            break

    return result
