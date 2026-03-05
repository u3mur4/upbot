# upbot

Personal crypto trading bot for Binance markets.

## Install

```bash
uv pip install -e ".[dev,notebooks]"
```

## Usage

```bash
upbot --help
upbot analyze <symbol>
upbot plot <symbol>
upbot pnl
upbot test
upbot update <symbol>
```

## Commands

- **analyze** - Analyze market data and generate insights
- **plot** - Plot charts for given symbol/timeframe
- **pnl** - Calculate profit and loss
- **pto-plot** - Plot portfolio-over-time
- **test** - Run backtests
- **update** - Update cached market data

## Structure

- `cli/` - Command-line interface
- `strategy/` - Trading strategies and signals
- `analysis/` - Market analysis (wick, drawdown, performance)
- `kline.py` - K-line/candlestick handling
- `cache.py` - Data caching
- `indicator.py` - Technical indicators
