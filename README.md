# Backseat Booth

A photo booth for the back seat of a car. Passengers take photos, look at them, retake any they don't like, and hold a real print before the ride is over.

![Two passengers take three photos, retake one and print a pair of photo strips](docs/images/walkthrough.gif)

A small computer with a touchscreen hangs on the front passenger's headrest, and a photo printer sits between the front seats. They are joined by cables, so the booth needs no internet, no phone, no app and no account.

| | |
|---|---|
| Parts for one car | About $937 |
| One print | About 37 cents, for a photo postcard or a pair of photo strips |
| Time to print | 1 to 2 minutes, and passengers can take more photos meanwhile |
| Power | The car's 12 V socket, plus a battery for several hours without it |

## Try it on a laptop first

The whole booth runs on a laptop with a webcam, so you can try it before buying anything. It saves each print as a picture instead of sending it to a printer, and takes a minute over it, as the real one would. You need [Python](https://www.python.org/downloads/) 3.11 or newer.

```bash
git clone https://github.com/RajdeepSah/PhotoBooth.git
```

```bash
cd PhotoBooth
```

```bash
python3 -m venv .venv && . .venv/bin/activate && pip install -e .
```

```bash
booth serve --open
```

Finished prints appear in the folder `data/prints`. To see the driver's screen, hold the yellow roof sign for two seconds and enter 0000.

This was tested on Linux. A Mac should behave the same but hasn't been tried. Nor has Windows, where the third step is `py -m venv .venv`, then `.venv\Scripts\activate`, then `pip install -e .`

## How it connects

![Wiring: the car's 12 V socket charges a power station, which feeds the Raspberry Pi and the printer. The Raspberry Pi runs the display, camera, light, GPS receiver and printer over cables.](docs/images/wiring.svg)

## Build one

1. [Hardware and costs](docs/hardware.md): every part, its price and why it was chosen, what a print costs, and a cheaper way to start.
2. [Build guide](docs/build.md): putting it together, setting it up, fitting it in the car, and the road test.
3. [Running the booth](docs/running.md): the daily routine, the driver's screen, fixing problems, safety and privacy.
4. [How it works](docs/how-it-works.md): what happens at every step and when something goes wrong, and why it is built this way.

## What has been tested, and what hasn't

The software is finished and has been run from end to end. No physical part has been tried yet, so treat the first car as the prototype that proves the hardware.

| Tested by running it | Still needs the real parts |
|---|---|
| Taking, previewing, retaking, printing and reprinting, in a real browser with a stand-in camera | The Raspberry Pi with its display, camera and light |
| Printing through the CP1500's real driver, with a program standing in for the printer | A real CP1500: its colors, trimming and speed |
| Running out of paper or ink, jams, a printer that is switched off, and crashes in the middle of a print, without losing a print or printing one twice | Printing while the car is moving |
| The installer, from an empty system to a running booth that recovers from a power cut. This was the Raspberry Pi's own system, Debian 13 with their packages, but on a PC | Heat, vibration and hours on battery |

The [build guide](docs/build.md) ends with the checks for the right-hand column.

## Working on the code

```bash
pip install -e '.[dev]' && npm install --no-save playwright && npx playwright install chromium
```

```bash
python -m pytest -n 4
```

```bash
node --test tests/browser/*.test.mjs
```

The tests that print through the real driver need Linux with CUPS and Gutenprint 5.3.5, and are skipped without them. [How it works](docs/how-it-works.md#where-things-are-in-the-code) has a map of the code.
