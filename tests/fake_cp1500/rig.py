"""A private CUPS that runs the real Canon driver against the fake printer.

Everything lives in a temporary folder, so the computer's own print service is
left alone. It needs root, because CUPS runs its filters as another user.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from .printer import FakeCP1500

HERE = Path(__file__).parent
CUPS_BIN = Path("/usr/lib/cups")
BACKEND = "gutenprint53+usb"
DEVICE = "gutenprint53+usb://canon-cp1500/FAKE0001"
MODEL = "gutenprint.5.3://canon-cp1500/expert"


def missing() -> str | None:
    """Why the rig can't run here, or None if it can."""
    if os.geteuid() != 0:
        return "needs root"
    for tool in ("cupsd", "gcc", "lpadmin"):
        if not shutil.which(tool):
            return f"needs {tool}"
    driver = CUPS_BIN / "driver" / "gutenprint.5.3"
    if not driver.exists():
        return "needs Gutenprint"
    if "canon-cp1500/" not in subprocess.run([driver, "list"], capture_output=True, text=True).stdout:
        return "needs Gutenprint 5.3.5 or later"
    return None


class Rig:
    def __init__(self, cups_settings: str = "", **printer: object) -> None:
        self.root = Path(tempfile.mkdtemp(prefix="booth-cups-"))
        self.root.chmod(0o755)
        self.socket = str(self.root / "cups.sock")
        self.printer = FakeCP1500(self.root / "usb.sock", **printer)
        self._build(cups_settings)
        self._cupsd: subprocess.Popen | None = None

    def _build(self, cups_settings: str) -> None:
        for folder in ("etc/ppd", "run", "cache", "spool/tmp", "log", "bin/backend"):
            (self.root / folder).mkdir(parents=True)
        shutil.chown(self.root / "spool/tmp", group="lp")
        (self.root / "spool/tmp").chmod(0o1770)
        for folder in ("cgi-bin", "daemon", "driver", "filter", "monitor", "notifier"):
            (self.root / "bin" / folder).symlink_to(CUPS_BIN / folder)
        shim = self.root / "shim.so"
        subprocess.run(["gcc", "-O2", "-shared", "-fPIC", "-o", shim, HERE / "shim.c"], check=True)
        wrapper = (HERE / "backend-wrapper.sh").read_text()
        for mark, value in {"@SHIM@": shim, "@SOCKET@": self.printer.socket_path,
                            "@REAL@": CUPS_BIN / "backend" / BACKEND}.items():
            wrapper = wrapper.replace(mark, str(value))
        backend = self.root / "bin/backend" / BACKEND
        backend.write_text(wrapper)
        backend.chmod(0o700)
        (self.root / "etc/cups-files.conf").write_text(
            f"ServerRoot {self.root}/etc\nServerBin {self.root}/bin\nStateDir {self.root}/run\n"
            f"CacheDir {self.root}/cache\nRequestRoot {self.root}/spool\nTempDir {self.root}/spool/tmp\n"
            f"AccessLog {self.root}/log/access\nErrorLog {self.root}/log/error\nPageLog {self.root}/log/page\n"
            "SystemGroup root\nPeerCred on\nSetEnv FAST_RETURN 0\n")
        (self.root / "etc/cupsd.conf").write_text(
            f"Listen {self.socket}\nLogLevel debug\nBrowsing No\nPreserveJobFiles No\n{cups_settings}\n"
            "<Location />\n  Order allow,deny\n</Location>\n"
            "<Policy default>\n"
            "  <Limit Resume-Printer CUPS-Add-Modify-Printer>\n"
            "    AuthType Default\n    Require user @SYSTEM\n    Order deny,allow\n  </Limit>\n"
            "  <Limit All>\n    Order deny,allow\n  </Limit>\n"
            "</Policy>\n")

    def start(self) -> None:
        self._cupsd = subprocess.Popen(
            ["cupsd", "-f", "-c", self.root / "etc/cupsd.conf", "-s", self.root / "etc/cups-files.conf"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        deadline = time.monotonic() + 10
        while not Path(self.socket).exists():
            if time.monotonic() > deadline:
                raise RuntimeError("cupsd did not start")
            time.sleep(0.05)

    def stop(self) -> None:
        if self._cupsd:
            self._cupsd.terminate()
            self._cupsd.wait(10)
            self._cupsd = None
        Path(self.socket).unlink(missing_ok=True)

    def close(self) -> None:
        self.stop()
        self.printer.unplug()
        shutil.rmtree(self.root, ignore_errors=True)

    def add_queue(self, name: str = "booth") -> None:
        subprocess.run(["lpadmin", "-h", self.socket, "-p", name, "-E", "-v", DEVICE, "-m", MODEL,
                        "-o", "PageSize=Postcard", "-o", "StpBorderless=True"],
                       check=True, capture_output=True)

    def spooled(self) -> list[str]:
        """Picture files CUPS is holding on disk."""
        return sorted(path.name for path in (self.root / "spool").glob("d*"))

