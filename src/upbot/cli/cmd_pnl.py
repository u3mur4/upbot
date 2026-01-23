import typer
from upbot.pnl import calculator_main


def run_pnl(symbol: str = typer.Argument(..., help="The crypto symbol or ticker to calculate PNL for.")):
    calculator_main(symbol)
