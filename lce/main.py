from __future__ import annotations

import typer

from lce.cli.after_cmd import after
from lce.cli.brief_cmd import brief
from lce.cli.context_cmd import context
from lce.cli.doctor_cmd import doctor
from lce.cli.handoff_cmd import handoff
from lce.cli.hermes_cmd import hermes_app
from lce.cli.init_cmd import init
from lce.cli.map_cmd import map_cmd
from lce.cli.prompt_cmd import prompt
from lce.cli.registry_cmd import registry_app
from lce.cli.scan_cmd import scan
from lce.cli.spec_cmd import spec
from lce.cli.task_cmd import task
from lce.cli.update_cmd import update

app = typer.Typer(
    name="lce",
    help="Local Context Engine: deterministic repository context for AI coding agents.",
    no_args_is_help=True,
)

app.command("init")(init)
app.command("scan")(scan)
app.command("map")(map_cmd)
app.command("task")(task)
app.command("spec")(spec)
app.command("prompt")(prompt)
app.command("brief")(brief)
app.command("context")(context)
app.command("handoff")(handoff)
app.command("after")(after)
app.command("doctor")(doctor)
app.command("update")(update)
app.add_typer(registry_app, name="registry")
app.add_typer(hermes_app, name="hermes")


if __name__ == "__main__":
    app()
