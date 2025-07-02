from functools import cache
import pandas as pd
import numpy as np
from collections import Counter

from upbot.kline import Kline


class Insight:
    def __init__(self, klines: list[Kline]) -> None:
        self.klines = klines

    # Function to calculate Z-scores
    def _calculate_z_scores(self, series: pd.Series):
        mean = series.mean()
        std_dev = series.std()
        z_scores = (series - mean) / std_dev
        return z_scores

    def _aggregate_zscores_series(self, name: str, data: pd.Series, last: bool = False):
        data = self._calculate_z_scores(data)

        # Return aggregated data
        agg = {
            f"{name}_zscore_avg": data.mean(),
            f"{name}_zscore_max": data.max(),
            f"{name}_zscore_ema": data.ewm(span=5).mean().iloc[-1],
        }

        if last:
            agg[f"{name}_zscore_last"] = data.iloc[-1]

        return agg

    def _aggregate_zscores_df(self, df: pd.DataFrame, column: str, **kwargs):
        return self._aggregate_zscores_series(column, df[column], **kwargs)

    def _aggregate_column_series(
        self,
        name: str,
        series: pd.Series,
        mean: bool = False,
        max: bool = False,
        std: bool = False,
        ema: bool = False,
        last: bool = False,
        total: bool = False,
    ):
        agg = {}

        if mean:
            agg[f"{name}_mean"] = series.mean()

        if max:
            agg[f"{name}_max"] = series.max()

        if std:
            agg[f"{name}_std"] = series.std()

        if ema:
            agg[f"{name}_ema"] = series.ewm(span=5).mean().iloc[-1]

        if last:
            agg[f"{name}_last"] = series.iloc[-1]

        if total:
            agg[f"{name}_total"] = series.sum()

        return agg

    def _aggregate_column_df(self, df: pd.DataFrame, column: str, **kwargs):
        return self._aggregate_column_series(column, df[column], column, **kwargs)

    def _calculate_sma(self, prices, window):
        return prices.rolling(window=window).mean()

    def _calculate_ema(self, prices, span):
        return prices.ewm(span=span, adjust=False).mean()

    def _calculate_rsi(self, prices, window=14):
        delta = prices.diff()  # Calculate the change in price
        gain = (delta.where(delta > 0, 0)).rolling(window=window).mean()  # Average gain
        loss = (
            (-delta.where(delta < 0, 0)).rolling(window=window).mean()
        )  # Average loss

        rs = gain / loss  # Relative Strength
        rsi = 100 - (100 / (1 + rs))  # RSI formula
        return rsi

    def _calculate_macd(self, prices):
        short_ema = self._calculate_ema(prices, span=12)  # Shorter period EMA
        long_ema = self._calculate_ema(prices, span=26)  # Longer period EMA
        macd = short_ema - long_ema  # MACD line
        signal_line = self._calculate_ema(macd, span=9)  # Signal line
        return macd, signal_line


    def _calculate_sharpe_ratio_and_beta(self, closes: pd.Series, market_returns: pd.Series):
        returns = closes.pct_change().dropna()  # Asset returns, drop NaN
        market_returns = market_returns.dropna()  # Market returns, drop NaN

        # Align returns series
        aligned_returns = returns.loc[returns.index.intersection(market_returns.index)]
        aligned_market_returns = market_returns.loc[market_returns.index.intersection(returns.index)]

        if len(aligned_returns) == 0 or len(aligned_market_returns) == 0:
            return np.nan, np.nan  # Handle the case where there are no valid data points

        # Sharpe Ratio Calculation
        risk_free_rate = 0.01  # Example risk-free rate
        average_return = aligned_returns.mean()
        std_dev_returns = aligned_returns.std()

        sharpe_ratio = (average_return - risk_free_rate) / std_dev_returns if std_dev_returns > 0 else np.nan

        # Beta Calculation
        covariance = np.cov(aligned_returns, aligned_market_returns)[0][1]  # Covariance
        market_variance = aligned_market_returns.var()  # Market variance

        beta = covariance / market_variance if market_variance > 0 else np.nan

        return sharpe_ratio, beta

    def _filter_klines(self) -> list[Kline]:
        # Step 1: Calculate the length of each kline
        kline_lengths = [len(kline.closes) for kline in self.klines]

        # Step 2: Determine the most common length (mode)
        most_common_length = Counter(kline_lengths).most_common(1)[0][0]

        # Step 3: Filter klines that have the most common length
        filtered_klines = [kline for kline in self.klines if len(kline.closes) == most_common_length]

        # Optional: Print or return filtered klines
        return filtered_klines

    @cache
    def get(self) -> pd.DataFrame:
        klines = self._filter_klines()

        kline = klines[0]
        print(f"Market analysis from {kline[0].open_time} to {kline[-1].open_time} interval ({kline.interval_str})")

        insight_data = []

        # Combine all closing prices into a single market DataFrame
        market_df = pd.DataFrame()

        for kline in klines:
            market_df[kline.symbol] = kline.closes

        # Step 1: Calculate daily percentage changes for each cryptocurrency
        pct_change_df = market_df.pct_change(fill_method=None).dropna()

        # Step 2: Calculate the average of the percentage changes
        market_returns = pct_change_df.mean(axis=1).dropna()  # Drop NaN values after mean calculation

        for kline in klines:
            # Calculate daily price change and volume change
            price_change = kline.closes.pct_change().dropna()
            volume_change = kline.volumes.pct_change().dropna()

            if kline.symbol == "LINKUSDT":
                kline.plot()

            data = {
                "symbol": kline.symbol,
                "open": kline.opens.iloc[0],
                "close": kline.closes.iloc[-1],
                "max_high": kline.highs.max(),
                "min_low": kline.lows.min(),
                "price_change_pct": (kline.closes.iloc[-1] - kline.opens.iloc[0]) / kline.opens.iloc[0] * 100,
                "daily_range": kline.highs.max() - kline.lows.min(),
                "volume_price_corr": price_change.corr(volume_change),
            }

            sma_7 = self._calculate_sma(kline.closes, window=7)
            data |= self._aggregate_column_series("sma_7", sma_7, last=True)

            sma_200 = self._calculate_sma(kline.closes, window=200)
            data |= self._aggregate_column_series("sma_200", sma_200, last=True)

            ema_30 = self._calculate_ema(kline.closes, span=30)
            data |= self._aggregate_column_series("ema_30", ema_30, last=True)

            ema_100 = self._calculate_ema(kline.closes, span=100)
            data |= self._aggregate_column_series("ema_100", ema_100, last=True)

            rsi = self._calculate_rsi(kline.closes)
            data |= self._aggregate_column_series("rsi", rsi, last=True)

            macd, signal = self._calculate_macd(kline.closes)
            data |= self._aggregate_column_series("macd", macd, last=True, max=True)
            data |= self._aggregate_column_series("macd_signal", signal, last=True)

            data |= self._aggregate_zscores_df(kline.df, "close")
            data |= self._aggregate_zscores_df(kline.df, "volume")
            data |= self._aggregate_zscores_series("price_change_pct", (kline.closes - kline.opens) / kline.opens * 100)
            data |= self._aggregate_zscores_series("daily_range", kline.highs - kline.lows)

            sharpe_ratio, beta = self._calculate_sharpe_ratio_and_beta(kline.closes, market_returns)
            data['sharpe_ratio'] = sharpe_ratio
            data['beta'] = beta

            insight_data.append(data)

        df = pd.DataFrame(insight_data)
        df = df.sort_values(by="symbol", ascending=True).reset_index(drop=True)
        return df