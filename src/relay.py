"""Driver for the relay module, which clicks once per flash of the RGB LED.

Our SRD-05VDC-SL-C board switches on with LOW on IN; active-high boards work too.
The relay is rated for 5 operations per second, so callers start pulses at
least 200 ms apart. Nothing is connected to the contacts.

Part of the BPC-DE2 ultrasonic distance instrument (S. Barák, D. Blumaier, S. Breza, D. Bureš), 2026.
"""

import asyncio

from machine import Pin

import board
import settings


class Relay:
    """A relay module on one GPIO; it starts off.

    Args:
        pin (int): GPIO number of the module's IN pin.
        active_low (bool | None): True if LOW switches it on; None uses board.RELAY_ACTIVE_LOW.
    """

    def __init__(self, pin, active_low=None):
        if active_low is None:
            active_low = board.RELAY_ACTIVE_LOW
        self._on_level = 0 if active_low else 1
        self._off_level = 1 - self._on_level
        # One call: the pin becomes an output already at the OFF level, so no click at start.
        self._pin = Pin(pin, Pin.OUT, value=self._off_level)

    def on(self):
        """Energise the coil."""
        self._pin.value(self._on_level)

    def off(self):
        """Release the coil."""
        self._pin.value(self._off_level)

    def is_on(self):
        """True if the coil is energised, whatever the polarity."""
        return self._pin.value() == self._on_level

    async def pulse(self, ms=None):
        """Switch on for ms milliseconds (None or 0: settings.RELAY_PULSE_MS), then off.

        The relay ends up off even if the task is cancelled during the pulse.
        """
        self.on()
        try:
            await asyncio.sleep_ms(int(ms or settings.RELAY_PULSE_MS))
        finally:
            self.off()
