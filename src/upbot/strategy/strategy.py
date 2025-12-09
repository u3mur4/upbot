from backtesting import Strategy

import upbot.strategy.order_sizers as order_sizer
from upbot.strategy.signals import reverso_signal
from upbot.strategy.management import GridManager


class SimpleGridStrategy(Strategy):
    """
    A simple grid trading strategy that operates continuously.
    - Buys when the price is a certain percentage away from any open trade.
    - Each trade has its own individual take-profit target.
    """

    # --- Strategy Parameters ---
    take_profit_pct = 0.025
    grid_spacing_pct = 0.015
    order_size_usd = 1500

    def init(self):
        """Initialize the Grid Manager."""
        self.grid_manager = GridManager(grid_spacing_pct=self.grid_spacing_pct)

    def next(self):
        """This method is called for each candle in the data history."""
        price = self.data.Close[-1]

        # Use the grid manager to check if a new entry is allowed.
        if self.grid_manager.check_new_entry(price, self.trades):
            # Define the Take Profit price level for this specific trade.
            tp_price = price * (1 + self.take_profit_pct)
            # Use the fixed_usd sizer to calculate order size.
            size = order_sizer.fixed_usd(self.equity, self.order_size_usd)

            if size > 0:
                self.buy(size=size, tp=tp_price)


class ReversoLabelStrategy(Strategy):
    """
    A long/short strategy based on the 'reverso' indicator signals.

    Short positions are managed with a configurable stop-loss and take-profit.
    """

    # --- Strategy Parameters ---
    timeframe = "1d"
    allow_shorting = False

    # --- Configurable Parameters for Short Position Management ---
    short_stop_loss_pct = 0.10
    short_take_profit_pct = 0.15

    def init(self):
        """Initialize the reverso signal indicator."""
        # The `self.I` function fetches the indicator data.
        self.reverso_label, self.reverso_line = self.I(reverso_signal, self.data.df, self.timeframe, name="reverso")

    def next(self):
        """Main trading logic for entry and exit."""
        label_signal = self.reverso_label[-1]

        # --- Exit Logic ---
        if self.position.is_long and label_signal == -1:
            self.position.close()
            return

        if self.allow_shorting and self.position.is_short:
            is_stop_loss_hit = self.position.pl_pct <= -self.short_stop_loss_pct
            is_take_profit_hit = self.position.pl_pct >= self.short_take_profit_pct
            if is_stop_loss_hit or is_take_profit_hit:
                self.position.close()
                return

        # --- Entry Logic ---
        if not self.position:
            if label_signal == 1:
                self.buy()
            elif self.allow_shorting and label_signal == -1:
                self.sell()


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

    order_size_factor_alert = 0.3
    grid_pct_alert = 0.04

    re_enable_drop_pct = 0.20
    risk_off_timeout_days = 90

    def init(self):
        """Initialize signals, state variables, and the grid manager."""
        self.signal_4h, _ = self.I(reverso_signal, self.data.df, "4h", name="Reverso_4h")
        self.signal_daily, _ = self.I(reverso_signal, self.data.df, "1D", name="Reverso_1D")

        self.threat_level = 0
        self.price_at_risk_off = None
        self.risk_off_entry_bar = -1

        self.grid_manager = GridManager(grid_spacing_pct=self.grid_pct_normal)

    def next(self):
        """Core state machine and trading logic."""
        price = self.data.Close[-1]

        # A. STATE MACHINE: Determine current threat level
        if self.signal_daily[-1] == -1 and self.threat_level != 2:
            self.threat_level = 2
            self.price_at_risk_off = price
            self.risk_off_entry_bar = len(self.data)
        elif self.threat_level == 2:
            price_dropped = self.price_at_risk_off and price < self.price_at_risk_off * (1 - self.re_enable_drop_pct)
            buy_signal_appeared = self.signal_daily[-1] == 1
            timeout_reached = (len(self.data) - self.risk_off_entry_bar) > self.risk_off_timeout_days
            if price_dropped or buy_signal_appeared or timeout_reached:
                self.threat_level = 0
                self.price_at_risk_off = None
        else:
            self.threat_level = 1 if self.signal_4h[-1] == -1 else 0

        # B. DYNAMICALLY SET PARAMETERS
        if self.threat_level == 2:  # Risk-Off
            return  # No new buys
        elif self.threat_level == 1:  # Alert
            self.grid_manager.grid_spacing_pct = self.grid_pct_alert
            order_size_usd = self.order_size_usd_normal * self.order_size_factor_alert
        else:  # Normal
            self.grid_manager.grid_spacing_pct = self.grid_pct_normal
            order_size_usd = self.order_size_usd_normal

        # C. NEW BUY LOGIC
        if self.grid_manager.check_new_entry(price, self.trades):
            size = order_sizer.fixed_usd(self.equity, order_size_usd)
            if size > 0:
                self.buy(size=size, tp=price * (1 + self.tp_pct_normal))


