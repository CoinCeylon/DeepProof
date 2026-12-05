"""Bounded, process-local authentication request throttling.

Intended for the single-process local prototype.
"""

from collections import OrderedDict, deque
from threading import RLock
from time import monotonic

from app.account_service import AccountError


class AuthRateLimiter:

    def __init__(self, max_keys=4096):
        self.max_keys = max_keys
        self._entries = OrderedDict()
        self._lock = RLock()

    def check(self, key, *, limit, window):
        now = monotonic()

        with self._lock:
            entry = self._entries.get(key)

            if entry is None:
                if len(self._entries) >= self.max_keys:
                    expired = [
                        existing_key
                        for existing_key, existing in self._entries.items()
                        if existing[1] <= now
                    ]

                    for existing_key in expired:
                        self._entries.pop(existing_key, None)

                if len(self._entries) >= self.max_keys:
                    raise AccountError(
                        "AUTH_TEMPORARILY_UNAVAILABLE",
                        "Authentication is temporarily unavailable.",
                        503,
                    )

                events = deque()
            else:
                events = entry[0]

            while events and events[0] <= now - window:
                events.popleft()

            if len(events) >= limit:
                raise AccountError(
                    "RATE_LIMITED",
                    "Too many attempts. Please try again later.",
                    429,
                )

            events.append(now)

            self._entries[key] = (
                events,
                now + window,
            )

            self._entries.move_to_end(key)
