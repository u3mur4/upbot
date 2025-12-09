import typer
from upbot.pnl import calculator_main

app = typer.Typer()


@app.command()
def pnl(symbol: str = typer.Argument(..., help="The crypto symbol or ticker to calculate PNL for.")):
    calculator_main(symbol)


if __name__ == "__main__":
    app()
