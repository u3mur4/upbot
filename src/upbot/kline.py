import json
import pandas as pd
from typing import Union, Sequence
from binance.websocket.spot.websocket_stream import (
    SpotWebsocketStreamClient as WebsocketClient,
)
from datetime import timedelta, datetime, timezone
from upbot.bar import Bar
from upbot.util import interval_to_str, timedelta_to_pandas_freq
from upbot.plot import Plotter
from upbot.log import get_logger
import dateparser
from pandas.api.types import is_datetime64_any_dtype


class Kline:
    COLUMNS = ["open", "high", "low", "close", "volume"]
    BASE_INTERVAL = timedelta(minutes=5)

    def __init__(self, symbol: str, df: pd.DataFrame):
        if not df.index.empty and not is_datetime64_any_dtype(df.index):
            raise TypeError("Kline DataFrame index must be a DatetimeIndex.")

        # Enforce UTC-aware DatetimeIndex
        if not df.index.empty and df.index.tzinfo is None:
            self.df = df.copy()
            self.df.index = self.df.index.tz_localize("UTC")
        elif not df.index.empty and str(df.index.tzinfo) != "UTC":
            self.df = df.tz_convert("UTC")
        else:
            self.df = df

        self.symbol = symbol.upper()
        # The cached interval starts as None. It will be computed later.
        self._interval: timedelta | None = None
        self.log = get_logger("Kline").bind(symbol=symbol, interval=self.interval_str)

    @classmethod
    def from_df(cls, symbol: str, df: pd.DataFrame) -> "Kline":
        """The primary, explicit constructor from a DataFrame."""
        return cls(symbol, df)

    @classmethod
    def empty(cls, symbol: str) -> "Kline":
        """Creates a new, empty Kline object with the correct structure."""
        df = pd.DataFrame(columns=cls.COLUMNS)
        df.index = pd.to_datetime(df.index, utc=True)
        df.index.name = "open_time"
        return cls(symbol, df)

    @property
    def open_times(self) -> pd.DatetimeIndex:
        return self.df.index

    @property
    def opens(self) -> pd.Series:
        return self.df.open

    @property
    def highs(self) -> pd.Series:
        return self.df.high

    @property
    def lows(self) -> pd.Series:
        return self.df.low

    @property
    def closes(self) -> pd.Series:
        return self.df.close

    @property
    def volumes(self) -> pd.Series:
        return self.df.volume

    @property
    def interval_str(self) -> str:
        return interval_to_str(self.interval)

    @property
    def interval(self) -> timedelta:
        # If the interval is not cached, compute and store it.
        if self._interval is None:
            if self.df.empty:
                # For an empty df, we don't cache the result permanently,
                # as it might be populated later. We just return the base.
                return self.BASE_INTERVAL

            # This is the expensive calculation.
            diffs = self.df.index.to_series().diff().dropna()

            if diffs.empty:
                # If there's only one row, we can't know the interval.
                # Return the base as a sensible default.
                calculated_interval = self.BASE_INTERVAL
            else:
                calculated_interval = diffs.mode()[0]

            # Cache the calculated interval.
            self._interval = calculated_interval

        return self._interval

    def __bool__(self) -> bool:
        """Determines the truthiness of the Kline object."""
        return not self.df.empty

    def copy(self) -> "Kline":
        return Kline(self.symbol, self.df.copy())

    def to_satoshi(self) -> "Kline":
        df = self.df.copy()
        df[["open", "high", "low", "close"]] *= 100_000_000
        return self.from_df(self.symbol, df)

    def resample(self, interval: timedelta | str) -> "Kline":
        if self.interval == interval or len(self) == 0:
            return self.copy()

        logic = {
            "open": "first",
            "high": "max",
            "low": "min",
            "close": "last",
            "volume": "sum",
        }
        if isinstance(interval, timedelta):
            # Convert interval to pandas frequency string
            interval = timedelta_to_pandas_freq(interval)

        df = self.df.resample(interval).apply(logic).dropna()
        return self.from_df(self.symbol, df)

    def update_bars(
        self,
        open_time: Union[datetime, str, Sequence],
        open_price: Union[float, Sequence, None] = None,
        high_price: Union[float, Sequence, None] = None,
        low_price: Union[float, Sequence, None] = None,
        close_price: Union[float, Sequence, None] = None,
        volume: Union[float, Sequence, None] = None,
    ):
        # Normalize single values to lists
        def normalize(x):
            if x is None:
                return None
            return [x] if not isinstance(x, (list, tuple, pd.Series)) else list(x)

        open_time = pd.to_datetime(open_time, utc=True)
        open_time = [open_time] if isinstance(open_time, pd.Timestamp) else list(open_time)

        # Normalize all values
        open_price = normalize(open_price)
        high_price = normalize(high_price)
        low_price = normalize(low_price)
        close_price = normalize(close_price)
        volume = normalize(volume)

        # Validate input lengths
        n = len(open_time)
        for name, val in [("open", open_price), ("high", high_price), ("low", low_price), ("close", close_price), ("volume", volume)]:
            if val is not None and len(val) != n:
                raise ValueError(f"{name}_price has length {len(val)} but expected {n}")

        # Validate time continuity if multiple
        if len(open_time) > 1:
            expected_times = pd.date_range(start=open_time[0], periods=n, freq=self.interval)
            if not all(expected_times == open_time):
                raise ValueError("open_time values must be continuous and match self.interval")

        # Construct a new DataFrame
        new_data = {
            "open": open_price,
            "high": high_price,
            "low": low_price,
            "close": close_price,
            "volume": volume,
        }
        new_df = pd.DataFrame(new_data, index=open_time)
        new_df = new_df.dropna(axis=1, how="all")  # Remove columns with only None
        new_df.index.name = self.df.index.name

        # Update existing, insert new
        existing = self.df.index.intersection(new_df.index)
        new = new_df.index.difference(self.df.index)

        if not existing.empty:
            self.df.update(new_df.loc[existing])
        if not new.empty:
            self.df = pd.concat([self.df, new_df.loc[new]])
            self.df = self.df.sort_index()

        # Invalidate the cached interval because the
        # underlying data has changed. The next time .interval is accessed,
        # it will be re-calculated from the new DataFrame.
        self._interval = None

    def plot(self):
        plotter = Plotter()
        plotter.candlestick(self.df)
        plotter.show()

    def __len__(self) -> int:
        return len(self.df)

    def _to_resolved_ts(self, val, index: pd.DatetimeIndex):
        # fast, non-string paths
        if val is None:
            return None
        elif isinstance(val, int):
            return index[val]
        elif isinstance(val, (datetime, pd.Timestamp)):
            # Ensure the input datetime is timezone-aware for correct comparison
            if val.tzinfo is None:
                val = val.replace(tzinfo=timezone.utc)
            pos = index.get_indexer([val], method="nearest")[0]
            return index[pos]

        elif isinstance(val, str):
            val = val.strip()

            # Your custom logic for relative offsets is good and fast.
            # We can keep it or let dateparser handle it. Let's let dateparser do it
            # to demonstrate its power, but know that your original logic is fine.

            # Define settings for dateparser for consistency and accuracy
            # This is CRITICAL for financial data.
            parser_settings = {
                "TIMEZONE": "UTC",
                "RETURN_AS_TIMEZONE_AWARE": True,
                "PREFER_DATES_FROM": "past",  # "Friday" means last Friday, not next
            }

            # The 'relative-time' logic for dateparser needs a base time.
            # For strings like "2 weeks ago", the base is now.
            # For strings like "2023-01-10", it's not needed.
            if not self.df.empty:
                parser_settings["RELATIVE_BASE"] = self.df.index[-1]

            parsed_date = dateparser.parse(val, settings=parser_settings)

            if parsed_date is None:
                raise ValueError(f"Could not parse date string: '{val}'")

            # Now that we have a definite datetime, find its position
            pos = index.get_indexer([parsed_date], method="nearest")[0]
            return index[pos]

        else:
            raise TypeError(f"Unsupported index type: {type(val)}")

    def __getitem__(self, index: int | str | datetime | slice) -> Union["Bar", "Kline"]:
        # TODO if empty return empty

        if isinstance(index, slice):
            start = self._to_resolved_ts(index.start, self.df.index)
            stop_raw = index.stop

            # It handles "kline[start_date : '1w']"
            if isinstance(stop_raw, str) and not stop_raw.startswith("-") and any(u in stop_raw for u in ["min", "h", "d", "w"]):
                delta = pd.to_timedelta(stop_raw)
                stop = start + delta
            else:
                # For all other cases use smart resolver
                stop = self._to_resolved_ts(stop_raw, self.df.index)

            df_slice = self.df.loc[start:stop]
            return self.from_df(self.symbol, df_slice)
        elif isinstance(index, (int, str, datetime, pd.Timestamp)):
            # This path handles single-item lookups like kline[0] or kline["yesterday"]
            ts = self._to_resolved_ts(index, self.df.index)
            return Bar(self, ts)
        else:
            raise TypeError(f"Unsupported index type: {type(index)}")

    def __iter__(self):
        for ts in self.df.index:
            yield Bar(self, ts)


