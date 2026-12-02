"""Driver for the 1.3" SH1106 OLED display (128 x 64 pixels, I2C).

render() and message() draw into a RAM framebuffer; flush() sends only the
changed 8-pixel pages, one per write, yielding between them. A missing display
sets ok False, and flush() retries at most every DISPLAY_RETRY_MS.
Credits: uses lib/sh1106.py by R. Dopieralski, R. Hammelrath and T. Weber
(https://github.com/robert-hh/SH1106, MIT).

Part of the BPC-DE2 ultrasonic distance instrument (S. Barák, D. Blumaier, S. Breza, D. Bureš), 2026.
"""

import asyncio
import time

import framebuf

import board
import logic
import settings
import sh1106

_PAGE_BYTES = 128      # one byte per column, 8 pixel rows
_BAR_Y = 24            # top pixel row of the bar (text row 3)
_BAR_INNER_W = 126     # bar width inside its 1-pixel outline

_WIFI_TEXT = {"up": "up", "connecting": ".."}
_CLOUD_TEXT = ("ok", "rej")


class _SH1106(sh1106.SH1106_I2C):
    """SH1106 driver that sends nothing until start() and writes one page at a time."""

    def __init__(self, width, height, i2c, addr):
        super().__init__(width, height, i2c, addr=addr)
        self._wl = [b"@", None]   # data control byte + page, sent as one write

    def init_display(self):
        """Do nothing: the parent constructor calls this."""

    def show(self, full_update=False):
        """Do nothing: Display sends the pages itself."""

    def start(self):
        """Send the set-up commands. Raises OSError if the display doesn't answer."""
        sh1106.SH1106_I2C.init_display(self)

    def send_page(self, page, data):
        """Write one page (0-7) of 128 bytes. Raises OSError if the display doesn't answer."""
        self.write_cmd(0xB0 | page)
        self.write_cmd(0x02)      # the visible 128 columns start at column 2
        self.write_cmd(0x10)
        # Like write_data(), but without building a new 129-byte buffer.
        self._wl[1] = data
        self.i2c.writevto(self.addr, self._wl)


def _bar_x(m):
    """Pixel column 1-127 of a distance m (metres) on the bar."""
    full = settings.BAR_FULL_SCALE_M
    m = min(max(m, 0.0), full)
    return 1 + int(_BAR_INNER_W * m / full + 0.5)


def _same_page(a, b, start):
    """True if the page starting at index start is byte for byte equal in frames a and b."""
    for i in range(start, start + _PAGE_BYTES):
        if a[i] != b[i]:
            return False
    return True


