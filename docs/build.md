# Build guide

Do the first five steps at a table. Move the booth to the car only once it prints reliably there.

You need the [parts](hardware.md), a USB keyboard and mouse, a computer that can write memory cards, a small screwdriver, a wire cutter, double-sided foam tape and hook-and-loop strips.

## 1. Write the memory card

1. Install [Raspberry Pi Imager](https://www.raspberrypi.com/software/) on your computer and put the memory card in.
2. Choose **Raspberry Pi 5**, then **Raspberry Pi OS (64-bit)**, the first one listed and not one marked "Legacy", then your card.
3. When it offers to change the settings, set the computer's name to `booth`, choose a user name and password, enter your home Wi-Fi, and turn on SSH with password login. SSH lets you manage the finished booth from a laptop.
4. Write the card and put it in the Pi.

## 2. Put the head unit together

![Wiring: the car's 12 V socket charges a power station, which feeds the Raspberry Pi and the printer. The Raspberry Pi runs the display, camera, light, GPS receiver and printer over cables.](images/wiring.svg)

Keep the power off until everything is connected.

1. **Cooler.** Press it onto the Pi and plug its lead into the socket marked FAN.
2. **Clock battery.** Plug it into the socket marked J5. Use only the rechargeable ML-2020 made for this. An ordinary coin cell must never be charged.
3. **Display.** Push the ribbon cable into one of the Pi's two sockets marked CAM/DISP. Then connect the display's power lead to the Pi's row of pins, with the **red wire on pin 2** and the **black wire on pin 6**. Its plug covers pin 4 between them, which is right. The wrong way around can damage the display.
4. **Case and mount.** Close the case and screw the headrest mount to its four rear holes.
5. **Camera.** Fix the webcam at the top center of the display with its clip and foam tape, and plug it into the Pi. Open its shutter.
6. **Light.** Cut the LED strip to 12 to 16 inches at one of its marks, and stick it along the top edge just under the camera. Cut through the USB cable that came with it and join the ends through the switch board:

| From | To |
|---|---|
| USB plug, red wire | Switch board, VIN + |
| USB plug, black wire | Switch board, VIN − |
| Switch board, OUT + | LED strip, + |
| Switch board, OUT − | LED strip, − |
| Pi, pin 12 | Switch board, TRIG or PWM |
| Pi, pin 14 | Switch board, GND |

Then plug it into the Pi. Don't fit a longer strip: the Pi's four USB ports share 1.6 amps, and the camera needs some of that.

![The Raspberry Pi's pins: the display's red wire goes on pin 2 and its black wire on pin 6, and the light's switch board on pins 12 and 14. Pin 2 is the outer pin at the end farthest from the USB sockets.](images/pins.svg)

Count along the outer edge of the board from the end farthest from the USB sockets: pins 2, 6, 12 and 14 are the first, third, sixth and seventh.

## 3. Install the booth

1. Connect the keyboard and mouse. Put the Pi's supply in a wall outlet and plug it in. It starts by itself.
2. The picture starts out upright. Open the main menu, then **Preferences**, then the screen settings (**Control Centre** and **Screens**, or **Screen Configuration** in older versions). Right-click the display, choose **Orientation**, pick the one that suits how it is mounted, and apply it. The booth works either way up, but sideways is better for groups.
3. Open a terminal and run these one at a time:

```bash
sudo apt install -y git
```

```bash
git clone https://github.com/RajdeepSah/PhotoBooth.git
```

```bash
sudo PhotoBooth/deploy/install.sh
```

The last one installs everything, including the printer's driver, and ends by showing your **driver PIN**. Write it down.

4. Let the Pi charge its clock battery. Skip this if you fitted any other kind of battery.

```bash
echo 'dtparam=rtc_bbat_vchg=3000000' | sudo tee -a /boot/firmware/config.txt
```

5. Open the settings, and save them with Ctrl + O, Enter, Ctrl + X:

```bash
sudo nano /etc/backseat-booth/booth.toml
```

| Setting | What to put |
|---|---|
| `name` | Your business name. It is printed on every photo |
| `price` | What the start screen should say, such as `"$5 a print"` |
| `pay_url` | Your Venmo, Cash App or PayPal link. Passengers see it as a code to scan once their print is ready |
| `driver` under `[light]` | `"gpio"`, now that the light is wired up |

The file explains every other setting. If you mistype one, the booth says which.

6. Restart. The booth opens by itself, now and every time the power comes on.

```bash
sudo reboot
```

From now on you can reach it from a laptop on the same Wi-Fi, with the user name you chose:

```bash
ssh YOUR-USER-NAME@booth.local
```

## 4. Set up the printer and the power station

1. **Printer.** Load 18 sheets, glossy side up, and the ink cartridge. Turn the printer on. In its own menu find **Power Saving** and set it to **Off**, or it will fall asleep between passengers. Connect it to the Pi by USB. The booth finds it by itself.
2. **Power station.** In EcoFlow's phone app, set the AC output's timeout to **Never**. Otherwise it may decide that the booth uses too little power and switch it off.
3. Plug the extension cord into the power station and both adapters into the cord. Turn on the AC output.

## 5. Prove it at the table

Run the booth's own check:

```bash
booth doctor
```

Every line should start with `ok`. Any other line says what to do.

Then work through this list. To open the driver's screen, hold the yellow roof sign for two seconds and enter your PIN.

- [ ] **Test sheet.** Tap **Print a test sheet**. If its grays look yellow, set `blue = 1.05` in the settings and print another. If one edge is wider than the other, change `shift_right` or `shift_down`.
- [ ] **Four in a row.** Take photo strips and print 4 copies. All four should come out without anyone touching anything.
- [ ] **Out of paper.** Leave one sheet in the cassette and print 2 copies. The booth should say it is out of paper. Refill it, tap **I refilled the paper**, and the second print should come out.
- [ ] **Printer off.** Switch the printer off in the middle of a print and on again. The print should start over by itself.
- [ ] **Power cut.** Turn off the power station's AC output in the middle of a print, then turn it on and press the printer's power button. The booth should come back by itself. That one photo is gone, because photos are never saved to the memory card.
- [ ] **Photos after dark.** Turn off the room's lights. The LED strip should come on with the camera and light everyone's face.

After changing settings, restart the booth's program:

```bash
sudo systemctl restart backseat-booth
```

## 6. Fit it in the car

![Seen from above: the head unit on the front passenger's headrest, the printer between the front seats, and the power station on the floor in front of the front passenger](images/car.svg)

- **Head unit.** Clamp the mount to the posts of the front passenger's headrest and turn it toward the middle of the back seat. Sit in the driver's seat and check that you still see the whole rear window in the mirror.
- **Printer.** Put it on the foam in its tray, level, at the back of the center console, with the paper cassette facing the back seat. Strap the tray and the printer down. Paper slides out of the printer's back during a print, so leave 7 inches free on the dash side, and nothing passengers can bump on theirs.
- **Power station.** Stand it on the floor in front of the front passenger, against the console, strapped to the seat's rail. Keep the plugs off the floor, where shoes bring in water. If you carry someone in front, it goes in the trunk, with a longer extension cord.
- **Cables.** Run them along the console with hook-and-loop strips. Keep them clear of the pedals, the seat rails and the doors.
- **Airbags.** Nothing goes on the outer side of a front seat, where its side airbag comes out, or in front of the dashboard airbags.
- **Loose things.** Pull hard on every part. Nothing may come free: [in a crash at 55 mph, 20 pounds hits like 1,000](https://www.shookandstone.com/blog/the-danger-of-loose-articles-in-your-vehicle/).

## 7. Road test

Canon says to keep the printer level and away from strong vibration. Nobody seems to have published how it prints in a moving car, so find out before you charge for it. Have someone else drive.

- [ ] 10 prints with the car parked
- [ ] 10 prints on smooth roads
- [ ] 10 prints on the worst roads you normally drive
- [ ] One full shift on the power station, noting the battery level at the start and the end

Lay the prints side by side and look for bands, colored edges and jams.

- **All good:** you're ready for passengers.
- **Marks only on rough roads:** try thicker foam and make sure the tray doesn't touch hard plastic anywhere.
- **Still marks:** add the GPS receiver. Plug it into the Pi, set `driver = "gps"` under `[motion]` and `hold_while_moving = true` under `[printer]`. The booth then waits for the car to stop before it starts a print, and tells passengers so.
