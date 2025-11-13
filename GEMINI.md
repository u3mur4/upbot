This project, upbot, is a comprehensive Python framework for algorithmic cryptocurrency trading analysis and backtesting. It is designed to fetch, cache, and manage market data from Binance, enabling users to perform detailed financial analysis, visualize charts with technical indicators, and backtest various trading strategies. The project is primarily operated through a powerful command-line interface, allowing for flexible interaction with its different modules.

Directories

/src/upbot/
The core source directory containing all the project's logic, including data management, analysis tools, and the CLI.

/src/upbot/analysis/
This directory holds modules for performing different kinds of financial analysis on market data, such as correlation, drawdown, and performance metrics.

/src/upbot/strategy/
Contains different trading strategies designed for use with the backtesting.py library and utility functions to support them.

/src/upbot/cli/
This directory contains the implementation of the command-line interface, with each file typically representing a specific subcommand.

Files

./src/upbot/__init__.py
The main package initializer that makes key classes from other modules, such as Kline and KlineManager, directly accessible under the upbot namespace.

./src/upbot/__version__.py
This file specifies the current version of the application.

./src/upbot/analysis/coorelation.py
Defines the Coorelation class, used to calculate and display a Pearson correlation matrix to show how different assets move in relation to each other.

./src/upbot/analysis/drawdown.py
Contains the Drawdown class for calculating the maximum decline from a peak for a set of assets, helping to assess risk.

./src/upbot/analysis/insight.py
Provides a comprehensive market overview by calculating a wide range of technical and statistical metrics for multiple assets.

./src/upbot/analysis/performance.py
Contains the Performance class which calculates and ranks assets based on their cumulative performance and z-score over a period.

./src/upbot/analysis/wick.py
This file defines the Wick class to analyze the size of candlestick wicks, offering insights into market volatility and price rejection.

./src/upbot/bar.py
Contains the Bar class, which represents a single candlestick (or bar) in a time series, providing easy access to its OHLCV data.

./src/upbot/cache.py
Manages the downloading and local caching of historical 1-second data from Binance, and includes logic for building resampled DataFrames.

./src/upbot/cli/cmd_analyze.py
This file implements the analyze subcommand, which allows users to run various market analyses from the command line.

./src/upbot/cli/cmd_pnl.py
Implements the pnl subcommand, which launches an interactive console for calculating and tracking profit and loss for a trading position.

./src/upbot/cli/cmd_plot.py
Implements the plot subcommand, providing a versatile tool for creating financial charts with technical indicators and signals.

./src/upbot/cli/cmd_test.py
A command-line script for experimental purposes, such as finding historical patterns in market data.

./src/upbot/cli/cmd_update.py
Defines the update subcommand, which allows users to download the latest market data for specified symbols from Binance.

./src/upbot/cli/example.py
This is a template file intended to be used as a starting point for creating new subcommands.

./src/upbot/cli/filtering_flags.py
Provides a centralized set of command-line arguments for filtering symbols and time ranges, ensuring consistency across different commands.

./src/upbot/cli/main.py
This is the main entry point for the command-line interface that dynamically discovers and manages all available subcommands.

./src/upbot/indicator.py
A collection of functions for calculating technical analysis indicators, including wrappers for the ta library and custom signals like wavetrend.

./src/upbot/kline.py
Defines the crucial Kline and LiveKline classes for managing time-series market data, including methods for resampling, updating from live data, and indexing.

./src/upbot/log.py
Sets up application-wide structured logging using the structlog library for clear and informative log outputs.

./src/upbot/meta.py
Contains the KlineMeta dataclass, which stores and manages metadata for each symbol, such as average volume and bar count, for filtering purposes.

./src/upbot/plot.py
A high-level wrapper around the finplot library that simplifies the creation of financial plots like candlestick charts and markers.

./src/upbot/pnl.py
Implements a robust Profit and Loss (PNL) calculator with persistent storage and an interactive command-line interface for managing trades.

./src/upbot/repository.py
Defines a data management layer with repositories for handling interactions with the Binance API, local cache, and metadata storage.

./src/upbot/strategy/grid.py
Contains several grid and trend-following trading strategies designed to be run with the backtesting.py framework.

./src/upbot/strategy/util.py
Provides helper functions for the backtesting strategies, such as converting data to the required format and creating trading signals.

./src/upbot/symbol_query.py
Defines the SymbolQuery class, a powerful tool for constructing and manipulating lists of asset symbols using filters and set logic.

./src/upbot/util.py
A module containing various helper functions for tasks like caching, time conversions, and making requests to external APIs.