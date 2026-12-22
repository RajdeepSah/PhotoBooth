"""The booth over HTTP, as the screens use it."""

import asyncio
import io
import json

import pytest
from aiohttp.test_utils import TestClient, TestServer
from conftest import until
from PIL import Image, ImageChops, ImageStat

from booth import app, faults, server
from booth.app import Booth
from booth.media import MEDIA

pytestmark = pytest.mark.usefixtures("quick_polls")


def jpeg(colour="teal", size=(1920, 1080), kind="JPEG"):
    out = io.BytesIO()
    Image.new("RGB", size, colour).save(out, kind)
    return out.getvalue()


class Browser:
    """The kiosk's side of the conversation."""

    def __init__(self, http, booth, printer, folder):
        self.http, self.booth, self.printer, self.folder = http, booth, printer, folder
        self.token = ""

    async def ask(self, method, path, body=None, *, expect=200):
        kind = {"data": body} if isinstance(body, bytes) else {"json": body} if body is not None else {}
        async with self.http.request(method, f"/api/{path}", headers={"Authorization": f"Bearer {self.token}"}, **kind) as reply:
            raw = await reply.read()
            assert reply.status == expect, raw[:200]
            return json.loads(raw) if reply.content_type == "application/json" else raw

    async def shoot(self, layout="postcard", colours=("teal", "coral", "gold", "navy")):
        session = (await self.ask("POST", "sessions", {"layout": layout}, expect=201))["id"]
        shots = {"strip": 3, "postcard": 1, "grid": 4}[layout]
        for number, colour in zip(range(1, shots + 1), colours):
            await self.ask("PUT", f"sessions/{session}/shots/{number}", jpeg(colour), expect=204)
        return session

    async def print(self, session, expect=201, **changes):
        wanted = {"look": "colour", "card": "white", "copies": 1, **changes}
        return await self.ask("POST", f"sessions/{session}/print", wanted, expect=expect)

    async def log_in(self):
        self.token = (await self.ask("POST", "driver/login", {"pin": "2468"}))["token"]

    def printed(self):
        return sorted(self.printer.output.iterdir())

    def photos_held(self):
        return [path for path in (self.folder / "photos").rglob("*") if path.is_file()]


@pytest.fixture
async def open_browser(tmp_path, simulated, make_config):
    clients = []

    async def make(**sections):
        config = make_config(**{
            "driver": {"pin": "2468"},
            "storage": {"photos": str(tmp_path / "photos"), "data": str(tmp_path / "data")}, **sections})
        booth = Booth(config, simulated)
        http = TestClient(TestServer(server.create(booth)))
        clients.append(http)
        await http.start_server()
        return Browser(http, booth, simulated, tmp_path)
    yield make
    for http in clients:
        await http.close()


@pytest.fixture
async def browser(open_browser):
    return await open_browser()


async def test_what_passengers_approve_is_what_prints(browser):
    session = await browser.shoot("grid")
    preview = Image.open(io.BytesIO(await browser.ask("GET", f"sessions/{session}/preview.jpg?look=warm&card=black&brighter=true")))
    await browser.print(session, look="warm", card="black", brighter=True)
    await until(browser.printed)
    sheet = Image.open(browser.printed()[0])
    media = MEDIA["selphy-postcard"]
    assert sheet.size == media.size
    seen = sheet.crop((media.trim_x, media.trim_y, media.width - media.trim_x, media.height - media.trim_y))
    seen = seen.transpose(Image.Transpose.ROTATE_270).resize(preview.size)
    assert max(ImageStat.Stat(ImageChops.difference(seen, preview)).mean) < 3


