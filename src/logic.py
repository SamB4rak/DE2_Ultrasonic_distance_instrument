"""Application logic of the instrument: plain computation, no hardware.

Echo time to metres, the nearer sensor, a median filter, zones with hysteresis,
the indicator rate, display formatting and the event detector for the log.
Times are passed in as ticks_ms values and compared only with ticks_diff.

Part of the BPC-DE2 ultrasonic distance instrument (S. Barák, D. Blumaier, S. Breza, D. Bureš), 2026.
"""

import time

import settings

ZONES = ("far", "medium", "close", "clear")
ZONE_CODES = {"clear": 0, "far": 1, "medium": 2, "close": 3}    # ThingSpeak field4
EVENT_NAMES = ("SAMPLE", "ZONE", "ENTER", "LEAVE", "MODE")    # index = event code, ThingSpeak field5

_EV_SAMPLE = 0
_EV_ZONE = 1
_EV_ENTER = 2
_EV_LEAVE = 3
_EV_MODE = 4


def echo_to_m(echo_us, c_mps):
    """One-way distance in metres from a round-trip echo time (µs) and the speed of sound (m/s)."""
    return c_mps * echo_us / 2_000_000


def clamp_distance(d):
    """Limit a distance (m or None) to the sensor's range: None beyond D_MAX_M, at least D_MIN_M."""
    if d is None or d > settings.D_MAX_M:
        return None
    if d < settings.D_MIN_M:
        return settings.D_MIN_M
    return d


def nearest(d1, d2):
    """The smaller of two distances (m), ignoring None; None if both are None."""
    if d1 is None:
        return d2
    if d2 is None:
        return d1
    return d1 if d1 <= d2 else d2


class Median3:
    """Median-of-3 filter that tolerates one dropout (one per sensor)."""

    def __init__(self):
        self._hist = []
        self._nones = 0
        self._last = None

    def push(self, x):
        """Add a reading x (m or None) and return the median of the last 3 (m or None).

        With fewer values: 1 gives that value, 2 their mean. One None returns
        the previous output; two Nones in a row clear the history and give None.
        """
        if x is None:
            self._nones += 1
            if self._nones >= 2:
                self._hist = []
                self._last = None
            return self._last
        self._nones = 0
        h = self._hist
        h.append(x)
        if len(h) > 3:
            h.pop(0)
        n = len(h)
        if n == 1:
            out = h[0]
        elif n == 2:
            out = (h[0] + h[1]) / 2
        else:
            out = sorted(h)[1]
        self._last = out
        return out

    def reset(self):
        """Clear the history, the None counter and the last output."""
        self._hist = []
        self._nones = 0
        self._last = None


class ZoneTracker:
    """Distance zone (one of ZONES, in .zone; starts 'clear') with ZONE_HYST_M hysteresis.

    From 'clear' the zone is set directly; otherwise it changes only once d
    is ZONE_HYST_M past a limit, so a reading near a limit doesn't flicker.
    """

    def __init__(self):
        self.zone = "clear"

    def update(self, d):
        """Update and return the zone for the nearest distance d (m or None)."""
        far = settings.ZONE_FAR_M
        close = settings.ZONE_CLOSE_M
        h = settings.ZONE_HYST_M
        z = self.zone
        if d is None:
            z = "clear"
        elif z == "clear":
            if d > far:
                z = "far"
            elif d < close:
                z = "close"
            else:
                z = "medium"
        elif z == "far":
            if d < close - h:
                z = "close"
            elif d < far - h:
                z = "medium"
        elif z == "medium":
            if d > far + h:
                z = "far"
            elif d < close - h:
                z = "close"
        elif z == "close":
            if d > far + h:
                z = "far"
            elif d > close + h:
                z = "medium"
        self.zone = z
        return z

    def reset(self):
        """Go back to the 'clear' zone."""
        self.zone = "clear"


def tick_hz(d):
    """Indicator rate in Hz for d (m): TICK_HZ_MIN far, TICK_HZ_MAX near, linear between; None for None."""
    if d is None:
        return None
    if d >= settings.TICK_D_FAR_M:
        return settings.TICK_HZ_MIN
    if d <= settings.TICK_D_NEAR_M:
        return settings.TICK_HZ_MAX
    span = settings.TICK_D_FAR_M - settings.TICK_D_NEAR_M
    frac = (settings.TICK_D_FAR_M - d) / span
    return settings.TICK_HZ_MIN + (settings.TICK_HZ_MAX - settings.TICK_HZ_MIN) * frac


