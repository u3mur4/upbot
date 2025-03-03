import contextlib
from datetime import datetime, timedelta
import json
import cmd2
import dateutil
from rich.console import Console
from rich.table import Table
from rich.text import Text
from rich import box
import glob
from pathlib import Path
import os
import pandas as pd

from upbot.kline import Kline, LiveKline
from upbot.util import user_cache_dir
from upbot.plot import Plotter
import upbot.indicator as indicator


class Order:
    FEE = 0.001  # 0.1%

    def __init__(self, price: float, amount: float, date: datetime | None = None, fee: float | None = None) -> None:
        self.price = price
        self.amount = amount
        self.date = datetime.now() if date is None else date

    @property
    def fee(self) -> float:
        return abs(self.total) * Order.FEE

    @property
    def total(self) -> float:
        return self.price * self.amount

    @property
    def side(self) -> str:
        return "LONG" if self.long else "SHORT"

    @property
    def long(self) -> bool:
        return self.amount > 0

    @property
    def break_even_price(self) -> float:
        return (abs(self.total) + 2 * self.fee) / self.amount if self.amount else 0

    def pnl(self, exit_price: float) -> float:
        if self.long:
            return (self.amount * (exit_price - self.price)) - self.fee
        else:
            return (-self.amount * (self.price - exit_price)) - self.fee

class Position:
    def __init__(self) -> None:
        self.orders: list[Order] = []

    @property
    def date(self) -> float:
        return self.orders[-1].date if self.orders else None

    @property
    def price(self) -> float:
        return 0 if self.amount == 0 else self.total / abs(self.amount)

    @property
    def amount(self) -> float:
        return sum(order.amount for order in self.orders)

    @property
    def break_even_price(self) -> float:
        return 0 if self.side == "CLOSED" else (abs(self.total) + 2 * self.fee) / self.amount

    @property
    def fee(self) -> float:
        return sum(order.fee for order in self.orders)

    @property
    def total(self):
        return sum(order.total for order in self.orders)

    @property
    def side(self) -> str:
        if self.closed:
            return "CLOSED"
        return "LONG" if self.long else "SHORT"

    @property
    def closed(self) -> bool:
        return self.amount == 0 or self.price == 0

    @property
    def long(self) -> bool:
        return self.amount >= 0

    def pnl(self, exit_price: float) -> float:
        return sum(order.pnl(exit_price) for order in self.orders)

    def order(self, order: Order) -> None:
        self.orders.append(order)
    
    def print(self):
        print("price", f"{self.price:0.08f}")
        print("amount", self.amount)
        print("side", f"{self.side}")
        print("fee", f"{self.fee:0.08f}")
        print("total", f"{self.total:0.08f}")
        print("*" * 50)


class PositionTable:
    def __init__(self, id: int, symbol: str, position: Position, asset_price: float, btc_price: float | None = None) -> None:
        self.id = id
        self.symbol = symbol
        self.position = position
        self.asset_price = asset_price
        self.btc_price = btc_price

    def _base_symbol(self):
        symbol = self.symbol.upper()
        for quote in ["BTC", "ETH", "BNB", "USDT", "USD", "BUSD"]:
            if symbol.endswith(quote):
                return symbol.removesuffix(quote)
        raise ValueError("Unknown quote symbol. Please add it to the list of symbols")

    def _quote_symbol(self):
        symbol = self.symbol.upper()
        return symbol.removeprefix(self._base_symbol())

    def _format_amount(self, amount: float) -> str:
        return "-" if amount == 0 else f"{amount:>7.03f}"

    def _format_date(self, date: datetime) -> str:
        return date.strftime("%m/%d %H:%M")

    def _format_pnl(self, order: Order) -> tuple[str, str, str, str]:
        asset_price = self.asset_price
        if self.position.side == "CLOSED":
            asset_price = self.position.orders[-1].price

        pnl = order.pnl(asset_price)
        pnl_txt = self._format_price(pnl, add_sign=True)

        pnl_base_txt = ""
        if self.btc_price:
            pnl_base_txt = f"{pnl/asset_price:<+6.02f}{self._base_symbol()}"

        pnl_percent = pnl / abs(order.total) * 100
        pnl_percent_txt = f"{pnl_percent:+0.2f}%"

        return pnl_txt, pnl_base_txt, pnl_percent_txt

    def _format_side(self, side: str):
        if side == "LONG":
            color = "green"
        elif side == "SHORT":
            color = "red"
        else:
            color = "blue"
        return Text.assemble((side, color))

    def _format_price(self, price, add_sign=False) -> tuple[str, str]:
        if price == 0:
            return "-"

        price_str = f"{price:+0.8f}" if add_sign else f"{price:0.8f}"
        usd_str = ""
        if self.btc_price:
            if add_sign:
                usd_str = f" {price*self.btc_price:>+6.02f}$"
            else:
                usd_str = f" {price*self.btc_price:>6.02f}$"

        return price_str + usd_str

    def _format_index(self, index) -> str:
        return f"{index+1:2d}"

    def _get_table(self):
        table = Table(show_header=True, header_style="bold magenta", box=box.HORIZONTALS)
        table.title = f"[{self.id}] {self.symbol} ({self._format_price(self.asset_price)})"
        table.add_column("#", style="dim")
        table.add_column("Position")
        table.add_column("Date")
        table.add_column(f"Price ({self._quote_symbol()})")
        table.add_column("Break")
        table.add_column(f"Amount ({self._base_symbol()})")
        table.add_column("Total")
        table.add_column("Fee")
        table.add_column(f"PNL ({self._quote_symbol()})")
        return table

    def _format_row(self, index: int, order: Order):
        index_str = self._format_index(index)
        side_str = self._format_side(order.side)
        date_str = self._format_date(order.date)
        price_str = self._format_price(abs(order.price))
        break_str = self._format_price(abs(order.break_even_price))
        amount_str = self._format_amount(abs(order.amount))
        total_str = self._format_price(abs(order.total))
        fee_str = self._format_price(order.fee)
        pnl_color = "red" if order.pnl(self.asset_price) < 0 else "green"
        pnl_str = Text.assemble((' '.join(self._format_pnl(order)), pnl_color))

        return index_str, side_str, date_str, price_str, break_str, amount_str, total_str, fee_str, pnl_str

    def show(self):
        table = self._get_table()

        index = 0
        for index, order in enumerate(self.position.orders):
            end_section = index + 1 >= len(self.position.orders)
            table.add_row(*self._format_row(index, order), end_section=end_section)

        if len(self.position.orders) > 1:
            table.add_row(*self._format_row(index + 1, self.position))

        console = Console()
        console.print(table, end="\n\n")

