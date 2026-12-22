"""The booth over HTTP: the screens, and the requests they make.

It listens on this computer only, so the one browser that can reach it is the
kiosk's own. The driver's requests need the driver's PIN as well.
"""

from __future__ import annotations

import asyncio
import io
import json
import logging
import secrets
import time
from pathlib import Path

import segno
from aiohttp import web

from .app import Booth
from .compose import CARDS, LAYOUTS, LOOKS, plan
from .sessions import SessionError, Style

log = logging.getLogger(__name__)

WEB = Path(__file__).parent / "web"
LARGEST_UPLOAD = 12 * 1024 * 1024
TRIES, LOCKED_SECONDS = 5, 60

BOOTH = web.AppKey("booth", Booth)
DRIVER = web.AppKey("driver", "DriverDoor")

routes = web.RouteTableDef()


def create(booth: Booth) -> web.Application:
    app = web.Application(client_max_size=LARGEST_UPLOAD, middlewares=[_answer_mistakes])
    app[BOOTH] = booth
    app[DRIVER] = DriverDoor(booth.config.driver.pin)
    app.add_routes(routes)
    app.router.add_static("/web", WEB)
    app.on_response_prepare.append(_add_headers)
    app.cleanup_ctx.append(_run_booth)
    return app


async def _run_booth(app: web.Application):
    async with app[BOOTH].running():
        yield


@web.middleware
async def _answer_mistakes(request: web.Request, handler) -> web.StreamResponse:
    """Turn a request that can't be carried out into a sentence the screen can show."""
    try:
        return await handler(request)
    except SessionError as error:
        return web.json_response({"error": str(error)}, status=409)
    except FileNotFoundError:
        return web.json_response({"error": "Those photos have been erased. Please start again."}, status=409)
    except (KeyError, TypeError, ValueError) as error:
        log.info("bad request to %s: %r", request.path, error)
        return web.json_response({"error": "The booth did not understand that."}, status=400)


async def _add_headers(request: web.Request, response: web.StreamResponse) -> None:
    response.headers["Content-Security-Policy"] = "default-src 'self'; img-src 'self' blob:; media-src 'self' blob:"
    response.headers["X-Content-Type-Options"] = "nosniff"
    # Photos must not end up in the browser's cache, nor old screens outlive an update.
    response.headers.setdefault("Cache-Control", "no-store" if request.path.startswith("/api/") else "no-cache")


# -- the screens ----------------------------------------------------------------

@routes.get("/")
async def index(request: web.Request) -> web.FileResponse:
    return web.FileResponse(WEB / "index.html")


@routes.get("/api/booth")
async def about(request: web.Request) -> web.Response:
    booth, config = request.app[BOOTH], request.app[BOOTH].config
    return web.json_response({
        "name": config.business.name,
        "price": config.business.price,
        "pay_label": config.business.pay_label if config.business.pay_url else None,
        "layouts": [{"id": layout.id, "name": layout.name, "about": layout.about, "shots": layout.shots,
                     "landscape": layout.landscape, "ratio": plan(layout, booth.media).ratio}
                    for layout in LAYOUTS.values()],
        "looks": [{"id": key, "name": name} for key, name in LOOKS.items()],
        "cards": [{"id": key, "name": name} for key, name in CARDS.items()],
        "countdown": config.session.countdown,
        "max_copies": config.session.max_copies,
        "idle_seconds": config.session.idle_seconds,
        "keep_minutes": config.session.keep_minutes,
        "can_shut_down": bool(config.driver.shutdown_command),
    })


@routes.get("/api/samples/{layout}.jpg")
async def sample(request: web.Request) -> web.Response:
    booth = request.app[BOOTH]
    picture = (await asyncio.to_thread(lambda: booth.samples)).get(request.match_info["layout"])
    if picture is None:
        raise web.HTTPNotFound
    out = io.BytesIO()
    picture.save(out, "JPEG", quality=88)
    return web.Response(body=out.getvalue(), content_type="image/jpeg")


@routes.get("/api/pay.svg")
async def pay_code(request: web.Request) -> web.Response:
    url = request.app[BOOTH].config.business.pay_url
    if not url:
        raise web.HTTPNotFound
    out = io.BytesIO()
    segno.make(url, error="m").save(out, kind="svg", scale=10, border=2, dark="#15161A", light="#FFFFFF")
    return web.Response(body=out.getvalue(), content_type="image/svg+xml")


@routes.get("/api/events")
async def events(request: web.Request) -> web.StreamResponse:
    response = web.StreamResponse(headers={"Content-Type": "text/event-stream"})
    await response.prepare(request)
    try:
        await response.write(b"retry: 1000\n\n")  # come back within a second if the booth restarts
        async for status in request.app[BOOTH].updates():
            if request.transport is None:
                break  # the screen has gone
            await response.write(b": still here\n\n" if status is None else f"data: {json.dumps(status)}\n\n".encode())
    except ConnectionError:
        pass  # it went while we were writing
    return response


@routes.get("/api/screens")
async def screens(request: web.Request) -> web.Response:
    """How many screens are listening. With none, the kiosk restarts its browser."""
    return web.Response(text=str(request.app[BOOTH].screens))


# -- passengers -----------------------------------------------------------------

@routes.post("/api/sessions")
async def start_session(request: web.Request) -> web.Response:
    booth = request.app[BOOTH]
    if booth.closed:
        raise SessionError(booth.closed["title"])
    session = booth.sessions.start((await request.json())["layout"])
    return web.json_response({"id": session.id}, status=201)


