from dataclasses import dataclass
from datetime import datetime, timedelta


@dataclass
class KlineMeta:
    symbol: str
    no_of_bars: int = 0
    avg_volume: float = 0.0
    first_open_time: datetime | None = None
    last_open_time: datetime | None = None
    last_price: float = 0.0

    def filter_func(self, min_bars: int = None, min_price: float = None, min_volume: float = None) -> bool:
        if min_bars is not None and self.no_of_bars < min_bars:
            return True

        if min_price is not None and self.last_price < min_price:
            return True

        if min_volume is not None and self.avg_volume < min_volume:
            return True

        return False

    def update(self, kline):
        if kline.empty:
            return

        startbar = kline[kline[-1].open_time - timedelta(days=7)]
        weekly_range = kline[startbar.open_time :]
        sum_volume = (weekly_range.closes * weekly_range.volumes).sum()

        timediff = kline[-1].open_time - startbar.open_time
        days = timediff.days or 1

        self.no_of_bars = len(kline)
        self.avg_volume = float(sum_volume / days)
        self.first_open_time = kline[0].open_time
        self.last_open_time = kline[-1].open_time
        self.last_price = kline[-1].close
