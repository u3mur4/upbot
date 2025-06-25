from __future__ import annotations
from datetime import timedelta, datetime


class Bar:
    def __init__(self, kline, index: int) -> None:
        self.kline = kline
        self.df = self.kline.df
        self.index = index
        self._iter = 0

    @property
    def open_time(self) -> datetime:
        return self.df.index[self.index]

    @property
    def open(self) -> float:
        return self.df.iat[self.index, self.df.columns.get_loc("open")]

    @open.setter
    def open(self, open: float):
        self.df.iat[self.index, self.df.columns.get_loc("open")] = open

    @property
    def high(self) -> float:
        return self.df.iat[self.index, self.df.columns.get_loc("high")]

    @high.setter
    def high(self, high: float):
        self.df.iat[self.index, self.df.columns.get_loc("high")] = high

    @property
    def low(self) -> float:
        return self.df.iat[self.index, self.df.columns.get_loc("low")]

    @low.setter
    def low(self, low: float):
        self.df.iat[self.index, self.df.columns.get_loc("low")] = low

    @property
    def close(self) -> float:
        # return self.df.at[(self.df.index[self.index], "close")]
        return self.df.values[self.index, self.df.columns.get_loc("close")]

    @close.setter
    def close(self, close: float):
        # self.df.iat[self.index, self.df.columns.get_loc("close")] = close
        self.df.values[self.index, self.df.columns.get_loc("close")] = close

    @property
    def volume(self) -> float:
        return self.df.iat[self.index, self.df.columns.get_loc("volume")]

    @volume.setter
    def volume(self, volume: float):
        self.df.iat[self.index, self.df.columns.get_loc("volume")] = volume

    def percent(self) -> float:
        return (self.close / self.open - 1) * 100

    def up(self) -> bool:
        return self.open >= self.close

    def down(self) -> bool:
        return not self.up()

    def valid(self) -> bool:
        return self.index >= 0 and self.index < len(self.df)
    
    def __iter__(self) -> Bar:
        self._iter = 0
        return self

    def __next__(self) -> Bar:
        if self.index + self._iter < len(self.kline):
            bar = Bar(self.kline, self.index + self._iter)
            self._iter += 1
            return bar
        raise StopIteration

    def __int__(self):
        return self.index

    def __add__(self, other: timedelta):
        index = self.kline.find_closest_int_index(self.open_time + other)
        return Bar(self.kline, index)

    def __sub__(self, other: timedelta):
        index = self.kline.find_closest_int_index(self.open_time - other)
        return Bar(self.kline, index)

    def __str__(self) -> str:
        return f"I: {self.index:<6}, T: {self.open_time.isoformat()}, O: {self.open:<9f}, H: {self.high:<9f}, L: {self.low:<9f}, C: {self.close:<9f}, V: {self.volume:f}"

