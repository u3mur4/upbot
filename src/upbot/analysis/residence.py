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
    def calculate(
        self, target_interval: str, num_buckets: int = 100 # Changed default to 100 for better resolution
    ) -> Dict[pd.Timestamp, pd.DataFrame]:
        """
        Calculates the price residence profile for each time interval in the DataFrame.

        Args:
            target_interval: The time frequency to group the data by (e.g., '4h', '1D').
            num_buckets: The number of price buckets to divide each interval into.

        Returns:
            A dictionary where keys are pandas Timestamps (the start of each interval)
            and values are DataFrames representing the price residence profile for that interval.
        """
        results = {}
        grouper = self.df.groupby(pd.Grouper(freq=target_interval))

        for name, group_df in grouper:
            if group_df.empty:
                continue

            high = group_df["high"].max()
            low = group_df["low"].min()

            if high == low:
                continue

            bucket_height = (high - low) / num_buckets
            price_levels = low + np.arange(num_buckets) * bucket_height
            counts = np.zeros(num_buckets, dtype=int)

            # --- START: MODIFIED SECTION ---
            # We now iterate over each row to get its low-high range, not just its close.
            for _, row in group_df.iterrows():
                # Find the bucket indices for the bar's low and high
                start_idx = int((row["low"] - low) / bucket_height)
                end_idx = int((row["high"] - low) / bucket_height)

                # Clamp indices to be within the valid range [0, num_buckets-1]
                start_idx = max(0, start_idx)
                end_idx = min(num_buckets - 1, end_idx)
                
                # Add one "vote" to every bucket this bar's range touched.
                # The +1 on end_idx is crucial for Python's slice notation to include the end bucket.
                counts[start_idx : end_idx + 1] += 1
            # --- END: MODIFIED SECTION ---

            total_count = counts.sum()
            if total_count == 0:
                continue

            time_spent_ratio = counts / total_count

            profile_df = pd.DataFrame(
                {
                    "price_bucket": price_levels,
                    "bucket_height": bucket_height,
                    "time_spent_ratio": time_spent_ratio,
                }
            )
            results[name] = profile_df

        return results