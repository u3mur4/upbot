from functools import cache
import pandas as pd
from scipy import stats

from upbot.kline import Kline


class Wick:
    def __init__(self, klines: list[Kline]) -> None:
        self.klines = klines

    def _aggregate_zscores(self, zscore_lows, zscore_highs):
        # Mean (average z-score)
        zscore_lows_avg = zscore_lows.mean()
        zscore_highs_avg = zscore_highs.mean()

        # Max deviation (extreme move)
        zscore_lows_max = zscore_lows.max()
        zscore_highs_max = zscore_highs.max()

        # Volatility (standard deviation)
        zscore_lows_std = zscore_lows.std()
        zscore_highs_std = zscore_highs.std()

        # Exponential moving average (short-term trend)
        ema_lows = zscore_lows.ewm(span=5).mean().iloc[-1]
        ema_highs = zscore_highs.ewm(span=5).mean().iloc[-1]

        # Return aggregated data
        return {
            "low_zscore_avg": zscore_lows_avg,
            "high_zscore_avg": zscore_highs_avg,
            "low_zscore_max": zscore_lows_max,
            "high_zscore_max": zscore_highs_max,
            "low_zscore_std": zscore_lows_std,
            "high_zscore_std": zscore_highs_std,
            "low_zscore_ema": ema_lows,
            "high_zscore_ema": ema_highs,
        }

    @cache
    def get(self) -> pd.DataFrame:
        wicks_data = []
        for kline in self.klines:
            opens_closes = pd.DataFrame({"opens": kline.opens, "closes": kline.closes})
            body_top = opens_closes.max(axis=1)
            body_bottom = opens_closes.min(axis=1)

            low_wicks_percentage = ((body_bottom - kline.lows) / body_bottom) * 100
            high_wicks_percentage = ((kline.highs - body_top) / body_top) * 100

            # drop the last row (incomplete interval)
            zscore_lows = stats.zscore(low_wicks_percentage[:-1])
            zscore_highs = stats.zscore(high_wicks_percentage[:-1])

            zscore_data = self._aggregate_zscores(zscore_lows, zscore_highs)

            wicks_data.append(
                {
                    "symbol": kline.symbol,
                    "open": kline.opens.iloc[0],
                    "close": kline.closes.iloc[-1],
                    "max_high": kline.highs.max(),
                    "min_low": kline.lows.min(),
                }
                | zscore_data
            )

        df = pd.DataFrame(wicks_data)
        df = df.sort_values(by="symbol", ascending=True).reset_index(drop=True)
        return df

    def show_table(self):
        kline = self.klines[0]
        from_date = kline[0].open_time
        to_date = kline[-1].open_time
        interval = kline.interval_str
        print(f"High and low wick analysis from {from_date} to {to_date} interval ({interval})")
        df = self.get()
        print(df)
