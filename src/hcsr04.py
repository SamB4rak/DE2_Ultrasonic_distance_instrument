"""Driver for the HC-SR04 ultrasonic sensor: measures the Echo pulse in µs.

start() sends the Trig pulse; a hard IRQ stores the Echo edge times in a
preallocated array; after an awaited ECHO_WAIT_MS, result() classifies them.
An Echo that is disconnected (NO_RISE) or stuck HIGH (BUSY) makes the sensor faulty.

Part of the BPC-DE2 ultrasonic distance instrument (S. Barák, D. Blumaier, S. Breza, D. Bureš), 2026.
"""

import asyncio
import time
from array import array

from machine import Pin

import settings


class HCSR04:
    """One HC-SR04 sensor: Trig output, Echo input (behind its divider) with an edge interrupt.

    Args:
        trig_pin (int), echo_pin (int): GPIO numbers.
        name (str): a short label, e.g. "L" or "R".

    Outcomes: OK (valid echo time), NO_TARGET (rise but no fall in time, nothing
    within about 5 m), NO_RISE (no edge: wiring or sensor fault), BUSY (Echo
    still HIGH before Trig, so not pinged).
    """

    OK = 0
    NO_TARGET = 1
    NO_RISE = 2
    BUSY = 3

    def __init__(self, trig_pin, echo_pin, name=""):
        self._name = name
        self._trig = Pin(trig_pin, Pin.OUT, value=0)
        self._echo = Pin(echo_pin, Pin.IN)
        # Preallocated for the IRQ: [t_rise, t_fall] in ticks_us, edges stored (0-2), armed flag.
        self._t = array("i", [0, 0])
        self._edges = 0
        self._armed = 0
        self._bad = 0          # consecutive NO_RISE or BUSY outcomes
        self._echo.irq(handler=self._irq,
                       trigger=Pin.IRQ_RISING | Pin.IRQ_FALLING, hard=True)

    def _irq(self, pin):
        """Hard IRQ, allocation-free: store the first rise and the first fall after it while armed."""
        if not self._armed:
            return
        t = time.ticks_us()
        if pin.value():
            if self._edges == 0:
                self._t[0] = t
                self._edges = 1
        elif self._edges == 1:
            self._t[1] = t
            self._edges = 2

    def start(self):
        """Arm the capture and send the 10 µs Trig pulse (the only blocking call).

        Returns:
            bool: True if triggered; False if Echo was already HIGH (BUSY, counts towards faulty).
        """
        if self._echo.value():
            self._armed = 0
            self._edges = 0      # a result() after this finds nothing: NO_RISE
            self._bad += 1
            return False
        self._armed = 0
        self._edges = 0
        self._t[0] = 0
        self._t[1] = 0
        self._armed = 1
        self._trig.value(1)
        time.sleep_us(10)
        self._trig.value(0)
        return True

    def result(self):
        """Disarm and classify the edges: (OK, echo_us) if 0 < echo_us <= ECHO_TIMEOUT_US, else (NO_TARGET, 0) or (NO_RISE, 0).

        NO_RISE counts towards faulty; OK and NO_TARGET reset the count.
        """
        self._armed = 0
        edges = self._edges
        if edges == 0:
            self._bad += 1
            return (self.NO_RISE, 0)
        self._bad = 0
        if edges == 2:
            echo_us = time.ticks_diff(self._t[1], self._t[0])
            if 0 < echo_us <= settings.ECHO_TIMEOUT_US:
                return (self.OK, echo_us)
        return (self.NO_TARGET, 0)

    async def ping(self, wait_ms=None):
        """Trigger, await wait_ms (None or 0: ECHO_WAIT_MS), then return result(); (BUSY, 0) at once if busy."""
        if not self.start():
            return (self.BUSY, 0)
        await asyncio.sleep_ms(int(wait_ms or settings.ECHO_WAIT_MS))
        return self.result()

    @property
    def faulty(self):
        """bool: True after FAULT_AFTER NO_RISE or BUSY outcomes in a row."""
        return self._bad >= settings.FAULT_AFTER

    @property
    def name(self):
        """str: the sensor's label."""
        return self._name

    def deinit(self):
        """Disable the Echo interrupt and leave Trig LOW."""
        self._armed = 0
        self._echo.irq(handler=None)
        self._trig.value(0)
