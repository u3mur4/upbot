import typer

from upbot.cli import cmd_analyze, cmd_plot, cmd_pnl, cmd_pto_plot, cmd_test, cmd_update

app = typer.Typer()

app.add_typer(cmd_analyze.app, name="analyze")
app.add_typer(cmd_plot.app, name="plot")
app.add_typer(cmd_pnl.app, name="pnl")
app.add_typer(cmd_pto_plot.app, name="pto-plot")
app.add_typer(cmd_test.app, name="test")
app.add_typer(cmd_update.app, name="update")

if __name__ == "__main__":
    app()
