"""Runs a booth for the browser tests, with a printer that breaks on command.

Lines on standard input: a fault's name, such as "no_paper", breaks the printer;
"mend" puts it right; "speed 2" makes each sheet take two seconds.
"""

import asyncio
import logging
import sys

from aiohttp import web

from booth import config, faults, server
from booth.app import Booth, make_printer

FAULTS = {fault.code: fault for fault in vars(faults).values() if isinstance(fault, faults.Fault)}


async def main(folder: str, port: int, idle_seconds: int, sheet_seconds: int) -> None:
    settings = config.parse({
        "business": {"name": "Backseat Booth", "price": "$5 a print", "pay_url": "https://example.com/tip"},
        "session": {"countdown": 1, "idle_seconds": idle_seconds},
        "printer": {"sheet_seconds": sheet_seconds},
        "driver": {"pin": "2468", "shutdown_command": ["true"]},
        "storage": {"photos": f"{folder}/photos", "data": f"{folder}/data"},
        "server": {"port": port},
    })
    printer = make_printer(settings)
    runner = web.AppRunner(server.create(Booth(settings, printer)))
    await runner.setup()
    await web.TCPSite(runner, "127.0.0.1", port).start()
    print("ready", flush=True)

    reader = asyncio.StreamReader()
    await asyncio.get_running_loop().connect_read_pipe(lambda: asyncio.StreamReaderProtocol(reader), sys.stdin)
    while line := (await reader.readline()).decode().split():
        if line[0] == "speed":
            printer.sheet_seconds = float(line[1])
        else:
            printer.fault = None if line[0] == "mend" else FAULTS[line[0]]
        print("done", flush=True)
    await runner.cleanup()


logging.basicConfig(level=logging.WARNING)
asyncio.run(main(sys.argv[1], *map(int, sys.argv[2:])))
