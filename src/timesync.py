"""Wall-clock time (UTC) from NTP for the event time stamps.

TimeSync keeps one anchor (Unix second, ticks_ms) from the last sync and
turns any later ticks_ms value into a Unix second, even while Wi-Fi is down.
The RTC is never used.
Credits: uses MicroPython's ntptime module (MIT, micropython-lib), as in lab 7
of BPC-DE2 (FEKT VUT); stamp() uses Howard Hinnant's public-domain
civil_from_days algorithm (http://howardhinnant.github.io/date_algorithms.html).

Part of the BPC-DE2 ultrasonic distance instrument (S. Barák, D. Blumaier, S. Breza, D. Bureš), 2026.
"""

import time

import ntptime

import settings

_EPOCH_2000_S = 946_684_800   # Unix seconds of 2000-01-01 00:00:00 UTC


def _civil_from_days(days):
    """Turn days since 1970-01-01 into (year, month, day)."""
    z = days + 719_468
    era = z // 146_097
    doe = z - era * 146_097
    yoe = (doe - doe // 1460 + doe // 36_524 - doe // 146_096) // 365
    doy = doe - (365 * yoe + yoe // 4 - yoe // 100)
    mp = (5 * doy + 2) // 153
    day = doy - (153 * mp + 2) // 5 + 1
    month = mp + 3 if mp < 10 else mp - 9
    year = yoe + era * 400 + (1 if month <= 2 else 0)
    return year, month, day


class TimeSync:
    """Wall-clock time (UTC) for the event stamps, from an NTP anchor.

    The anchor's age is a running total of ticks_diff steps, so it can't wrap;
    synced turns False once the anchor is 4 * NTP_RESYNC_S (24 h) old, long
    before ticks_diff itself would wrap (about 6 days).
    """

    def __init__(self):
        # ntptime.time() counts from the port's epoch: 1970 or 2000.
        self._epoch_offset_s = _EPOCH_2000_S if time.gmtime(0)[0] == 2000 else 0
        self._anchor_s = None
        self._anchor_ticks = 0
        self._age_ms = 0
        self._age_ticks = 0

    def sync(self):
        """Get UTC from NTP and store a new anchor; True on success, False keeps the old one.

        Blocks: ntptime does its own DNS lookup (up to several seconds), then
        waits up to 1 s for the reply, and MicroPython has no asynchronous NTP.
        The logger calls it only after a (re)connect, every NTP_RESYNC_S, and
        while not synced at most every NTP_RETRY_S.
        """
        try:
            port_s = ntptime.time()
        except Exception:     # OSError (timeout, no DNS), or a bad reply
            return False
        now = time.ticks_ms()
        self._anchor_s = int(port_s) + self._epoch_offset_s
        self._anchor_ticks = now
        self._age_ms = 0
        self._age_ticks = now
        return True

    @property
    def synced(self):
        """bool: True after a sync while age_s() is below 4 * NTP_RESYNC_S (24 h)."""
        age = self.age_s()
        return age is not None and age < 4 * settings.NTP_RESYNC_S

    def age_s(self):
        """Whole seconds since the last sync, or None; call it at least every few days (the logger does, every pass)."""
        if self._anchor_s is None:
            return None
        now = time.ticks_ms()
        self._age_ms += time.ticks_diff(now, self._age_ticks)
        self._age_ticks = now
        return self._age_ms // 1000

    def unix(self, t_ms):
        """Unix seconds (UTC) of a ticks_ms value within about 6 days of the anchor; None if never synced."""
        if self._anchor_s is None:
            return None
        # ntptime drops the fraction of a second, so the anchor is 0.5 s early
        # on average; the extra 500 ms centres the error.
        return self._anchor_s + (time.ticks_diff(t_ms, self._anchor_ticks) + 500) // 1000

    @staticmethod
    def stamp(unix_s):
        """Format Unix seconds as ThingSpeak's created_at, 'YYYY-MM-DD HH:MM:SS +0000'.

        Integer arithmetic only, so the result is the same on the PC and the Pico.
        """
        days, rest = divmod(int(unix_s), 86_400)
        year, month, day = _civil_from_days(days)
        hour, rest = divmod(rest, 3600)
        minute, second = divmod(rest, 60)
        return "{:04d}-{:02d}-{:02d} {:02d}:{:02d}:{:02d} +0000".format(
            year, month, day, hour, minute, second)