class PNLCalculator:
    _klines_cache = {}

    def __init__(self, symbol: str, id=None) -> None:
        self.symbol = symbol.upper()
        self.id = id or PNLCalculator.last_id(self.symbol)
        self.position = self._read_position()
        self.kline = self._get_kline(self.symbol)
        self.btc = Kline("BTCUSDT")
        self.btc.update(cache_valid=timedelta(hours=4))
        self.original_price = None
        self._save_position()


    @classmethod
    def _get_kline(cls, symbol, *args, **kwargs) -> LiveKline:
        if kline := cls._klines_cache.get(symbol):
            return kline

        cls._klines_cache[symbol] = LiveKline(symbol=symbol, *args, **kwargs)
        return cls._klines_cache[symbol]

    @staticmethod
    def save_path() -> Path:
        data_dir = Path(user_cache_dir("crypto"))
        data_dir = data_dir.joinpath("calc_history")
        data_dir.mkdir(parents=True, exist_ok=True)
        return data_dir

    @staticmethod
    def cache_file(symbol, id) -> Path:
        return PNLCalculator.save_path().joinpath(f"{symbol}-{id}.json")

    @staticmethod
    def last_id(symbol: str) -> int:
        calculator_id = 1
        for path in glob.glob(str(PNLCalculator.save_path().joinpath(f"{symbol}-*.json"))):
            filename = os.path.basename(path)
            _, ext = filename.split("-", 2)
            id_str, _ = ext.split(".", 2)
            if int(id_str) > calculator_id:
                calculator_id = int(id_str)
        return calculator_id

    @property
    def is_usdt(self) -> bool:
        return self.symbol.endswith("USDT")

    def prev_calculator(self) -> "PNLCalculator":
        return self if self.id == 1 else PNLCalculator(self.symbol, id=self.id - 1)

    def next_calculator(self) -> "PNLCalculator":
        if self.id == PNLCalculator.last_id(self.symbol) or len(self.position.orders) == 0:
            return self
        return PNLCalculator(self.symbol, id=self.id + 1)

    def order(self, price, amount, date=None, fee=None):
        self.position.order(Order(price, amount, date, fee))
        self._save_position()

    def clear(self):
        self.position = []
        self._save_position()

    def delete(self, index):
        del self.position.orders[index]
        self._save_position()

    def show_table(self):
        table = PositionTable(self.id, self.symbol, self.position, self.kline[-1].close, self.btc[-1].close)
        table.show()

    def overwrite_price(self, price: float):
        self.restore_price()
        self.original_price = self.kline[-1].close
        self.kline[-1].close = price

    def restore_price(self):
        if self.original_price:
            self.kline[-1].close = self.original_price
            self.original_price = None

    def _read_position(self) -> Position:
        position = Position()
        with contextlib.suppress(FileNotFoundError):
            with open(PNLCalculator.cache_file(self.symbol, self.id), "r") as f:
                for order in json.load(f):
                    date = dateutil.parser.isoparse(order["date"])
                    position.order(Order(order["price"], order["amount"], date))
        return position

    def _save_position(self):
        orders = [dict(price=order.price, amount=order.amount, date=order.date.isoformat()) for order in self.position.orders]

        with open(PNLCalculator.cache_file(self.symbol, self.id), "w") as f:
            json.dump(orders, f, indent=4)

