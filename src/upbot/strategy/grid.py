import pandas as pd
from backtesting import Backtest, Strategy
import numpy as np

from upbot.kline import Kline
from upbot.strategy.util import kline_to_bt_columns

class SimpleGridStrategy(Strategy):
    """
    A simple grid trading strategy that operates continuously.
    - Buys when the price is a certain percentage away from any open trade.
    - Each trade has its own individual take-profit target.
    """
    # These can be changed when you run the backtest or during optimization.
    take_profit_pct = 0.015
    grid_spacing_pct = 0.015
    order_size_usd = 1250.0

    @staticmethod
    def get_df(kline: Kline) -> pd.DataFrame:
        """
        Convert the Kline object to a DataFrame with the required columns.
        The backtesting library expects columns: Open, High, Low, Close, Volume.
        """
        df = kline_to_bt_columns(kline.df)
        return df


    def init(self):
        """
        This method is called once at the start of the backtest.
        Used for initializing any variables or indicators.
        For this simple strategy, we don't need to initialize anything.
        """
        pass

    def next(self):
        """
        This method is called for each candle in the data history.
        This is where the main trading logic lives.
        """
        price = self.data.Close[-1]

        # 1. Check if we have enough equity for a new trade.
        if self.equity < self.order_size_usd:
            return

        # 2. Determine if we are allowed to place a new buy order.
        can_buy = False
        if not self.trades:
            can_buy = True
        else:
            is_far_from_others = all(
                abs(price - trade.entry_price) / trade.entry_price > self.grid_spacing_pct
                for trade in self.trades
            )
            if is_far_from_others:
                can_buy = True
        
        # 3. If conditions are met, place the buy order.
        if can_buy:
            # i. Define the Take Profit price level for this specific trade.
            tp_price = price * (1 + self.take_profit_pct)

            # ii. Calculate the size as a fraction of our equity.
            # This is how you place an order of a fixed dollar amount.
            size_as_fraction = self.order_size_usd / self.equity
            
            # Place the buy order with the take-profit attached.
            self.buy(size=size_as_fraction, tp=tp_price)