class RiskOnOffStrategy(Strategy):
    """
    A "Risk-On/Risk-Off" grid strategy that disables buys based on a daily signal.
    """

    # --- Parameters ---
    tp_pct_normal = 0.025
    grid_pct_normal = 0.015
    order_size_usd_normal = 1500.0
    re_enable_drop_pct = 0.15
    risk_off_timeout_days = 60

    def init(self):
        """Initialize signal, state variables, and grid manager."""
        self.signal_daily, _ = self.I(reverso_signal, self.data.df, "1D", name="Reverso_1D")
        self.risk_off_mode = False
        self.price_at_risk_off = None
        self.risk_off_entry_bar = -1
        self.grid_manager = GridManager(grid_spacing_pct=self.grid_pct_normal)

    def next(self):
        """Core state machine and trading logic."""
        price = self.data.Close[-1]

        # A. STATE MACHINE
        if not self.risk_off_mode and self.signal_daily[-1] == -1:
            self.risk_off_mode = True
            self.price_at_risk_off = price
            self.risk_off_entry_bar = len(self.data)
        elif self.risk_off_mode:
            price_dropped = self.price_at_risk_off and price < self.price_at_risk_off * (1 - self.re_enable_drop_pct)
            buy_signal_appeared = self.signal_daily[-1] == 1
            timeout_reached = (len(self.data) - self.risk_off_entry_bar) > self.risk_off_timeout_days
            if price_dropped or buy_signal_appeared or timeout_reached:
                self.risk_off_mode = False
                self.price_at_risk_off = None

        # B. EXECUTE LOGIC
        if self.risk_off_mode:
            return

        if self.grid_manager.check_new_entry(price, self.trades):
            size = order_sizer.fixed_usd(self.equity, self.order_size_usd_normal)
            if size > 0:
                self.buy(size=size, tp=price * (1 + self.tp_pct_normal))


class DynamicGridStrategy(Strategy):
    """
    A grid strategy that dynamically adjusts parameters based on a 4H signal.
    """

    # --- Parameters ---
    tp_pct_normal = 0.025
    grid_pct_normal = 0.015
    order_size_usd_normal = 1250.0
    order_size_factor_alert = 0.7
    grid_pct_alert = 0.03
    alert_mode_duration_days = 3

    def init(self):
        """Initialize signal, state, and grid manager."""
        self.signal_4h, _ = self.I(reverso_signal, self.data.df, "4h", name="Reverso_4h")
        self.alert_entry_timestamp = None
        self.grid_manager = GridManager(grid_spacing_pct=self.grid_pct_normal)

    def next(self):
        """Core logic to set parameters and place trades."""
        price = self.data.Close[-1]
        current_timestamp = self.data.index[-1]

        # A. DETERMINE ALERT MODE
        if self.signal_4h[-1] == -1:
            self.alert_entry_timestamp = current_timestamp

        is_in_alert_mode = False
        if self.alert_entry_timestamp:
            if (current_timestamp - self.alert_entry_timestamp).days <= self.alert_mode_duration_days:
                is_in_alert_mode = True
            else:
                self.alert_entry_timestamp = None  # Reset timer

        # B. DYNAMICALLY SET PARAMETERS
        if is_in_alert_mode:
            self.grid_manager.grid_spacing_pct = self.grid_pct_alert
            order_size_usd = self.order_size_usd_normal * self.order_size_factor_alert
        else:
            self.grid_manager.grid_spacing_pct = self.grid_pct_normal
            order_size_usd = self.order_size_usd_normal

        # C. NEW BUY LOGIC
        if self.grid_manager.check_new_entry(price, self.trades):
            size = order_sizer.fixed_usd(self.equity, order_size_usd)
            if size > 0:
                self.buy(size=size, tp=price * (1 + self.tp_pct_normal))


