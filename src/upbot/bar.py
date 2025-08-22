from __future__ import annotations
import pandas as pd

class Bar:
    def __init__(self, kline, timestamp: pd.Timestamp):
        self.kline = kline
        self.timestamp = timestamp

    @property
    def open_time(self) -> pd.Timestamp:
        return self.timestamp

    @property
    def open(self):
        return self.kline.df.at[self.timestamp, "open"]

    @open.setter
    def open(self, value):
        self.kline.df.at[self.timestamp, "open"] = value

    @property
    def high(self):
        return self.kline.df.at[self.timestamp, "high"]

    @high.setter
    def high(self, value):
        self.kline.df.at[self.timestamp, "high"] = value

    @property
    def low(self):
        return self.kline.df.at[self.timestamp, "low"]

    @low.setter
    def low(self, value):
        self.kline.df.at[self.timestamp, "low"] = value

    @property
    def close(self):
        return self.kline.df.at[self.timestamp, "close"]

    @close.setter
    def close(self, value):
        self.kline.df.at[self.timestamp, "close"] = value

    @property
    def volume(self):
        return self.kline.df.at[self.timestamp, "volume"] if "volume" in self.kline.df.columns else None

    @volume.setter
    def volume(self, value):
        self.kline.df.at[self.timestamp, "volume"] = value

    @property
    def up(self):
        return self.close > self.open

    @property
    def down(self):
        return self.close < self.open

    @property
    def percent(self):
        return ((self.close - self.open) / self.open) * 100 if self.open != 0 else 0

    @property
    def range(self):
        return self.high - self.low

    # def __add__(self, other: timedelta):
    #     index = self.kline.find_closest_int_index(self.open_time + other)
    #     return Bar(self.kline, index)

    # def __sub__(self, other: timedelta):
    #     index = self.kline.find_closest_int_index(self.open_time - other)
    #     return Bar(self.kline, index)

    def __str__(self) -> str:
        return f"T: {self.open_time.isoformat()}, O: {self.open:<9f}, H: {self.high:<9f}, L: {self.low:<9f}, C: {self.close:<9f}, V: {self.volume:f}"
