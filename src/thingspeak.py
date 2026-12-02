"""ThingSpeak upload of the time-stamped distance events.

make_updates() turns queued events into bulk-update entries, one per second;
bulk_post() sends them as one HTTP request through asyncio streams. Plain HTTP
sends the write key unencrypted: keep the channel private (the log shows when
someone was near the device) and regenerate the key after the demo.
Credits: the channel and field use follow lab 7 of BPC-DE2 (FEKT VUT).

Part of the BPC-DE2 ultrasonic distance instrument (S. Barák, D. Blumaier, S. Breza, D. Bureš), 2026.
"""

import asyncio
import gc
import json
import socket
import time

import settings
from logic import EVENT_NAMES, ZONE_CODES
from timesync import TimeSync

_MAX_RESPONSE = 4096     # bytes of the response kept (headers + body)
_READ_CHUNK = 512
_STATUS_MAX = 255        # ThingSpeak's limit for the status text

# Event codes used here (indexes into EVENT_NAMES: SAMPLE 0, ZONE 1, ENTER 2, LEAVE 3, MODE 4).
_ZONE = 1
_LEAVE = 3
_MODE = 4
# Rank of each event code for field5: LEAVE > ENTER > MODE > ZONE > SAMPLE.
_RANK = (0, 1, 3, 4, 2)


class ThingSpeak:
    """A ThingSpeak channel written through the bulk-update API.

    Args:
        write_key (str): the channel's write API key; never printed.
        channel_id (str | int): the channel number.
        host, port, timeout_s: None uses THINGSPEAK_HOST, THINGSPEAK_PORT and
            HTTP_TIMEOUT_S (the limit for one whole request, in s).
    """

    def __init__(self, write_key, channel_id, host=None, port=None, timeout_s=None):
        self._key = write_key
        self._channel = channel_id
        self._host = settings.THINGSPEAK_HOST if host is None else host
        self._port = settings.THINGSPEAK_PORT if port is None else port
        self._timeout_s = settings.HTTP_TIMEOUT_S if timeout_s is None else timeout_s
        self._ip = None
        # For the bench script: the last response's status code and size.
        self._last_status = None
        self._last_len = 0

    def resolve(self):
        """Look up and cache the server's IP; True on success, False clears it.

        Blocks: getaddrinfo() can take several seconds (about 7 s per DNS server
        that doesn't answer). Call it only after a (re)connect, or after
        HTTP_FAILS_BEFORE_RESOLVE failed uploads in a row.
        """
        try:
            self._ip = socket.getaddrinfo(self._host, self._port)[0][-1][0]
            return True
        except Exception:     # OSError (no DNS), or an unexpected reply shape
            self._ip = None
            return False

    @property
    def resolved(self):
        """bool: True while an IP address is cached."""
        return self._ip is not None

    async def bulk_post(self, updates):
        """Send the updates from make_updates() as one HTTP/1.0 bulk-update POST, without blocking.

        The whole exchange is limited to timeout_s, and the connection is always closed.

        Returns:
            bool | None: True for 2xx with "success": true; False if rejected (4xx,
            or 2xx without success); None on a network error, timeout or no IP.
        """
        self._last_status = None
        self._last_len = 0
        if self._ip is None:
            return None
        body = json.dumps({"write_api_key": self._key, "updates": updates}).encode()
        head = ("POST /channels/{}/bulk_update.json HTTP/1.0\r\n"
                "Host: {}\r\n"
                "Content-Type: application/json\r\n"
                "Content-Length: {}\r\n"
                "\r\n").format(self._channel, self._host, len(body)).encode()
        try:
            response = await asyncio.wait_for_ms(
                self._exchange(head, body), int(self._timeout_s * 1000))
        except (asyncio.TimeoutError, OSError):
            # A timeout during the connect leaves the socket to the garbage
            # collector; collect now so failed tries can't use up the sockets.
            gc.collect()
            return None
        status = _status_code(response)
        self._last_status = status
        return _result(status, response)

    async def _exchange(self, head, body):
        """Connect, send head and body, return the first _MAX_RESPONSE bytes of the response, close.

        head and body are written separately, so the request is never copied into one large buffer.
        """
        reader, writer = await asyncio.open_connection(self._ip, self._port)
        try:
            writer.write(head)
            writer.write(body)
            await writer.drain()
            response = b""
            while True:
                # One read returns one network segment: loop until EOF.
                chunk = await reader.read(_READ_CHUNK)
                if not chunk:
                    break
                self._last_len += len(chunk)
                room = _MAX_RESPONSE - len(response)
                if room > 0:
                    response += chunk[:room]
            return response
        finally:
            writer.close()            # on MicroPython this alone does nothing
            try:
                await writer.wait_closed()
            except OSError:
                pass


