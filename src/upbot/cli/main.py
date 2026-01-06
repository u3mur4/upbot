import typer
from typer_di import TyperDI

from upbot.cli.cmd_analyze import run_analyze
from upbot.cli.cmd_plot import run_plot
from upbot.cli.cmd_pnl import run_pnl
from upbot.cli.cmd_pto_plot import run_pto_plot
from upbot.cli.cmd_test import run_test
from upbot.cli.cmd_update import run_update

app = TyperDI(
    name="upbot-cli",
    help="Command line interface for Upbot, a trading bot for cryptocurrency markets.",
    no_args_is_help=True,
    context_settings={"help_option_names": ["-h", "--help"]},
)

app.command(name="analyze")(run_analyze)
app.command(name="plot")(run_plot)
app.command(name="pnl")(run_pnl)
app.command(name="pto-plot")(run_pto_plot)
app.command(name="test")(run_test)
app.command(name="update")(run_update)

def main():
    app()

if __name__ == "__main__":
    app()
