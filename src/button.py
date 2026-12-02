"""Driver for the push button that switches between RUN and OFF.

Active low with the internal pull-up, polled every BUTTON_POLL_MS. A new level
counts after it has been stable for BUTTON_DEBOUNCE_MS; each press is reported once.
Credits: based on our Button class from lab 3 of BPC-DE2 (FEKT VUT).

Part of the BPC-DE2 ultrasonic distance instrument (S. Barák, D. Blumaier, S. Breza, D. Bureš), 2026.
"""

import time

from machine import Pin

import settings


class Button:
    """A debounced, active-low push button on one GPIO.

    Args:
        pin (int): GPIO number; the other side of the button goes to GND.
        debounce_ms (int | None): stable time in ms; None uses settings.BUTTON_DEBOUNCE_MS.

    A button already held at start-up gives no press until it is released.
    """

    def __init__(self, pin, debounce_ms=None):
        if debounce_ms is None:
            debounce_ms = settings.BUTTON_DEBOUNCE_MS
        self._debounce_ms = int(debounce_ms)
        self._pin = Pin(pin, Pin.IN, Pin.PULL_UP)
        self._raw = self._pin.value()      # last level read
        self._stable = self._raw           # debounced level (0 = pressed)
        self._changed_ms = 0               # poll time of the last raw change

    def poll(self, now_ms=None):
        """Read the pin at now_ms (ticks_ms; None reads the clock); True exactly once per press."""
        now = time.ticks_ms() if now_ms is None else now_ms
        raw = self._pin.value()
        if raw != self._raw:
            self._raw = raw
            self._changed_ms = now
        if raw != self._stable and \
                time.ticks_diff(now, self._changed_ms) >= self._debounce_ms:
            self._stable = raw
            return raw == 0
        return False

    def is_down(self):
        """True while the debounced state is pressed."""
        return self._stable == 0

    @staticmethod
    def held_at_boot(pin):
        """True if the button on GPIO pin is held now; used at start-up to skip the program."""
        return Pin(pin, Pin.IN, Pin.PULL_UP).value() == 0
