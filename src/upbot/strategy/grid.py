import pandas as pd
from backtesting import Strategy
from datetime import timedelta

from upbot.kline import Kline
from upbot.strategy.util import kline_to_bt_columns, create_ternary_signal, map_series_to_index
from upbot.indicator import mysignal

class SimpleGridStrategy(Strategy):
    """
    A simple grid trading strategy that operates continuously.
    - Buys when the price is a certain percentage away from any open trade.
    - Each trade has its own individual take-profit target.
    """
    # These can be changed when you run the backtest or during optimization.
    take_profit_pct = 0.025
    grid_spacing_pct = 0.015
    order_size_usd = 1500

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

class MultiLevelGridStrategy(Strategy):
    """
    An advanced grid strategy that uses multi-timeframe signals to adjust its risk.
    - Uses a "threat level" system to dynamically change parameters.
    - Disables buys completely on a daily sell signal until reset conditions are met.
    """
    
    # --- Parameters ---
    tp_pct_normal = 0.015
    grid_pct_normal = 0.015
    order_size_usd_normal = 1250.0

    order_size_factor_alert = 0.3  # For 4H signal
    grid_pct_alert = 0.04          # For 4H signal

    re_enable_drop_pct = 0.20      # Price-based reset
    risk_off_timeout_days = 90     # Time-based reset

    @staticmethod
    def get_df(kline: Kline) -> pd.DataFrame:
        """
        Convert the Kline object to a DataFrame with the required columns.
        The backtesting library expects columns: Open, High, Low, Close, Volume.
        """
        kline_4h = kline.resample("4h")
        buy_line_4h, buy_label_4h, sell_line_4, sell_label_4h = mysignal(kline_4h.highs, kline_4h.lows, kline_4h.closes)
        signal_4h = map_series_to_index(kline.open_times, create_ternary_signal(buy_label_4h, sell_label_4h))

        kline_daily = kline.resample("1D")
        buy_line_daily, buy_label_daily, sell_line_daily, sell_label_daily = mysignal(kline_daily.highs, kline_daily.lows, kline_daily.closes)
        signal_daily = map_series_to_index(kline.open_times, create_ternary_signal(buy_label_daily, sell_label_daily))

        # Create a DataFrame with the required columns
        df = kline_to_bt_columns(kline.df)
        df['signal_4h'] = signal_4h
        df['signal_daily'] = signal_daily
        return df

    def init(self):
        """Initialize state variables for the strategy's state machine."""
        # Threat Levels: 0=Normal, 1=Alert(4H), 2=Risk-Off(Daily)
        self.threat_level = 0
        self.price_at_risk_off = None
        self.risk_off_entry_bar = -1 # Use bar index for time-based reset
        
        self.signal_4h = self.I(lambda x: x, self.data.signal_4h.to_series(), name="Signal_4H")
        self.signal_daily = self.I(lambda x: x, self.data.signal_daily.to_series(), name="Signal_Daily")

    def next(self):
        """This method contains the core state machine and trading logic."""
        price = self.data.Close[-1]
        
        # --- A. STATE MACHINE: Determine current threat level ---
        # This logic is now hierarchical and clearer.
        
        # 1. Check for entry into the HIGHEST threat level (Risk-Off)
        if self.signal_daily[-1] == -1 and self.threat_level != 2:
            self.threat_level = 2
            self.price_at_risk_off = price
            self.risk_off_entry_bar = len(self.data) # Record bar number

        # 2. If in Risk-Off mode, check for exit conditions
        elif self.threat_level == 2:
            price_dropped = self.price_at_risk_off and price < self.price_at_risk_off * (1 - self.re_enable_drop_pct)
            buy_signal_appeared = self.signal_daily[-1] == 1
            timeout_reached = (len(self.data) - self.risk_off_entry_bar) > self.risk_off_timeout_days
            
            if price_dropped or buy_signal_appeared or timeout_reached:
                self.threat_level = 0  # Reset to normal
                self.price_at_risk_off = None
                self.risk_off_entry_bar = -1

        # 3. If NOT in Risk-Off, check for lower threat levels or normal state
        else:
            if self.signal_4h[-1] == -1:
                self.threat_level = 1  # Alert
            else:
                self.threat_level = 0  # Normal

        # --- B. DYNAMICALLY SET PARAMETERS BASED ON THREAT LEVEL ---
        can_buy = True
        take_profit_pct = self.tp_pct_normal
        
        if self.threat_level == 2: # Risk-Off
            can_buy = False
            grid_spacing_pct = float('inf')
            order_size_usd = 0
        elif self.threat_level == 1: # Alert (4H Signal)
            grid_spacing_pct = self.grid_pct_alert
            order_size_usd = self.order_size_usd_normal * self.order_size_factor_alert
        else: # Threat Level 0 (Normal)
            grid_spacing_pct = self.grid_pct_normal
            order_size_usd = self.order_size_usd_normal
            
        # --- C. NEW BUY LOGIC ---
        if can_buy:
            if self.equity < order_size_usd or order_size_usd == 0:
                return

            is_far_from_others = True
            if self.trades:
                is_far_from_others = all(
                    abs(price - trade.entry_price) / trade.entry_price > grid_spacing_pct
                    for trade in self.trades
                )
            
            if is_far_from_others:
                tp_price = price * (1 + take_profit_pct)
                size_as_fraction = order_size_usd / self.equity
                self.buy(size=size_as_fraction, tp=tp_price)


