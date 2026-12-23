#!/bin/bash
# Turns a Raspberry Pi 5 with Raspberry Pi OS (64-bit, with desktop) into the booth.
#
#   sudo deploy/install.sh
#
# Run it from the account that logs in to the desktop. It is safe to run again,
# for example after a `git pull`: it keeps your settings and your counts.

set -euo pipefail

GUTENPRINT=5.3.5  # the first release that knows the CP1500
GUTENPRINT_SHA256=f5a9f47de28530b1ae2069cfbc647a9a641baeeabe809bb0ef2b3ec5b9668d70

APP=/opt/backseat-booth
SETTINGS=/etc/backseat-booth/booth.toml

say() { printf '\n\033[1m%s\033[0m\n' "$*"; }
fail() { echo "install.sh: $*" >&2; exit 1; }

cd "$(dirname "$0")"
[ "$(id -u)" = 0 ] || fail "run it with sudo: sudo deploy/install.sh"
desktop_user=${SUDO_USER:-root}
[ "$desktop_user" != root ] || fail "run it with sudo from the account that logs in to the desktop, not as root"
command -v apt-get > /dev/null || fail "this needs Raspberry Pi OS, or another Debian"
desktop_home=$(getent passwd "$desktop_user" | cut -d: -f6)

# ------------------------------------------------------------------------------
say "Installing packages"
export DEBIAN_FRONTEND=noninteractive
packages=(curl wlrctl polkitd cups cups-filters python3-aiohttp python3-pil python3-segno python3-gpiozero)
command -v chromium > /dev/null || packages+=(chromium)
apt-get update -qq
# Only the light needs this one. Raspberry Pi OS has it, plain Debian does not.
if apt-get install -qq --simulate python3-lgpio > /dev/null 2>&1; then packages+=(python3-lgpio); fi
apt-get install -qq --no-install-recommends "${packages[@]}"

# ------------------------------------------------------------------------------
knows_the_printer() {
    [ -x /usr/lib/cups/driver/gutenprint.5.3 ] && /usr/lib/cups/driver/gutenprint.5.3 list | grep canon-cp1500/ > /dev/null
}
if ! knows_the_printer; then
    say "Building the CP1500 printer driver, which takes a few minutes"
    # The packaged driver is older and can't sit beside the new one.
    apt-get purge -qq printer-driver-gutenprint 'libgutenprint*'
    apt-get install -qq --no-install-recommends \
        build-essential pkg-config xz-utils libcups2-dev libcupsimage2-dev libusb-1.0-0-dev
    work=$(mktemp -d)
    trap 'rm -rf "$work"' EXIT
    curl --fail --location --retry 3 --silent --show-error --output "$work/gutenprint.tar.xz" \
        "https://downloads.sourceforge.net/project/gimp-print/gutenprint-5.3/$GUTENPRINT/gutenprint-$GUTENPRINT.tar.xz"
    echo "$GUTENPRINT_SHA256  $work/gutenprint.tar.xz" | sha256sum --check --quiet
    tar -xJf "$work/gutenprint.tar.xz" -C "$work"
    (
        cd "$work/gutenprint-$GUTENPRINT" &&
            ./configure --quiet --prefix=/usr/local --with-cups=/usr --without-doc --disable-nls --disable-static \
                --disable-test --disable-testpattern --disable-escputil &&
            make --quiet -j"$(nproc)" &&
            make --quiet install
    ) > "$work/build.log" 2>&1 || { tail -n 30 "$work/build.log"; fail "the printer driver did not build"; }
    ldconfig
    knows_the_printer || fail "the printer driver was built, but does not list the CP1500"
fi

# ------------------------------------------------------------------------------
say "Setting up the booth"
getent passwd booth > /dev/null || useradd --system --user-group --no-create-home --home-dir /nonexistent --shell /usr/sbin/nologin booth
for group in lpadmin gpio dialout video; do  # printer, light, GPS, power readings
    if getent group $group > /dev/null; then usermod --append --groups $group booth; fi
done

rm -rf "$APP"
install -d "$APP"
cp -r ../booth "$APP/"
find "$APP" -name __pycache__ -prune -exec rm -r {} +
python3 -m compileall -q "$APP"

install -d /etc/backseat-booth
if [ ! -e "$SETTINGS" ]; then
    pin=$(shuf -i 1000-9999 -n 1)
    install -m 640 -g booth booth.toml "$SETTINGS"
    sed -i "s/^pin = \"0000\".*/pin = \"$pin\"             # opens the driver's screen/" "$SETTINGS"
fi
cp -r root/. /

# ------------------------------------------------------------------------------
say "Setting up printing"
# ipp-usb would claim the printer before the driver can.
if systemctl cat ipp-usb.service > /dev/null 2>&1; then
    systemctl mask --now ipp-usb.service
fi
systemctl daemon-reload
systemctl enable --quiet var-spool-cups.mount backseat-booth.service
# The driver normally says "done" once it has sent the picture. This makes it
# wait until the paper is out, so that the booth knows.
grep -qx 'SetEnv FAST_RETURN 0' /etc/cups/cups-files.conf || echo 'SetEnv FAST_RETURN 0' >> /etc/cups/cups-files.conf
systemctl restart cups.service
# Keep no pictures, and never give up on a printer that is switched off.
cupsctl PreserveJobFiles=No JobRetryInterval=5 JobRetryLimit=1000000 MaxJobTime=0 IdleExitTimeout=0
udevadm control --reload 2> /dev/null || true
/usr/local/sbin/backseat-booth-printer ||
    echo "That is fine for now. The booth sets the printer up by itself when you switch it on."
systemctl restart backseat-booth.service

# ------------------------------------------------------------------------------
say "Setting up the screen"
autostart=$desktop_home/.config/labwc/autostart
if ! grep -qs backseat-booth-kiosk "$autostart"; then
    sudo -u "$desktop_user" mkdir -p "$(dirname "$autostart")"
    echo '/usr/local/bin/backseat-booth-kiosk &' | sudo -u "$desktop_user" tee -a "$autostart" > /dev/null
fi
if command -v raspi-config > /dev/null; then
    # Log in to the desktop by itself, and never turn the screen off. "Behaviour" is their spelling.
    raspi-config nonint do_boot_behaviour B4 && raspi-config nonint do_blanking 1 ||
        echo "That didn't work. Run sudo raspi-config yourself: turn on desktop autologin, and turn off screen blanking."
fi

# ------------------------------------------------------------------------------
say "Checking everything"
booth doctor || true
pin=$(sed -n 's/^pin = "\([0-9]*\)".*/\1/p' "$SETTINGS")
say "Done. Your driver PIN is $pin. Restart to open the booth: sudo reboot"