class Display:
    """The OLED display: draws into RAM, sends one page per await.

    Args:
        i2c (machine.I2C): the bus the display is on.
        addr (int | None): 7-bit I2C address; None uses board.ADDR_OLED.
        width (int): width in pixels.
        height (int): height in pixels (a multiple of 8).

    A missing or failing display never raises: ok is False instead.
    """

    def __init__(self, i2c, addr=None, width=128, height=64):
        if addr is None:
            addr = board.ADDR_OLED
        self._drv = _SH1106(width, height, i2c, addr=addr)
        self._width = width
        self._pages = height // 8
        size = self._pages * width
        self._buf = bytearray(size)
        self._mv = memoryview(self._buf)
        self._fb = framebuf.FrameBuffer(self._buf, width, height,
                                        framebuf.MONO_VLSB)
        self._last = bytearray(size)   # the frame as last sent
        self._all = True               # the display's memory is unknown
        self._ok = False
        self._next_retry = time.ticks_ms()
        try:
            self._drv.start()
            self._ok = True
        except OSError:
            self._failed()

    @property
    def ok(self):
        """bool: True while the display answers on the bus."""
        return self._ok

    def _failed(self):
        """Mark the display missing and schedule the next start."""
        self._ok = False
        self._all = True
        self._next_retry = time.ticks_add(time.ticks_ms(),
                                          int(settings.DISPLAY_RETRY_MS))

    def _send(self, page):
        """Send one page and remember it as sent. Raises OSError."""
        a = page * self._width
        b = a + self._width
        page_view = self._mv[a:b]
        self._drv.send_page(page, page_view)
        self._last[a:b] = page_view

    def _changed(self, page):
        """True if the page must be sent (display's copy unknown or different)."""
        return self._all or not _same_page(self._buf, self._last,
                                           page * self._width)

    def render(self, view):
        """Draw the whole screen into the framebuffer (no I2C traffic).

        Args:
            view: any object with the shared state's attributes mode, d1, d2,
                d (metres or None), wifi, faults, last_event, events, synced
                and cloud. Unknown values show as "--".
        """
        fb = self._fb
        fb.fill(0)
        faults = view.faults or ()
        mode = view.mode if view.mode in ("RUN", "OFF") else "--"
        wifi = _WIFI_TEXT.get(view.wifi, "--")
        fb.text("%-6sWiFi:%s" % (mode, wifi), 0, 0)
        fb.text(self._dist_text("L", view.d1, "S1" in faults), 0, 8)
        fb.text(self._dist_text("R", view.d2, "S2" in faults), 0, 16)
        self._draw_bar(view.d)
        if view.last_event:
            fb.text("Last %s" % view.last_event, 0, 32)
        try:
            queued = str(len(view.events))
        except TypeError:
            queued = "--"
        fb.text("Queue " + queued, 0, 40)
        clock = "ok" if view.synced is True else "--"
        cloud = view.cloud if view.cloud in _CLOUD_TEXT else "--"
        fb.text("Clock %s  Up %s" % (clock, cloud), 0, 48)
        codes = ""
        if "S1" in faults:
            codes += " L"
        if "S2" in faults:
            codes += " R"
        if codes:
            fb.text("FAULT" + codes, 0, 56)

    @staticmethod
    def _dist_text(label, d, faulty):
        """Text of one distance row, e.g. 'L 0.42 m', 'L --' or 'L FAULT'."""
        if faulty:
            return label + " FAULT"
        return label + " " + logic.format_m(d)

    def _draw_bar(self, d):
        """Draw the distance bar in text row 3, with tick marks at the zone limits."""
        fb = self._fb
        fb.rect(0, _BAR_Y + 1, self._width, 6, 1)
        fill_w = int(_BAR_INNER_W * logic.bar_fraction(d) + 0.5)
        if fill_w > 0:
            fb.fill_rect(1, _BAR_Y + 2, fill_w, 4, 1)
        # Full-height ticks stick out of the outline, so they stay visible over the fill.
        fb.vline(_bar_x(settings.ZONE_CLOSE_M), _BAR_Y, 8, 1)
        fb.vline(_bar_x(settings.ZONE_FAR_M), _BAR_Y, 8, 1)

    def message(self, line1, line2=""):
        """Draw a boot or fatal screen: two lines, each cut to 16 characters (no I2C traffic)."""
        self._fb.fill(0)
        self._fb.text(str(line1)[:16], 0, 24)
        if line2:
            self._fb.text(str(line2)[:16], 0, 40)

    async def flush(self):
        """Send the changed pages, yielding after every page.

        A page takes about 3 ms at 400 kHz (12 ms at 100 kHz), so the loop is
        never held longer than one page. While ok is False, it retries the start
        at most every DISPLAY_RETRY_MS. An OSError sets ok False.
        """
        if not self._ok:
            now = time.ticks_ms()
            if time.ticks_diff(now, self._next_retry) < 0:
                return
            self._next_retry = time.ticks_add(now,
                                              int(settings.DISPLAY_RETRY_MS))
            try:
                self._drv.start()
            except OSError:
                return
            self._ok = True
            self._all = True
        try:
            for page in range(self._pages):
                if self._changed(page):
                    self._send(page)
                await asyncio.sleep_ms(0)
            self._all = False
        except OSError:
            self._failed()

    def show_now(self):
        """Send the whole frame, blocking for about 25 ms.

        Only for the boot and fatal screens, outside the event loop. Never
        raises: a failure sets ok False.
        """
        if not self._ok:
            return
        try:
            for page in range(self._pages):
                self._send(page)
            self._all = False
        except Exception:  # never raises: it also runs on the fatal path
            self._failed()
