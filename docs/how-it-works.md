# How it works

## What passengers do

| | |
|---|---|
| ![The start screen](images/start.jpg) **1. Start.** The camera is off until someone taps. | ![Three kinds of print to choose from](images/pick.jpg) **2. Pick a print.** Three poses on two matching strips, one big postcard, or four poses on a card. |
| ![A countdown on the yellow sign, right under the camera](images/countdown.jpg) **3. Pose.** The screen turns bright to light up faces, and the LED light comes on. The sign counts down right under the camera, so everyone looks the right way. | ![The finished print beside its three photos, with choices for its look](images/review.jpg) **4. Check, and retake.** Any single photo can be taken again and the others stay. Then choose the look, the card and the number of copies. |
| ![The print filling up with color, one pass at a time](images/printing.jpg) **5. Print.** The picture fills with color as the real one does, with the time left. Passengers can take more photos meanwhile. | ![The finished print with a code to scan](images/ready.jpg) **6. Take it home.** Snap off the paper tabs, and scan the code to pay or tip. |

The preview is made by the same code as the print, so what passengers approve is what they get.

If everyone loses interest, the booth asks "Still there?" after 45 seconds and erases the photos 10 seconds later.

## What happens to a photo

![Inside the Raspberry Pi: the browser takes photos and hands them to the booth program, which lays out the print and passes it to the printer driver one sheet at a time. Photos stay in working memory, and the memory card holds only counts and settings.](images/system.svg)

1. The browser takes a still from the camera, cropped just as the screen shows it, and hands it to the booth program on the same computer.
2. The booth program arranges the photos on a sheet of 1248 × 1872 pixels, exactly what the CP1500 prints. It adds your business name and the date, and a border for the part that falls off the edge of the paper.
3. The sheet goes to the printer driver through Linux's own printing system, CUPS. The driver is Gutenprint 5.3.5, the first version that knows this printer. Raspberry Pi OS comes with an older one, so the installer builds it.
4. The printer slides the paper in and out four times: yellow, magenta, cyan, gloss. The booth asks how it is doing twice a second, and the screen follows along.
5. When the sheet is out, the booth counts it. Ten minutes later it erases the picture.

## When something goes wrong

Every line here was tried with the finished software, with a program standing in for the printer.

| What happens | What the booth does |
|---|---|
| Paper or ink runs out, or paper jams | Tells passengers their photo is safe and tells the driver what to do. Once that is done, it prints exactly what is still missing |
| The printer is switched off, or dies and is swapped for a spare | Waits, then starts that sheet over by itself |
| The booth program crashes in the middle of a print | Is back in about 2 seconds, finds the sheet at the printer, and carries on without losing it or printing it twice |
| The browser crashes | Is back in about 3 seconds, or 15 if the page has frozen |
| The power is cut | Starts by itself when it returns, with the right counts. Photos that hadn't printed are gone, and the driver sees which print was lost |
| The printer turns down the same sheet three times | Closes and asks for the driver, rather than going through the whole stack of paper |
| The light or the GPS receiver breaks | Carries on without it |

## Why it is built this way

**One sheet at a time.** Asking a printer for "four copies" and hoping is simple, until it jams on the third. The booth gives every sheet its own name and looks that name up before sending anything. That is why the counts are exact and why a crash can't cost a passenger their print.

**Photos only in working memory.** It keeps the promise on the start screen without anyone having to remember to delete anything. If the memory card is stolen there are no faces on it, and a power cut has no half-written photos to damage.

**No face recognition.** Laws such as Illinois's [BIPA](https://natlawreview.com/article/data-extracted-photographs-covered-under-bipa) put strict rules on scanning faces, and a photo booth doesn't need it. For the same reason **Brighter** is a button: a computer can't tell a face in shadow from a dark-skinned one, but the person in the photo can.

**Screens in a browser.** The same booth runs on a Raspberry Pi, a mini PC or a laptop, which is how you can try it before buying parts. Nothing is loaded from the internet.

**Little to break.** About 2,300 lines of Python and 1,200 for the screens, on four widely used libraries. There is no database server, no cloud and no build step.

The reasons for the hardware are in [Hardware and costs](hardware.md#what-was-considered-instead).

## Where things are in the code

| Folder or file | What it does |
|---|---|
| `booth/web/` | The screens: one small file each in `js/screens/`, the look in `booth.css` |
| `booth/server.py`, `booth/app.py` | What the screens can ask for, and the booth behind it |
| `booth/sessions.py` | One group's photos, from the first shot until they are erased |
| `booth/compose.py`, `booth/media.py` | Lays out the prints. Add a new design or paper size here |
| `booth/printing/` | The print queue, the connection to CUPS, and the pretend printer for trying things out |
| `booth/faults.py` | Every printer problem, in words for passengers and for the driver |
| `booth/store.py` | Counts and the list of prints |
| `booth/light.py`, `booth/motion.py` | The LED light and the GPS receiver |
| `deploy/` | The installer, the settings file, and what starts everything at power-on |
| `tests/` | Runs all of this. `tests/fake_cp1500/` stands in for the printer's end of the USB cable, so the real driver can be tested with no printer: it checks every picture that would have been printed, and can run out of paper, jam or vanish on request |
| `tools/` | Makes the pretend passengers and the pictures in this guide |