class LiveKline(Kline):
    def __init__(self, *arg, **kwargs) -> None:
        """
        Initializes the LiveKline object.

        Note: This only sets up the object. Call start() to begin receiving live data.
        """
        super().__init__(*arg, **kwargs)

        # Setup the websocket client but do not start it yet.
        self.ws_client = WebsocketClient(on_message=self.__kline_updater)

        # Setup for user-defined callbacks
        self.on_update = None
        self.on_new_bar = None

        self.log.info("LiveKline initialized. Call start() to connect.")

    def start(self):
        """Connects to the websocket and starts receiving live kline data."""
        if not self.ws_client.is_running():
            self.log.info("Starting websocket client...")
            self.ws_client.kline(self.symbol, self.interval_str)
        else:
            self.log.warning("Websocket client is already running.")

    def stop(self):
        """Stops the websocket connection."""
        if self.ws_client.is_running():
            self.log.info("Stopping websocket client...")
            self.ws_client.stop()
        else:
            self.log.warning("Websocket client is not running.")

    def __kline_updater(self, _, msg):
        try:
            msg_data = json.loads(msg)
            kline_data = msg_data.get("k")

            if kline_data is None:
                return  # Not a kline message, ignore.

            prev_len = len(self)
            self.update_bars(
                open_time=datetime.fromtimestamp(kline_data["t"] / 1000, timezone.utc),
                open_price=float(kline_data["o"]),
                high_price=float(kline_data["h"]),
                low_price=float(kline_data["l"]),
                close_price=float(kline_data["c"]),
                volume=float(kline_data["v"]),
            )

            # --- Robust Callback Execution ---
            # Call on_update for every message
            if self.on_update:
                try:
                    self.on_update(self)
                except Exception as e:
                    self.log.error("Error in on_update callback", exc_info=e)

            # Call on_new_bar only when a bar is finalized and a new one starts
            if self.on_new_bar and len(self) != prev_len:
                try:
                    self.log.info("New bar detected", time=self.df.index[-1])
                    self.on_new_bar(self)
                except Exception as e:
                    self.log.error("Error in on_new_bar callback", exc_info=e)

        except (json.JSONDecodeError, KeyError) as e:
            self.log.error("Failed to parse kline message", msg=msg, exc_info=e)
        except Exception as e:
            self.log.error("An unexpected error occurred in kline_updater", exc_info=e)
