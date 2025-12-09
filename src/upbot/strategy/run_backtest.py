from backtesting import Backtest

from upbot.strategy.util import kline_to_bt_columns, plot_optimization_heatmap
from upbot import KlineManager
from upbot.strategy.strategy import SimpleGridStrategy, ReversoLabelStrategy

import pandas as pd
import numpy as np

pd.options.plotting.backend = "matplotlib"

m = KlineManager()
kline = m.load_kline("LINKUSDT")
kline = kline["2021-01-01":]
ohlcv_df = kline_to_bt_columns(kline.df)

print("--- Running Single Backtest with Default Parameters ---")

bt_single = Backtest(data=ohlcv_df, strategy=ReversoLabelStrategy, cash=100_000, commission=0.002)

stats_single = bt_single.run()
print(stats_single)
# stats_single.plot()

exit()
stats_opt, heatmap = bt_single.optimize(
    timeframe=["1d"],
    # allow_shorting=[False],
    # Optimize the new risk management parameters
    # short_stop_loss_pct=list(np.arange(0.05, 0.21, 0.05)), # Tests [0.05, 0.10, 0.15, 0.20]
    # short_take_profit_pct=list(np.arange(0.10, 0.31, 0.05)), # Tests [0.10, 0.15, 0.20, 0.25, 0.30]
    maximize="Sharpe Ratio",
    return_heatmap=True,
)

print("\n--- Optimization Results ---")
print("Best result stats:")
print(stats_opt)

print("\nBest parameters found:")
print(stats_opt["_strategy"])

print("\n--- Optimization Heatmap ---")
# The heatmap helps visualize the performance of each parameter combination
print(heatmap)
plot_optimization_heatmap(stats_opt)
# heatmap.plot()
