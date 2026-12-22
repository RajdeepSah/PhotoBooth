# Running the booth

## Every day

**Before the first ride**

1. Turn on the power station and its AC output. The booth starts by itself.
2. Press the printer's power button. It doesn't come on by itself.
3. Hold the yellow roof sign for two seconds, enter your PIN, and check the paper and ink.
4. Wipe the camera and the screen, open the camera's shutter, and tug the mount and straps.

**At the end of the day**

1. On the driver's screen tap **Shut down**, and wait until the screen is dark.
2. Turn off the printer and the power station's AC output.
3. In very hot or freezing weather, take the printer, the paper and the power station indoors. Canon says to keep the printer below 40 °C (104 °F), and the power station can't charge below 0 °C (32 °F) or above 45 °C (113 °F).

If the power goes off without shutting down, nothing breaks. Photos that hadn't printed yet are gone, and the counts are right.

## The driver's screen

![The driver's screen, showing a paper jam with what to do about it, the paper and ink left, today's prints and the clock](images/driver.jpg)

Hold the yellow roof sign for two seconds and enter your PIN. Five wrong tries lock it for a minute. **Use it only while parked.**

- **Trouble** appears at the top, with what to do. Tap **It's fixed** afterwards and waiting prints carry on.
- **Paper and ink** count down with every sheet. Tap **I refilled the paper** or **I changed the ink** each time you do. A cassette holds 18 sheets and an ink cartridge makes 54 prints, so every third refill needs new ink. When either runs low the start screen says how many prints are left, and the booth never promises a print it can't make.
- **Close the booth** shows passengers that it is taking a break. Use it on rides that want quiet.
- **Recent prints** can be printed again for 10 minutes, or canceled while they wait.
- **Print a test sheet** checks color and centering.

## When something is wrong

The driver's screen explains everything to do with the printer. These are the other cases:

| What you see | What to do |
|---|---|
| The screen is dark | Check that the power station has charge and its AC output is on. Then press the small power button on the Raspberry Pi |
| The screen is frozen | Wait 20 seconds, it restarts itself. If it doesn't, turn the AC output off and on |
| "The camera is unplugged" | Plug its USB cable back in |
| The camera's picture is black | Open its shutter |
| "The printer is switched off", but you left it on | It has fallen asleep. Press its power button, then set **Power Saving** to **Off** in its menu |
| Prints look yellow | Set `blue = 1.05` in the settings, then print a test sheet |
| Prints have a wider edge on one side | Change `shift_right` or `shift_down` in the settings |
| The date on prints is wrong | Join your home Wi-Fi once so the clock corrects itself, and check the clock battery |
| You forgot the PIN | From a laptop on the same Wi-Fi, run the command below |
| Anything else | Run `booth doctor` the same way. It checks each part and says what is wrong |

```bash
sudo grep pin /etc/backseat-booth/booth.toml
```

**A broken printer** doesn't stop the business. Plug in the spare and switch it on, and the prints that were waiting come out of it. Then tap **I refilled the paper** and **I changed the ink** if it was full.

**New versions** keep your settings and counts:

```bash
cd ~/PhotoBooth && git pull && sudo deploy/install.sh
```

## Safety

- The booth is for the back seat. The driver never touches it while driving.
- Passengers stay buckled. The camera sees the whole seat, so nobody has to lean out of a belt, and the screen says so.
- Everything stays strapped down, and out of the way of airbags.
- The booth must not take up a seat or a belt that your license or platform requires. [Uber asks for five factory seats with belts](https://www.uber.com/us/en/drive/boston/vehicle-requirements/) in most cars.

## Privacy

You can tell passengers this, because it is how the booth is built:

- The camera is off until someone taps Start. Its shutter can be closed by hand as well.
- Photos are kept in the booth's working memory, never on its memory card. They are erased 10 minutes after printing, or about a minute after someone walks away without printing. After that nobody can get them back, not even you.
- The booth never goes online to run, and has no account. It does no face recognition.
- The GPS receiver, if fitted, is used only for speed.

It does keep counts: how many prints, of which kind, and when.

**Destroy used ink cartridges.** A printer of this kind [leaves a negative of every photo on its ink ribbon](https://en.wikipedia.org/wiki/File:Dye_sublimation_printing_insecurity.jpg). Pull the ribbon out and cut it up before you throw a cartridge away.

If you'd like to show off photos, ask the people in them first. Ride platforms [forbid sharing pictures of riders without consent](https://www.dashcaminsight.com/uber-lyft-dash-cam-policy-2026/).

## Before you charge money

This isn't legal advice, just the questions to settle first:

- **Your ride platform.** Older articles say [Uber tolerates drivers selling things and Lyft discourages it](https://sidehustles.com/can-uber-drivers-sell-products/). No current official rule turned up, so ask driver support in writing. Taxis and limousines have their local licensing office to ask.
- **Your insurer.** Tell them about the equipment and the side business.
- **Sales tax and a business license.** Selling prints usually counts as retail.
- **Patents.** A US patent on [a photo booth in a vehicle](https://patents.google.com/patent/US9063396B2/en) is listed as lapsed since 2023. If you plan to grow beyond your own car, have a professional confirm that.