class RiskOnOffStrategy(Strategy):
    """
    A simplified "Risk-On/Risk-Off" grid strategy.
    - Operates normally until a daily sell signal is detected.
    - Disables all new buys when in "Risk-Off" mode.
    - Re-enables buys based on price drop, a buy signal, or a timeout.
    """
    
    # --- Parameters for Normal Operation ---
    tp_pct_normal = 0.025
    grid_pct_normal = 0.015
    order_size_usd_normal = 1500.0

    # --- Parameters for the Risk-Off Filter ---
    re_enable_drop_pct = 0.15      # Price-based reset condition
    risk_off_timeout_days = 60     # Time-based reset condition

    @staticmethod
    def get_df(kline) -> pd.DataFrame:
        kline_daily = kline.resample("1D")
        buy_line_daily, buy_label_daily, sell_line_daily, sell_label_daily = mysignal(kline_daily.highs, kline_daily.lows, kline_daily.closes)
        signal_daily = map_series_to_index(kline.open_times, create_ternary_signal(buy_label_daily, sell_label_daily))
        # signal_daily = map_series_to_index(kline.open_times, create_ternary_signal(buy_line_daily, sell_line_daily))

        # Create a DataFrame with the required columns
        df = kline_to_bt_columns(kline.df)
        df['signal_daily'] = signal_daily
        return df

    def init(self):
        """Initialize state variables for the simplified state machine."""
        # Threat Levels: 0=Normal (Risk-On), 1=Risk-Off(Daily)
        self.risk_off_mode = False
        self.price_at_risk_off = None
        self.risk_off_entry_bar = -1
        
        # Only the daily signal is needed now
        self.signal_daily = self.I(lambda x: x, self.data.signal_daily.to_series(), name="Signal_Daily")

    def next(self):
        """Core state machine and trading logic."""
        price = self.data.Close[-1]
        
        # --- A. STATE MACHINE: Determine if we are in Risk-Off mode ---
        
        # 1. Check for entry into Risk-Off mode
        if not self.risk_off_mode and self.signal_daily[-1] == -1:
            self.risk_off_mode = True
            self.price_at_risk_off = price
            self.risk_off_entry_bar = len(self.data)

        # 2. If in Risk-Off mode, check for exit conditions
        elif self.risk_off_mode:
            price_dropped = self.price_at_risk_off and price < self.price_at_risk_off * (1 - self.re_enable_drop_pct)
            buy_signal_appeared = self.signal_daily[-1] == 1
            timeout_reached = (self.risk_off_entry_bar != -1) and ((len(self.data) - self.risk_off_entry_bar) > self.risk_off_timeout_days)
            
            if price_dropped or buy_signal_appeared or timeout_reached:
                self.risk_off_mode = False  # Reset to normal
                self.price_at_risk_off = None
                self.risk_off_entry_bar = -1

        # --- B. SET PARAMETERS AND EXECUTE LOGIC ---
        
        # If we are in risk-off mode, no new buys are placed.
        if self.risk_off_mode:
            return

        # Otherwise, we are in Normal mode. Proceed with buy logic.
        grid_spacing_pct = self.grid_pct_normal
        order_size_usd = self.order_size_usd_normal
        
        if self.equity < order_size_usd:
            return

        is_far_from_others = True
        if self.trades:
            is_far_from_others = all(
                abs(price - trade.entry_price) / trade.entry_price > grid_spacing_pct
                for trade in self.trades
            )
        
        if is_far_from_others:
            tp_price = price * (1 + self.tp_pct_normal)
            size_as_fraction = order_size_usd / self.equity
            self.buy(size=size_as_fraction, tp=tp_price)

