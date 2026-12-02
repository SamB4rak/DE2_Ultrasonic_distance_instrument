"""Driver for the RGB LED module that shows the zone colour.

Each channel is set by PWM from 0 to 255, so mixed colours like yellow can be tuned.
All channels share one PWM frequency (GP12 and GP13 are on the same PWM slice).
Credits: based on our RGBLed class from lab 3 of BPC-DE2 (FEKT VUT), extended to PWM.

Part of the BPC-DE2 ultrasonic distance instrument (S. Barák, D. Blumaier, S. Breza, D. Bureš), 2026.
"""

from machine import Pin, PWM

import board
import settings


def _clamp(v):
    """Return v as an integer limited to 0-255."""
    v = int(v)
    if v < 0:
        return 0
    if v > 255:
        return 255
    return v


class RGBLed:
    """An RGB LED on three PWM pins (GPIO numbers), one 0-255 value per channel; it starts off.

    Args:
        freq (int | None): PWM frequency in Hz; None uses settings.PWM_FREQ_HZ.
        common_anode (bool | None): True inverts the duty; None uses board.RGB_COMMON_ANODE.
    """

    def __init__(self, r_pin, g_pin, b_pin, freq=None, common_anode=None):
        if freq is None:
            freq = settings.PWM_FREQ_HZ
        if common_anode is None:
            common_anode = board.RGB_COMMON_ANODE
        self._anode = bool(common_anode)
        self._pwms = (PWM(Pin(r_pin)), PWM(Pin(g_pin)), PWM(Pin(b_pin)))
        # Set the frequency on every channel before any duty: GP12 and GP13
        # share a slice, and a frequency change rescales the slice's counter.
        for pwm in self._pwms:
            pwm.freq(int(freq))
        self._current = settings.COLOR_OFF
        self.off()

    def color(self, rgb):
        """Show a colour rgb = (r, g, b), each clamped to 0-255; duty_u16 = value * 257."""
        r = _clamp(rgb[0])
        g = _clamp(rgb[1])
        b = _clamp(rgb[2])
        pwms = self._pwms
        if self._anode:
            pwms[0].duty_u16(65535 - r * 257)
            pwms[1].duty_u16(65535 - g * 257)
            pwms[2].duty_u16(65535 - b * 257)
        else:
            pwms[0].duty_u16(r * 257)
            pwms[1].duty_u16(g * 257)
            pwms[2].duty_u16(b * 257)
        self._current = (r, g, b)

    def off(self):
        """Turn all three channels off."""
        self.color(settings.COLOR_OFF)

    @property
    def current(self):
        """tuple: the last (r, g, b) set, after clamping."""
        return self._current

    def deinit(self):
        """Turn the LED off, then stop the PWM outputs (the pins are then undriven)."""
        self.off()
        for pwm in self._pwms:
            pwm.deinit()