async def test_a_retake_replaces_only_that_photo(browser):
    session = await browser.shoot("strip", ("red", "red", "red"))
    look = f"sessions/{session}/preview.jpg?look=colour&card=white"
    await browser.ask("PUT", f"sessions/{session}/shots/2", jpeg("blue"), expect=204)
    preview = Image.open(io.BytesIO(await browser.ask("GET", look)))
    column = [preview.getpixel((preview.width // 4, round(preview.height * at))) for at in (0.14, 0.41, 0.67)]
    assert ["blue" if blue > red else "red" for red, _, blue in column] == ["red", "blue", "red"]
    assert len(browser.photos_held()) == 3


async def test_photos_are_gone_once_printed_and_the_print_follows(open_browser):
    browser = await open_browser(session={"keep_minutes": 0})
    session = await browser.shoot("strip")
    assert len(browser.photos_held()) == 3
    await browser.print(session)
    assert len(browser.photos_held()) <= 1  # only the finished sheet, for the printer
    await until(lambda: browser.printed() and not browser.photos_held())
    await browser.ask("GET", f"sessions/{session}/preview.jpg?look=colour&card=white", expect=409)


async def test_starting_again_erases_the_people_before(browser):
    first = await browser.shoot("strip")
    await browser.shoot("postcard")
    assert len(browser.photos_held()) == 1
    await browser.ask("DELETE", f"sessions/{first}", expect=204)  # a late goodbye from the old screen
    assert len(browser.photos_held()) == 1


async def test_photos_left_by_a_crash_are_erased_at_the_next_start(open_browser):
    before = await open_browser()
    await before.shoot("strip")
    after = await open_browser()
    assert after.photos_held() == []


async def test_a_double_tap_on_print_prints_once(browser):
    session = await browser.shoot()
    taps = await asyncio.gather(*(browser.http.post(f"/api/sessions/{session}/print", json={"look": "colour", "card": "white", "copies": 1})
                                  for _ in range(3)))
    assert sorted(tap.status for tap in taps) == [201, 409, 409]
    await until(browser.printed)
    await asyncio.sleep(0.2)
    assert len(browser.printed()) == 1


@pytest.mark.parametrize("photo", [b"", b"not a photo", jpeg()[:900], jpeg(size=(9000, 9000), kind="PNG")])
async def test_a_bad_photo_is_refused(browser, photo):
    session = (await browser.ask("POST", "sessions", {"layout": "postcard"}, expect=201))["id"]
    assert "photo" in (await browser.ask("PUT", f"sessions/{session}/shots/1", photo, expect=409))["error"]
    assert browser.photos_held() == []


async def test_nonsense_gets_an_answer_not_a_crash(browser):
    await browser.ask("POST", "sessions", {"layout": "poster"}, expect=409)
    await browser.ask("POST", "sessions", {}, expect=400)
    await browser.ask("POST", "sessions", b"{", expect=400)
    session = (await browser.ask("POST", "sessions", {"layout": "strip"}, expect=201))["id"]
    await browser.ask("PUT", f"sessions/{session}/shots/9", jpeg(), expect=409)
    await browser.ask("GET", f"sessions/{session}/preview.jpg?look=colour&card=white", expect=409)  # no photos yet
    await browser.ask("GET", f"sessions/{session}/preview.jpg", expect=400)
    await browser.print(session, look="sepia", expect=409)
    await browser.print(session, copies="two", expect=400)


async def test_no_more_prints_are_promised_than_there_is_paper(open_browser):
    browser = await open_browser(stock={"paper": 2, "low": 1})
    session = await browser.shoot()
    assert "2 of these" in (await browser.print(session, copies=3, expect=409))["error"]
    await browser.print(session, copies=2)
    assert "out of paper" in (await browser.ask("POST", "sessions", {"layout": "strip"}, expect=409))["error"]


async def test_the_screen_hears_about_changes(browser):
    async with browser.http.get("/api/events") as events:
        async def closed():
            async for line in events.content:
                if line.startswith(b"data: "):
                    return json.loads(line[6:])["closed"]
        assert await closed() is None
        assert await browser.ask("GET", "screens") == b"1"
        browser.printer.fault = faults.PAPER_JAM
        assert (await closed())["title"] == "The paper is stuck"


async def test_a_screen_that_dies_is_noticed(browser, monkeypatch):
    monkeypatch.setattr(app, "HEARTBEAT", 0.05)
    reader, writer = await asyncio.open_connection("127.0.0.1", browser.http.port)
    writer.write(b"GET /api/events HTTP/1.1\r\nHost: booth\r\n\r\n")
    await reader.readuntil(b"data: ")
    assert browser.booth.screens == 1
    writer.transport.abort()
    await until(lambda: browser.booth.screens == 0)


async def test_the_drivers_requests_need_the_pin(browser):
    for method, path in (("GET", "driver"), ("POST", "driver/fixed"), ("POST", "driver/supplies"), ("POST", "driver/pause"),
                         ("POST", "driver/test-sheet"), ("POST", "driver/jobs/x/cancel"), ("POST", "driver/shutdown")):
        await browser.ask(method, path, {} if method == "POST" else None, expect=401)
    for _ in range(server.TRIES):
        await browser.ask("POST", "driver/login", {"pin": "0000"}, expect=403)
    await browser.ask("POST", "driver/login", {"pin": "2468"}, expect=429)


async def test_the_driver_sets_the_booth_right(browser):
    await browser.log_in()
    browser.printer.fault = faults.NO_PAPER
    await until(lambda: browser.booth.queue.fault)
    status = await browser.ask("GET", "driver")
    assert status["fault"]["title"] == "The booth is out of paper"
    assert status["supplies"][0]["left"] == 0
    status = await browser.ask("POST", "driver/supplies", {"supply": "paper"})
    assert status["fault"] is None
    assert status["supplies"][0]["left"] == 18
    status = await browser.ask("POST", "driver/supplies", {"supply": "ink", "left": 30})
    assert status["supplies"][1]["left"] == 30
    await browser.ask("POST", "driver/supplies", {"supply": "snacks"}, expect=400)


async def test_closing_the_booth_outlasts_a_restart(open_browser):
    before = await open_browser()
    await before.log_in()
    assert (await before.ask("POST", "driver/pause", {"paused": True}))["paused"]
    after = await open_browser()
    await after.ask("POST", "sessions", {"layout": "strip"}, expect=409)


async def test_the_test_sheet_prints_even_when_the_booth_is_closed(browser):
    await browser.log_in()
    await browser.ask("POST", "driver/pause", {"paused": True})
    await browser.ask("POST", "driver/test-sheet")
    await until(browser.printed)
    assert Image.open(browser.printed()[0]).size == MEDIA["selphy-postcard"].size


async def test_reprinting_and_cancelling(browser):
    await browser.log_in()
    job = (await browser.print(await browser.shoot()))["job"]
    await until(browser.printed)
    status = await until_job(browser, job, "done")
    assert status["can_reprint"]
    await browser.ask("POST", f"driver/jobs/{job}/reprint")
    await until(lambda: len(browser.printed()) == 2)
    browser.printer.sheet_seconds = 30
    slow = (await browser.print(await browser.shoot()))["job"]
    await browser.ask("POST", f"driver/jobs/{slow}/cancel")
    assert (await until_job(browser, slow, "cancelled"))["printed"] == 0
    await browser.ask("POST", "driver/jobs/missing/cancel", expect=409)


async def until_job(browser, job_id, state):
    while True:
        job = next(job for job in (await browser.ask("GET", "driver"))["jobs"] if job["id"] == job_id)
        if job["state"] == state:
            return job
        await asyncio.sleep(0.01)


async def test_shutting_down(open_browser, tmp_path):
    proof = tmp_path / "off"
    browser = await open_browser(driver={"pin": "2468", "shutdown_command": ["touch", str(proof)]})
    assert (await browser.ask("GET", "booth"))["can_shut_down"]
    await browser.log_in()
    await browser.ask("POST", "driver/shutdown")
    assert proof.exists()


async def test_pages_are_locked_down_and_photos_never_cached(browser):
    page = await browser.http.get("/")
    assert page.status == 200
    assert "default-src 'self'" in page.headers["Content-Security-Policy"]
    session = await browser.shoot()
    preview = await browser.http.get(f"/api/sessions/{session}/preview.jpg?look=colour&card=white")
    assert preview.headers["Cache-Control"] == "no-store"
    assert (await browser.http.get("/web/../config.py")).status == 404


async def test_samples_and_the_pay_code(open_browser):
    browser = await open_browser(business={"name": "Night Cab", "pay_url": "https://example.com/tip"})
    about = await browser.ask("GET", "booth")
    assert about["name"] == "Night Cab" and about["pay_label"]
    for layout in about["layouts"]:
        sample = Image.open(io.BytesIO(await browser.ask("GET", f"samples/{layout['id']}.jpg")))
        assert (sample.width > sample.height) == layout["landscape"]
    assert (await browser.ask("GET", "pay.svg")).startswith(b"<?xml")
    await browser.ask("GET", "samples/none.jpg", expect=404)
