"""Wi-Fi station connection for the Pico W, without blocking the event loop.

connect() polls the status with await asyncio.sleep_ms(250) and gives up at
once when the access point reports a failure (e.g. a wrong password).
The SSID and password are never printed or logged.
Credits: replaces the blocking connect loop of lab 7 of BPC-DE2 (FEKT VUT).

Part of the BPC-DE2 ultrasonic distance instrument (S. Barák, D. Blumaier, S. Breza, D. Bureš), 2026.
"""

import asyncio
import time

import network

import settings

_POLL_MS = 250


class WiFi:
    """The Pico W's station interface.

    The constructor calls active(True), which blocks for a few hundred ms
    while the radio starts: construct it before the event loop, never in a task.
    """

    def __init__(self, ssid, password):
        self._ssid = ssid
        self._password = password
        self._connecting = False
        self._wlan = network.WLAN(network.STA_IF)
        self._wlan.active(True)

    async def connect(self, timeout_s=None):
        """Join the network within timeout_s (None: WIFI_CONNECT_TIMEOUT_S), polling every 250 ms.

        Returns True once it has an IP; False on a failure status, a radio error or the timeout.
        """
        if timeout_s is None:
            timeout_s = settings.WIFI_CONNECT_TIMEOUT_S
        self._connecting = True
        try:
            try:
                self._wlan.connect(self._ssid, self._password)
            except OSError:   # a radio or driver error
                return False
            deadline = time.ticks_add(time.ticks_ms(), int(timeout_s * 1000))
            while True:
                status = self._wlan.status()
                if status < 0:
                    return False
                if status == network.STAT_GOT_IP:
                    return True
                if time.ticks_diff(deadline, time.ticks_ms()) <= 0:
                    return False
                await asyncio.sleep_ms(_POLL_MS)
        finally:
            self._connecting = False

    def is_connected(self):
        """True if the station has a link and an IP address."""
        return self._wlan.isconnected()

    @property
    def state(self):
        """str: 'connecting' while connect() runs, otherwise 'up' or 'down'."""
        if self._connecting:
            return "connecting"
        return "up" if self._wlan.isconnected() else "down"

    def disconnect(self):
        """Leave the network (the radio stays on)."""
        self._wlan.disconnect()
