"""Entry point of the instrument on the Pico.

run() builds the hardware (the relay first, already off) and runs the asyncio
tasks until an error stops them; the relay and LED always end off. Hold the
button during reset to skip the start. Without config.py there is no cloud log.

Part of the BPC-DE2 ultrasonic distance instrument (S. Barák, D. Blumaier, S. Breza, D. Bureš), 2026.
"""

import asyncio
import sys

import micropython
from machine import I2C, Pin

import board
import logic
import settings
import tasks
from button import Button
from display import Display
from hcsr04 import HCSR04
from relay import Relay
from rgb_led import RGBLed
from state import State


def _network():
    """Return (wifi, ts, clock), or (None, None, None) without config.py.

    WiFi() switches the radio on, which blocks briefly, so this runs before the event loop.
    """
    try:
        import config
    except ImportError:
        return None, None, None
    from thingspeak import ThingSpeak
    from timesync import TimeSync
    from wifi import WiFi
    wifi = WiFi(config.WIFI_SSID, config.WIFI_PASSWORD)
    ts = ThingSpeak(config.THINGSPEAK_WRITE_KEY, config.THINGSPEAK_CHANNEL_ID)
    return wifi, ts, TimeSync()


def run():
    """Start the instrument; any error is printed and shown on a fatal screen.

    Never calls ``sys.exit()``: on MicroPython it soft-reboots and would run main.py again.
    """
    micropython.alloc_emergency_exception_buf(100)
    if Button.held_at_boot(board.PIN_BUTTON):
        print("safe boot: app not started")
        return
    relay = Relay(board.PIN_RELAY)
    led = RGBLed(board.PIN_LED_R, board.PIN_LED_G, board.PIN_LED_B)
    display = None
    try:
        i2c = I2C(board.I2C_ID, sda=Pin(board.PIN_SDA), scl=Pin(board.PIN_SCL),
                  freq=settings.I2C_FREQ_HZ)
        display = Display(i2c)
        display.message("Ultrasonic", "starting...")
        display.show_now()
        s1 = HCSR04(board.PIN_TRIG_1, board.PIN_ECHO_1, "L")
        s2 = HCSR04(board.PIN_TRIG_2, board.PIN_ECHO_2, "R")
        button = Button(board.PIN_BUTTON)
        detector = logic.EventDetector()
        wifi, ts, clock = _network()
        asyncio.run(main(State(), relay, led, display, s1, s2, button,
                         detector, wifi, ts, clock))
    except Exception as e:
        sys.print_exception(e)
        if display is not None and display.ok:
            display.message("FATAL ERROR", type(e).__name__)
            display.show_now()
    finally:
        relay.off()
        led.off()


async def main(state, relay, led, display, s1, s2, button, detector,
               wifi=None, ts=None, clock=None):
    """Run every task until one of them raises; the logger runs only if wifi is given."""
    running = [
        asyncio.create_task(tasks.mode_task(state, button)),
        asyncio.create_task(tasks.ranging_task(state, s1, s2, detector)),
        asyncio.create_task(tasks.indicator_task(state, led, relay)),
        asyncio.create_task(tasks.display_task(state, display)),
    ]
    if wifi is not None:
        running.append(asyncio.create_task(tasks.logger_task(state, wifi, ts, clock)))
    await asyncio.gather(*running)


if __name__ == "__main__":
    run()