class App(cmd2.Cmd):
    def __init__(self, symbol: str) -> None:
        history = PNLCalculator.save_path().joinpath(f"{symbol.lower()}_cmd_history.txt").as_posix()
        super().__init__(allow_cli_args=False, persistent_history_file=history)
        self.prompt = ">: "
        self.calculator = PNLCalculator(symbol)
        self.register_cmdfinalization_hook(self._hook_cmdfinalization)
        self.myaliases = {
            "b": self.do_buy,
            "s": self.do_sell,
            "d": self.do_delete,
            "n": self.do_next,
            "p": self.do_previous,
        }
        self.restore_price = False
        self.clear_and_show()

    def _hook_cmdfinalization(self, data: cmd2.plugin.CommandFinalizationData) -> cmd2.plugin.CommandFinalizationData:
        if data.statement is None:
            self.clear_and_show()
        return data

    def default(self, statement: cmd2.Statement) -> bool | None:
        if statement.command in self.myaliases:
            self.myaliases[statement.command](statement)
        else:
            return super().default(statement)

    def clear_and_show(self):
        if self.restore_price:
            self.calculator.restore_price()
            self.restore_price = False
        os.system("clear")
        self.calculator.show_table()

    buy_sell_parser = cmd2.Cmd2ArgumentParser()
    buy_sell_parser.add_argument("price", type=float)
    buy_sell_parser.add_argument("amount", type=float)

    @cmd2.with_argparser(buy_sell_parser)
    def do_buy(self, args):
        self.calculator.order(args.price, args.amount)
        self.clear_and_show()

    @cmd2.with_argparser(buy_sell_parser)
    def do_sell(self, args):
        self.calculator.order(args.price, -args.amount)
        self.clear_and_show()

    delete_parser = cmd2.Cmd2ArgumentParser()
    delete_parser.add_argument("index", type=int)

    @cmd2.with_argparser(delete_parser)
    def do_delete(self, args):
        self.calculator.delete(args.index - 1)
        self.clear_and_show()

    price_parser = cmd2.Cmd2ArgumentParser()
    price_parser.add_argument("price", type=float)

    @cmd2.with_argparser(price_parser)
    def do_price(self, args):
        self.calculator.overwrite_price(args.price)
        self.clear_and_show()
        self.restore_price = True

    def do_next(self, args):
        self.calculator = self.calculator.next_calculator()
        self.clear_and_show()

    def do_previous(self, args):
        self.calculator = self.calculator.prev_calculator()
        self.clear_and_show()

    def do_new(self, args):
        if len(self.calculator.position.orders) >= 2:
            self.calculator = PNLCalculator(
                self.calculator.symbol, id=PNLCalculator.last_id(self.calculator.symbol) + 1
            )
            self.clear_and_show()
    
    def do_plot(self, args):
        position = self.calculator.position
        if not position.orders:
            return

        kline = self.calculator.kline.copy()
        margin = kline.interval * 100

        end_date = position.orders[-1].date + margin if position.closed else None
        kline.limit(position.orders[0].date - margin, end_date)

        plotter = Plotter(title=kline.symbol, rows=2)
        plotter.candlestick(kline)

        order_df = pd.DataFrame([vars(order) for order in position.orders])
        order_df['date'] = order_df['date'].apply(lambda date: kline[date].open_time - timedelta(hours=2))
        order_df.set_index('date', inplace=True)

        buy_df = order_df[order_df['amount'] > 0]
        plotter.buy_marker(buy_df['price'])
        
        sell_df = order_df[order_df['amount'] < 0]
        plotter.sell_marker(sell_df['price'])

        df = kline.df.copy()
        df.set_index('date', inplace=True)

        df['ema'] = indicator.ema(df.close)
        plotter.line(df['ema'], color='blue', width=2)

        # k, d, avg_kd = indicator.stochrsi(df.close)
        # plotter.line(k, color='blue', width=2, ax_index=1)
        # plotter.line(d, color='red', width=2, ax_index=1)
        
        wt1, wt2, avg_wt = indicator.wavetrend(df.high, df.low, df.close)
        plotter.line(wt1, color='green', width=2, ax_index=1)
        plotter.line(wt2, color='red', width=2, ax_index=1)

        buy_line, buy_label, sell_line, sell_label = indicator.mysignal(df.high, df.low, df.close)
        plotter.buy_line(df[buy_line]['low'])
        plotter.buy_label(df[buy_label]['low'])

        plotter.sell_line(df[sell_line]['high'])
        plotter.sell_label(df[sell_label]['high'])


        plotter.show()

def calculator_main(symbol: str):
    app = App(symbol)
    app.cmdloop()
    return

if __name__ == '__main__':
    # kline = LiveKline("LINKBTC")
    # kline.on_update = lambda kline: print(kline[-1].close)
    calculator_main("LINKBTC")