def _status_code(response):
    """The HTTP status code (e.g. 202) of a response, or None without a status line."""
    end = response.find(b"\r\n")
    line = response if end < 0 else response[:end]
    parts = line.split()
    if len(parts) < 2 or not parts[0].startswith(b"HTTP/"):
        return None
    try:
        return int(parts[1])
    except ValueError:
        return None


def _result(status, response):
    """bulk_post()'s True / False / None result for a status code and the response."""
    if status is None:
        return None
    if 200 <= status < 300:
        sep = response.find(b"\r\n\r\n")
        body = response[sep + 4:] if sep >= 0 else b""
        try:
            doc = json.loads(body.decode())
        except ValueError:    # not JSON (UnicodeError is a ValueError too)
            return False
        return isinstance(doc, dict) and doc.get("success") is True
    if 400 <= status < 500:
        return False
    return None


def _status_part(event):
    """One event's part of the status text, e.g. 'ZONE clear', 'MODE OFF', 'LEAVE 12 s 0.31 m'."""
    kind = event[1]
    name = EVENT_NAMES[kind]
    if kind == _ZONE:
        return name + " " + str(event[6])
    if kind == _MODE:
        return name + " " + str(event[2])
    if kind == _LEAVE:
        text = name
        if event[8] is not None:
            text += " {} s".format(event[8])
        if event[7] is not None:
            text += " {:.2f} m".format(event[7])
        return text
    return name


def _update(second, events):
    """Merge the events of one Unix second (in time order) into one update dict."""
    latest = events[-1]
    update = {"created_at": TimeSync.stamp(second)}
    for name, value in (("field1", latest[3]), ("field2", latest[4]), ("field3", latest[5])):
        if value is not None:
            update[name] = "{:.2f}".format(value)
    if latest[6] in ZONE_CODES:     # always true for the detector's events
        update["field4"] = ZONE_CODES[latest[6]]
    best = events[0][1]
    leave = None
    for event in events:
        if _RANK[event[1]] > _RANK[best]:
            best = event[1]
        if event[1] == _LEAVE:
            leave = event
    update["field5"] = best
    if leave is not None:
        if leave[7] is not None:
            update["field6"] = "{:.2f}".format(leave[7])
        if leave[8] is not None:
            update["field7"] = int(leave[8])
    update["status"] = "; ".join([_status_part(e) for e in events])[:_STATUS_MAX]
    return update


def make_updates(events, clock, now_ms, after_s=None, max_updates=None):
    """Turn queued events (oldest first) into ThingSpeak updates, one per second; changes nothing.

    - Stamps are raised past after_s (the newest second already accepted),
      because ThingSpeak silently drops a stamp it already has.
    - Only seconds older than LEAVE_HOLD_MS + 2 s are used, because a LEAVE
      arrives up to LEAVE_HOLD_MS after its own stamp.
    - Events of one second merge (ThingSpeak rejects equal stamps); a second
      is never split across batches of max_updates (None: UPLOAD_BATCH_MAX).

    Returns:
        tuple: (updates, n_used, last_s): the update dicts, how many events from
        the front went into them, the last update's second; ([], 0, None) if
        there are none or the clock isn't synced.
    """
    if not clock.synced:
        return [], 0, None
    if max_updates is None:
        max_updates = settings.UPLOAD_BATCH_MAX
    limit = clock.unix(time.ticks_add(now_ms, -(settings.LEAVE_HOLD_MS + 2000)))
    seconds = []      # [second, first index, end index] per update
    for i, event in enumerate(events):
        s = clock.unix(event[0])
        if after_s is not None and s <= after_s:
            s = after_s + 1
        if seconds and s < seconds[-1][0]:
            s = seconds[-1][0]
        if s >= limit:
            break
        if seconds and s == seconds[-1][0]:
            seconds[-1][2] = i + 1
        elif len(seconds) >= max_updates:
            break
        else:
            seconds.append([s, i, i + 1])
    updates = [_update(s, events[a:b]) for s, a, b in seconds]
    if not seconds:
        return [], 0, None
    return updates, seconds[-1][2], seconds[-1][0]