def format_m(d):
    """Display text of a distance in metres, e.g. '0.42 m', or '--' for None."""
    if d is None:
        return "--"
    return "{:.2f} m".format(d)


def bar_fraction(d):
    """Fill fraction 0.0-1.0 of the display bar for d (m), full at BAR_FULL_SCALE_M; 0.0 for None."""
    if d is None:
        return 0.0
    full = settings.BAR_FULL_SCALE_M
    return min(d, full) / full


class EventDetector:
    """Turns the readings into log events; call update() once per ranging slot, also while OFF.

    - MODE: the mode changed. ZONE (RUN): the zone changed.
    - ENTER (RUN): d < ALERT_M for ALERT_CONFIRM calls in a row, stamped at the first; opens a visit.
    - LEAVE (RUN): outside ALERT_M for LEAVE_HOLD_MS, stamped at the first call outside,
      with the visit's closest distance and duration in s; RUN -> OFF also closes a visit.
    - SAMPLE (RUN): every SAMPLE_PERIOD_S.

    Events are tuples (t_ms, kind, mode, d, d1, d2, zone, closest, duration_s);
    kind indexes EVENT_NAMES, and closest and duration_s are None except for LEAVE.
    """

    def __init__(self):
        self._first = True
        self._mode = None
        self._zone = None
        self._sample_ref = 0
        self._count = 0
        self._cand = None       # (t, mode, d, d1, d2, zone) of the first call inside
        self._cand_min = None
        self._visit = False
        self._t_enter = 0
        self._closest = None
        self._out = None        # (t, mode, d, d1, d2, zone) of the first call outside

    def update(self, now_ms, mode, d, d1, d2, zone):
        """Process one ranging slot (now_ms is ticks_ms; distances in m); return the new events in time order."""
        events = []
        snap = (now_ms, mode, d, d1, d2, zone)
        if self._first:
            self._first = False
            if mode == "RUN":
                self._sample_ref = now_ms
        elif mode != self._mode:
            if mode != "RUN" and self._visit:
                self._emit_leave(events, self._out if self._out else snap)
            self._count = 0
            self._cand = None
            events.append(self._event(snap, _EV_MODE))
            if mode == "RUN":
                self._sample_ref = now_ms
        if mode == "RUN":
            self._run_events(events, snap, zone)
        self._mode = mode
        self._zone = zone
        if len(events) > 1:
            events.sort(key=lambda e: (time.ticks_diff(e[0], now_ms), e[1]))
        return events

    def _run_events(self, events, snap, zone):
        """Append the ZONE, SAMPLE, ENTER and LEAVE events of one RUN call; snap is (t_ms, mode, d, d1, d2, zone)."""
        now_ms = snap[0]
        d = snap[2]
        if self._zone is not None and zone != self._zone:
            events.append(self._event(snap, _EV_ZONE))
        if time.ticks_diff(now_ms, self._sample_ref) >= settings.SAMPLE_PERIOD_S * 1000:
            self._sample_ref = now_ms
            events.append(self._event(snap, _EV_SAMPLE))
        inside = d is not None and d < settings.ALERT_M
        if not self._visit:
            if not inside:
                self._count = 0
                self._cand = None
                return
            if self._count == 0:
                self._cand = snap
                self._cand_min = d
            elif d < self._cand_min:
                self._cand_min = d
            self._count += 1
            if self._count >= settings.ALERT_CONFIRM:
                events.append(self._event(self._cand, _EV_ENTER))
                self._visit = True
                self._t_enter = self._cand[0]
                self._closest = self._cand_min
                self._out = None
                self._count = 0
                self._cand = None
        elif inside:
            self._out = None
            if d < self._closest:
                self._closest = d
        else:
            if self._out is None:
                self._out = snap
            if time.ticks_diff(now_ms, self._out[0]) >= settings.LEAVE_HOLD_MS:
                self._emit_leave(events, self._out)

    def _emit_leave(self, events, snap):
        """Append a LEAVE stamped with snap and close the visit."""
        duration_s = time.ticks_diff(snap[0], self._t_enter) // 1000
        events.append(snap[:1] + (_EV_LEAVE,) + snap[1:] + (self._closest, duration_s))
        self._visit = False
        self._out = None
        self._closest = None

    @staticmethod
    def _event(snap, kind):
        """Event tuple of the given kind for snap, without the LEAVE fields."""
        return snap[:1] + (kind,) + snap[1:] + (None, None)
