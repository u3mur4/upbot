import functools
from typing import Dict

import numpy as np
import pandas as pd


class PriceResidence:
    """
    Analyzes the price distribution over time within specified intervals.
    """

    def __init__(self, df: pd.DataFrame):
        """
        Initializes the PriceResidence analysis with a fine-grained historical DataFrame.

        Args:
            df: A pandas DataFrame with a DatetimeIndex, containing historical market data.
        """
        self.df = df

    @functools.lru_cache(maxsize=None)
    def calculate(self, target_interval: str, num_buckets: int = 100) -> Dict[pd.Timestamp, pd.DataFrame]:
        """
        Calculates the price residence profile for each time interval in the DataFrame.

        Vectorized using a difference-array (prefix-sum) trick to count
        how many bars cover each bucket without any Python loops.

        Args:
            target_interval: e.g. '4h', '1D'
            num_buckets:      number of price buckets per interval

        Returns:
            dict: interval start → DataFrame with
                  ['price_bucket','bucket_height','time_spent_ratio']
        """
        results: Dict[pd.Timestamp, pd.DataFrame] = {}
        grouper = self.df.groupby(pd.Grouper(freq=target_interval))

        for name, group in grouper:
            if group.empty:
                continue

            high = group["high"].max()
            low = group["low"].min()
            if high == low:
                continue

            # bucket geometry
            bucket_height = (high - low) / num_buckets
            price_levels = low + np.arange(num_buckets) * bucket_height

            # vectorized start/end bucket indices for each bar
            lows = group["low"].to_numpy()
            highs = group["high"].to_numpy()

            # compute raw indices
            start_idx = np.floor((lows - low) / bucket_height).astype(int)
            end_idx = np.floor((highs - low) / bucket_height).astype(int)

            # clamp into [0, num_buckets-1]
            np.clip(start_idx, 0, num_buckets - 1, out=start_idx)
            np.clip(end_idx, 0, num_buckets - 1, out=end_idx)

            # build difference array of length num_buckets+1
            diff = np.zeros(num_buckets + 1, dtype=np.int32)
            # +1 at each start, -1 just after each end
            np.add.at(diff, start_idx, 1)
            np.add.at(diff, end_idx + 1, -1)

            # prefix-sum → counts per bucket
            counts = np.cumsum(diff, dtype=np.int32)[:num_buckets]

            total = counts.sum()
            if total == 0:
                continue

            profile_df = pd.DataFrame(
                {
                    "price_bucket": price_levels,
                    "bucket_height": bucket_height,
                    "time_spent_ratio": counts / total,
                }
            )
            results[name] = profile_df

        return results
