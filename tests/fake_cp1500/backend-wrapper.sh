#!/bin/bash
# Stands in for /usr/lib/cups/backend/gutenprint53+usb during tests: runs the
# real backend, but with the fake printer in place of the USB bus.
export LD_PRELOAD="@SHIM@" FAKE_CP1500_SOCKET="@SOCKET@"
exec -a "$0" "@REAL@" "$@"
