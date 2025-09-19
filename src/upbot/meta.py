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

    def filter_func(self, min_bars=200, min_price=500, min_volume=100) -> bool:
        if self.no_of_bars < min_bars:
            return True

        if self.last_price < min_price / 100_000_000:
            return True

        if self.avg_volume < min_volume:
            return True

        return False

    def update(self, kline):
        startbar = kline[-1] - timedelta(days=7)
        sum_volume = 0.0
        for bar in startbar:
            sum_volume += bar.close * bar.volume

        timediff = kline[-1].open_time - startbar.open_time
        days = timediff.days or 1

        self.no_of_bars = len(kline)
        self.avg_volume = sum_volume / days
        self.first_open_time = kline[0].open_time
        self.last_open_time = kline[-1].open_time
        self.last_price = kline[-1].close