class DynamicGridStrategy(Strategy):
    """
    A grid strategy that dynamically adjusts its parameters based on a 4H signal.
    - It never fully turns off buys, but becomes more conservative during "Alert" periods.
    """
    
    # --- Parameters for Normal Operation ---
    tp_pct_normal = 0.025
    grid_pct_normal = 0.015
    order_size_usd_normal = 1250.0

    # --- Parameters for the "Alert" Mode (triggered by 4H Sell Signal) ---
    order_size_factor_alert = 0.7  # Order size becomes 30% of normal
    grid_pct_alert = 0.03          # Grid becomes wider (more selective)
    alert_mode_duration_days = 3
    
    @staticmethod
    def get_df(kline) -> pd.DataFrame:
        """
        Prepares the input DataFrame. Now only needs the 4H signal.
        """
        kline_4h = kline.resample("4h")
        buy_line_4h, buy_label_4h, sell_line_4, sell_label_4h = mysignal(kline_4h.highs, kline_4h.lows, kline_4h.closes)
        signal_4h = map_series_to_index(kline.open_times, create_ternary_signal(buy_label_4h, sell_label_4h))

        # Create a DataFrame with the required columns
        df = kline_to_bt_columns(kline.df)
        df['signal_4h'] = signal_4h
        return df

    def init(self):
        """Initialize state variables. In this case, just the signal indicator."""
        self.signal_4h = self.I(lambda x: x, self.data.signal_4h.to_series(), name="Signal_4H")
        self.alert_entry_timestamp = None

    def next(self):
        """Core logic to set parameters and place trades."""
        price = self.data.Close[-1]
        current_timestamp = self.data.index[-1] # Get the current timestamp
        
        # --- A. DYNAMICALLY SET PARAMETERS BASED ON 4H SIGNAL ---

        if self.signal_4h[-1] == -1:
            self.alert_entry_timestamp = current_timestamp

        is_in_alert_mode = False
        if self.alert_entry_timestamp is not None:
            time_since_alert = current_timestamp - self.alert_entry_timestamp
            
            if time_since_alert.days <= self.alert_mode_duration_days:
                is_in_alert_mode = True
            else:
                # Timer has expired, reset it
                self.alert_entry_timestamp = None
        
        # Check if the 4H sell signal is active
        if is_in_alert_mode:
            # "Alert" Mode: Use defensive parameters
            grid_spacing_pct = self.grid_pct_alert
            order_size_usd = self.order_size_usd_normal * self.order_size_factor_alert
        else:
            # "Normal" Mode: Use baseline parameters
            grid_spacing_pct = self.grid_pct_normal
            order_size_usd = self.order_size_usd_normal

        # Take profit percentage is constant in this version
        take_profit_pct = self.tp_pct_normal

        # --- B. NEW BUY LOGIC ---
        # The strategy is always allowed to buy, but the parameters change.
        
        # 1. Check for sufficient equity and non-zero order size
        if self.equity < order_size_usd or order_size_usd <= 0:
            return

        # 2. Check grid spacing condition
        is_far_from_others = True
        if self.trades:
            is_far_from_others = all(
                abs(price - trade.entry_price) / trade.entry_price > grid_spacing_pct
                for trade in self.trades
            )
        
        # 3. If all conditions met, place the buy order
        if is_far_from_others:
            tp_price = price * (1 + take_profit_pct)
            size_as_fraction = order_size_usd / self.equity
            self.buy(size=size_as_fraction, tp=tp_price)


