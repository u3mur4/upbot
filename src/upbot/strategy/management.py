class GridManager:
    """A manager for grid trading strategies that checks if new entries can be made based on the current price and existing trades."""

    def __init__(self, grid_spacing_pct: float):
        self.grid_spacing_pct = grid_spacing_pct

    def check_new_entry(self, current_price: float, open_trades: list) -> bool:
        return not open_trades or all(abs(current_price - trade.entry_price) / trade.entry_price > self.grid_spacing_pct for trade in open_trades)