class FinalGridStrategy(Strategy):
    """
    A grid strategy with a "Risk-On/Risk-Off" filter based on a daily signal.
    Resumes buying only on a daily 'Buy' signal.
    """

    # --- Parameters ---
    tp_pct = 0.025
    grid_pct = 0.015
    order_size_usd = 1500.0

    def init(self):
        """Initialize the state machine and grid manager."""
        self.signal_daily, _ = self.I(reverso_signal, self.data.df, "1D", name="Reverso_1D")
        self.risk_off_mode = False
        self.grid_manager = GridManager(grid_spacing_pct=self.grid_pct)

    def next(self):
        """Core state machine and trading logic."""
        # A. STATE MACHINE
        if self.signal_daily[-1] == -1:
            self.risk_off_mode = True
        elif self.signal_daily[-1] == 1:
            self.risk_off_mode = False

        if self.risk_off_mode:
            return

        # B. GRID BUY LOGIC
        price = self.data.Close[-1]
        if self.grid_manager.check_new_entry(price, self.trades):
            size = order_sizer.fixed_usd(self.equity, self.order_size_usd)
            if size > 0:
                self.buy(size=size, tp=price * (1 + self.tp_pct))


class DailyTrendFollower(Strategy):
    """
    A simple trend-following strategy that goes all-in or all-out.
    """

    # --- No adjustable parameters ---

    def init(self):
        """Initialize the daily signal."""
        self.signal_daily, _ = self.I(reverso_signal, self.data.df, "1D", name="Reverso_1D")

    def next(self):
        """Core logic for entering and exiting positions."""
        # --- ENTRY LOGIC ---
        if self.signal_daily[-1] == 1 and not self.position:
            # Uses the all_in_usd sizer by placing a buy with no size param
            self.buy()

        # --- EXIT LOGIC ---
        elif self.signal_daily[-1] == -1 and self.position:
            self.position.close()


class ScaledTrendFollower(Strategy):
    """
    A trend trading strategy that scales both into and out of positions.
    """

    # --- Strategy Parameters ---
    scale_in_days = 50
    scale_out_days = 10

    def init(self):
        """Initialize the state machine and signal."""
        self.signal_daily, _ = self.I(reverso_signal, self.data.df, "1D", name="Reverso_1D")
        self.is_buying = False
        self.buy_days_elapsed = 0
        self.is_selling = False
        self.sell_days_elapsed = 0

    def next(self):
        """Core state machine for entering, exiting, and holding."""
        # A. STATE CHANGE LOGIC
        if self.signal_daily[-1] == -1 and self.position and not self.is_selling:
            self.is_buying = False  # Stop any buying
            self.is_selling = True
            self.sell_days_elapsed = 0
        elif self.signal_daily[-1] == 1 and not self.position and not self.is_buying:
            self.is_selling = False  # Stop any selling
            self.is_buying = True
            self.buy_days_elapsed = 0

        # B. EXECUTION LOGIC
        if self.is_selling:
            if self.sell_days_elapsed < self.scale_out_days and self.position:
                remaining_sells = self.scale_out_days - self.sell_days_elapsed
                self.position.close(portion=1 / remaining_sells)
                self.sell_days_elapsed += 1
            else:
                self.is_selling = False  # Selling complete

        elif self.is_buying:
            if self.buy_days_elapsed < self.scale_in_days:
                remaining_buys = self.scale_in_days - self.buy_days_elapsed
                cash_per_chunk = self.equity / remaining_buys
                self.buy(size=order_sizer.fixed_usd(self.equity, cash_per_chunk))
                self.buy_days_elapsed += 1
            else:
                self.is_buying = False  # Buying complete


class SimpleTrendFollower(Strategy):
    """
    A simple trend-following strategy with a fixed allocation.
    """

    # --- Strategy Parameters ---
    target_allocation = 0.5  # 50% of portfolio

    def init(self):
        """Initialize the daily signal."""
        self.signal_daily, _ = self.I(reverso_signal, self.data.df, "1D", name="Reverso_1D")

    def next(self):
        """Core logic for entering and exiting trades."""
        # --- ENTRY LOGIC ---
        if self.signal_daily[-1] == 1 and not self.position:
            self.buy(size=self.target_allocation)

        # --- EXIT LOGIC ---
        elif self.signal_daily[-1] == -1 and self.position:
            self.position.close()