@routes.put("/api/sessions/{id}/shots/{number:\\d+}")
async def add_shot(request: web.Request) -> web.Response:
    sessions = request.app[BOOTH].sessions
    session = sessions.get(request.match_info["id"])
    await asyncio.to_thread(sessions.add_shot, session, int(request.match_info["number"]), await request.read())
    return web.Response(status=204)


@routes.get("/api/sessions/{id}/preview.jpg")
async def preview(request: web.Request) -> web.Response:
    sessions = request.app[BOOTH].sessions
    session = sessions.get(request.match_info["id"])
    wanted = request.query
    style = Style(wanted["look"], wanted["card"], wanted.get("brighter") == "true")
    body = await asyncio.to_thread(sessions.preview, session, style)
    return web.Response(body=body, content_type="image/jpeg")


@routes.post("/api/sessions/{id}/print")
async def print_session(request: web.Request) -> web.Response:
    wanted = await request.json()
    style = Style(wanted["look"], wanted["card"], wanted.get("brighter") is True)
    job = await request.app[BOOTH].print_session(request.match_info["id"], style, int(wanted["copies"]))
    return web.json_response({"job": job.id}, status=201)


@routes.post("/api/sessions/{id}/touch")
async def touch_session(request: web.Request) -> web.Response:
    request.app[BOOTH].sessions.get(request.match_info["id"])
    return web.Response(status=204)


@routes.delete("/api/sessions/{id}")
async def erase_session(request: web.Request) -> web.Response:
    request.app[BOOTH].sessions.end(request.match_info["id"])
    return web.Response(status=204)


@routes.post("/api/light")
async def light(request: web.Request) -> web.Response:
    request.app[BOOTH].light.turn(bool((await request.json())["on"]))
    return web.Response(status=204)


# -- the driver -----------------------------------------------------------------

class DriverDoor:
    """Lets the driver in with a PIN, and keeps bored passengers from guessing it."""

    def __init__(self, pin: str) -> None:
        self._pin = pin
        self._token = secrets.token_hex(16)
        self._wrong = 0
        self._locked_until = 0.0

    def enter(self, pin: str) -> str:
        wait = self._locked_until - time.monotonic()
        if wait > 0:
            raise web.HTTPTooManyRequests(text=json.dumps({"error": f"Too many tries. Wait {round(wait) + 1} seconds."}),
                                          content_type="application/json")
        if not secrets.compare_digest(pin.encode(), self._pin.encode()):
            self._wrong += 1
            if self._wrong >= TRIES:
                self._wrong, self._locked_until = 0, time.monotonic() + LOCKED_SECONDS
            raise web.HTTPForbidden(text=json.dumps({"error": "That is not the PIN."}), content_type="application/json")
        self._wrong = 0
        return self._token

    def check(self, request: web.Request) -> None:
        given = request.headers.get("Authorization", "").removeprefix("Bearer ")
        if not secrets.compare_digest(given.encode(), self._token.encode()):
            raise web.HTTPUnauthorized(text=json.dumps({"error": "Enter the PIN again."}), content_type="application/json")


@routes.post("/api/driver/login")
async def driver_login(request: web.Request) -> web.Response:
    token = request.app[DRIVER].enter(str((await request.json())["pin"]))
    return web.json_response({"token": token})


def _for_driver(path: str, method=routes.post):
    """A request only the driver may make. The answer is always the driver's screen, brought up to date."""
    def wrap(handler):
        @method(path)
        async def checked(request: web.Request) -> web.Response:
            request.app[DRIVER].check(request)
            await handler(request.app[BOOTH], request)
            return web.json_response(request.app[BOOTH].driver_status())
        return checked
    return wrap


@_for_driver("/api/driver", routes.get)
async def driver_status(booth: Booth, request: web.Request) -> None:
    pass


@_for_driver("/api/driver/supplies")
async def driver_supplies(booth: Booth, request: web.Request) -> None:
    given = await request.json()
    if given["supply"] not in ("paper", "ink") or not 0 <= int(given.get("left", 0)) <= 1000:
        raise ValueError(given)
    await booth.queue.refilled(given["supply"], int(given["left"]) if "left" in given else None)
    booth.changed()


@_for_driver("/api/driver/fixed")
async def driver_fixed(booth: Booth, request: web.Request) -> None:
    await booth.queue.fixed()
    booth.changed()


@_for_driver("/api/driver/pause")
async def driver_pause(booth: Booth, request: web.Request) -> None:
    booth.pause(bool((await request.json())["paused"]))


@_for_driver("/api/driver/test-sheet")
async def driver_test_sheet(booth: Booth, request: web.Request) -> None:
    booth.print_test_sheet()


@_for_driver("/api/driver/jobs/{id}/{action:cancel|reprint}")
async def driver_job(booth: Booth, request: web.Request) -> None:
    job = booth.store.job(request.match_info["id"])
    if job is None:
        raise SessionError("There is no such print.")
    if request.match_info["action"] == "cancel":
        await booth.queue.cancel(job)
    elif not booth.queue.reprint(job):
        raise SessionError("That picture has been erased.")
    booth.changed()


@_for_driver("/api/driver/shutdown")
async def driver_shutdown(booth: Booth, request: web.Request) -> None:
    command = booth.config.driver.shutdown_command
    if not command:
        raise SessionError("Shutting down from here is not set up.")
    log.info("shutting down at the driver's request")
    process = await asyncio.create_subprocess_exec(*command)
    if await process.wait():
        raise SessionError("The booth computer refused to shut down.")
