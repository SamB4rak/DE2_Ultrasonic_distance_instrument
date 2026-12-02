"""Shared state of the instrument and the queue of logged events.

Each State attribute has exactly one writer task. The ranging task adds events
to the EventQueue, and the logger task uploads, drops and expires them. No lock is
needed: asyncio never interrupts a method halfway.

Part of the BPC-DE2 ultrasonic distance instrument (S. Barák, D. Blumaier, S. Breza, D. Bureš), 2026.
"""

import time

import settings

# ticks_diff wraps after about 6.2 days, so older events would get wrong time stamps.
_MAX_AGE_MS = 4 * 24 * 3600 * 1000      # 4 days


class EventQueue:
    """Bounded, time-ordered queue of event tuples (from logic.EventDetector), oldest first.

    Args:
        maxlen (int): the most events kept; when full, the oldest goes.

    Attributes:
        dropped (int): events removed without being uploaded (overflow or expiry).
    """

    def __init__(self, maxlen):
        self._q = []
        self._maxlen = maxlen
        self.dropped = 0

    def add(self, ev):
        """Insert ev after every event with the same or an earlier t_ms; drop the oldest if full.

        Usually that is the end; a LEAVE, stamped earlier, may go a few places back.
        """
        q = self._q
        t = ev[0]
        i = len(q)
        while i > 0 and time.ticks_diff(q[i - 1][0], t) > 0:
            i -= 1
        q.insert(i, ev)
        if len(q) > self._maxlen:
            q.pop(0)
            self.dropped += 1

    def peek(self):
        """All queued events, oldest first (the queue's own list: don't modify it)."""
        return self._q

    def drop(self, n):
        """Remove the n oldest events (all of them if fewer are queued)."""
        if n > 0:
            del self._q[:n]

    def expire(self, now_ms):
        """Remove events older than 4 days at now_ms (ticks_ms) and count them in dropped."""
        q = self._q
        while q and time.ticks_diff(now_ms, q[0][0]) > _MAX_AGE_MS:
            q.pop(0)
            self.dropped += 1

    def __len__(self):
        return len(self._q)


class State:
    """The single shared object. Each attribute has exactly one writer task.

    - mode_task: mode ('RUN' | 'OFF').
    - ranging_task: d1, d2, d (left, right, nearer; m or None), zone, last_event,
      faults S1 and S2, and events.add().
    - display_task: fault OLED.
    - logger_task: wifi ('up' | 'connecting' | 'down'), synced, cloud ('ok' | 'rej' | '--'),
      and events.peek(), drop(), expire().
    """

    def __init__(self):
        self.mode = "RUN"
        self.d1 = None
        self.d2 = None
        self.d = None
        self.zone = "clear"
        self.last_event = None
        self.events = EventQueue(settings.EVENT_QUEUE_LEN)
        self.wifi = "down"
        self.synced = False
        self.cloud = "--"
        self.faults = set()