class FinalGridStrategy(Strategy):
    """
    The culminating strategy that combines a high-performing grid engine
    with a robust "Risk-On/Risk-Off" filter based on a daily signal.

    - It stops buying on a daily 'Sell' signal.
    - It resumes buying only on a daily 'Buy' signal.
    """
    
    # --- Optimal parameters for the grid engine ---
    # These are taken from your best-performing SimpleGridStrategy backtest.
    tp_pct = 0.025
    grid_pct = 0.015
    order_size_usd = 1500.0
    
    @staticmethod
    def get_df(kline) -> pd.DataFrame:
        return RiskOnOffStrategy.get_df(kline)

    def init(self):
        """Initialize the state machine."""
        # We start in "Risk-On" mode by default.
        self.risk_off_mode = False
        
        # Create an easy-to-access data series for our daily signal
        self.signal_daily = self.I(lambda x: x, self.data.signal_daily.to_series(), name="Signal_Daily")

    def next(self):
        """Core state machine and trading logic."""
        price = self.data.Close[-1]
        
        # --- A. STATE MACHINE: Update the Risk-On/Risk-Off mode ---
        
        # 1. Check for a "Sell" signal to enter Risk-Off mode
        if self.signal_daily[-1] == -1:
            self.risk_off_mode = True
        
        # 2. Check for a "Buy" signal to exit Risk-Off mode
        elif self.signal_daily[-1] == 1:
            self.risk_off_mode = False
        
        # If in risk-off mode, do nothing further except manage existing trades.
        # Since TP is handled by the engine, we can just return.
        if self.risk_off_mode:
            return

        # --- B. GRID BUY LOGIC (Only runs if not in Risk-Off mode) ---
        
        # 1. Check for sufficient equity
        if self.equity < self.order_size_usd:
            return

        # 2. Check grid spacing condition
        is_far_from_others = True
        if self.trades:
            is_far_from_others = all(
                abs(price - trade.entry_price) / trade.entry_price > self.grid_pct
                for trade in self.trades
            )
        
        # 3. If conditions met, place the buy order
        if is_far_from_others:
            tp_price = price * (1 + self.tp_pct)
            size_as_fraction = self.order_size_usd / self.equity
            self.buy(size=size_as_fraction, tp=tp_price)

class DailyTrendFollower(Strategy):
    """
    A simple, powerful trend-following strategy.
    - Buys its entire portfolio when a daily 'Buy' signal appears.
    - Sells its entire position and goes to cash on a daily 'Sell' signal.
    """
    
    # This strategy has no optimizable parameters. Its performance is
    # entirely dependent on the quality of the signal.
    
    @staticmethod
    def get_df(kline) -> pd.DataFrame:
        return RiskOnOffStrategy.get_df(kline)

    def init(self):
        """Initialize the signal indicator."""
        # Create an easy-to-access data series for our daily signal
        self.signal_daily = self.I(lambda x: x, self.data.signal_daily.to_series(), name="Signal_Daily")

    def next(self):
        """Core logic for entering and exiting positions."""
        
        # Get the most recent signal value
        current_signal = self.signal_daily[-1]

        # --- ENTRY LOGIC ---
        # If we get a Buy signal and are not currently in a position, go all-in.
        # `self.position` is a handy shortcut managed by the library.
        if current_signal == 1 and not self.position:
            # self.buy() with no size parameter defaults to buying with all available cash.
            self.buy()

        # --- EXIT LOGIC ---
        # If we get a Sell signal and are currently in a position, sell everything.
        elif current_signal == -1 and self.position:
            # self.position.close() is the command to liquidate the entire position.
            self.position.close()

