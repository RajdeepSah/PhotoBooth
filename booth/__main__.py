"""Command line: `booth serve` runs the booth, `booth doctor` checks the kit."""

from __future__ import annotations

import argparse
import logging
import sys
import webbrowser
from pathlib import Path

from aiohttp import web

from . import __version__, config, doctor, server
from .app import Booth


def main() -> int:
    parser = argparse.ArgumentParser(prog="booth", description="A photo booth for the back seat of a car.")
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument("--config", type=Path, metavar="FILE", help="settings file; without one, every default applies")
    commands = parser.add_subparsers(dest="command", required=True)
    serve = commands.add_parser("serve", help="run the booth")
    serve.add_argument("--open", action="store_true", help="open the booth in this computer's browser")
    commands.add_parser("doctor", help="check that everything the booth needs is plugged in and set up")
    arguments = parser.parse_args()
    try:
        settings = config.load(arguments.config)
    except config.ConfigError as error:
        print(f"booth: {error}", file=sys.stderr)
        return 2
    if arguments.command == "doctor":
        return doctor.run(settings)

    logging.basicConfig(level=logging.INFO, format="%(levelname).1s %(name)s: %(message)s")
    logging.getLogger("aiohttp.access").setLevel(logging.WARNING)
    address = f"http://localhost:{settings.server.port}"

    async def opened(app: web.Application) -> None:
        print(f"{settings.business.name} is running at {address}", flush=True)
        if arguments.open:
            webbrowser.open(address)

    app = server.create(Booth(settings))
    app.on_startup.append(opened)
    # The screens never hang up by themselves, so don't wait long for them when stopping.
    web.run_app(app, host=settings.server.host, port=settings.server.port, shutdown_timeout=2, print=None)
    return 0


if __name__ == "__main__":
    sys.exit(main())