class ScaledTrendFollower(Strategy):
    """
    A full-cycle trend trading strategy that scales both into and out of positions.
    - A 'Buy' signal initiates a dollar-cost averaging buy phase.
    - A 'Sell' signal initiates a dollar-cost averaging sell phase.
    """
    
    # --- Strategy Parameters ---
    scale_in_days = 50
    scale_out_days = 10 # A shorter scale-out is common

    # @staticmethod
    def get_df(kline):
        return RiskOnOffStrategy.get_df(kline)


    def init(self):
        """Initialize the state machine and signal indicator."""
        self.signal_daily = self.I(lambda x: x, self.data.signal_daily.to_series(), name="Signal_Daily")
        
        # --- State variables for managing both phases ---
        self.is_buying = False
        self.buy_days_elapsed = 0
        
        self.is_selling = False
        self.sell_days_elapsed = 0

    def next(self):
        """Core state machine for entering, exiting, and holding."""
        
        current_signal = self.signal_daily[-1]

        # --- STATE CHANGE LOGIC (Highest Priority) ---
        # This section decides which "phase" we should be in.
        
        # Check for a SELL signal to start the selling phase
        if current_signal == -1 and self.position:
            # If we were in the middle of buying, stop immediately.
            self.is_buying = False
            self.buy_days_elapsed = 0
            
            # If we are not already selling, start the selling process.
            if not self.is_selling:
                self.is_selling = True
                self.sell_days_elapsed = 0

        # Check for a BUY signal to start the buying phase
        elif current_signal == 1 and not self.position:
            # If we were in the middle of selling, stop immediately.
            # (This case is rare but handles signal "whipsaws")
            self.is_selling = False
            self.sell_days_elapsed = 0

            # If we are not already buying, start the buying process.
            if not self.is_buying:
                self.is_buying = True
                self.buy_days_elapsed = 0

        # --- EXECUTION LOGIC ---
        # This section executes trades based on the current phase.

        # Execute a scale-out chunk if we are in the selling phase
        if self.is_selling:
            if self.sell_days_elapsed < self.scale_out_days and self.position:
                # Calculate the portion of the REMAINING position to sell
                remaining_sells = self.scale_out_days - self.sell_days_elapsed
                portion_to_sell = 1 / remaining_sells
                
                self.position.close(portion=portion_to_sell)
                self.sell_days_elapsed += 1
            else:
                # Selling is complete, reset the flag.
                self.is_selling = False
                self.sell_days_elapsed = 0
        
        # Execute a scale-in chunk if we are in the buying phase
        elif self.is_buying:
            if self.buy_days_elapsed < self.scale_in_days:
                remaining_buys = self.scale_in_days - self.buy_days_elapsed
                cash_per_chunk = self.equity / remaining_buys
                size_fraction = cash_per_chunk / self.equity
                
                self.buy(size=size_fraction)
                self.buy_days_elapsed += 1
            else:
                # Buying is complete, reset the flag.
                self.is_buying = False
                self.buy_days_elapsed = 0

class SimpleTrendFollower(Strategy):
    """
    A simple trend-following strategy based on a daily signal.
    - A 'Buy' signal (1) enters a position with a fixed allocation.
    - A 'Close' signal (-1) exits the entire position.
    """
    
    # --- Strategy Parameters ---
    # The fraction of equity to allocate to a position when a buy signal occurs.
    # 0.5 means 50% of the portfolio value.
    target_allocation = 0.5

    # @staticmethod
    def get_df(kline):
        return RiskOnOffStrategy.get_df(kline)

    def init(self):
        """
        Initialize the signal indicator.
        No complex state variables are needed for this simple logic.
        """
        # The I() function converts a pandas Series to a backtesting.py-compatible indicator
        self.signal_daily = self.I(lambda x: x, self.data.signal_daily.to_series(), name="Signal_Daily")

    def next(self):
        """
        Core logic for entering and exiting trades.
        """
        # Get the most recent signal value.
        current_signal = self.signal_daily[-1]

        # --- EXECUTION LOGIC ---

        # Check for a BUY signal:
        # If the signal is '1' and we are currently not in a position,
        # then open a new trade.
        if current_signal == 1 and not self.position:
            # Buy with a size equal to our target allocation (e.g., 50% of equity)
            self.buy(size=self.target_allocation)

        # Check for a CLOSE signal:
        # If the signal is '-1' and we currently hold a position,
        # then close the entire position.
        elif current_signal == -1 and self.position:
            self.position.close()