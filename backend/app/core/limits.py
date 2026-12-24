"""Rate limits (STEP 37, phase 7): the two doors anyone can knock on without an account.

- POST /auth/login: after KUFIRI_KYCJE wrong passwords for one account from one address in 15 minutes (or
  KUFIRI_KYCJE_IP from one address, whatever the account) the next attempts get 429 with Retry-After,
  until the oldest failure is 15 minutes old. A correct login clears that account's failures. Counted
  before the password is checked, so a locked account cannot be probed either.
- POST /kerkesa (the citizens' public form): KUFIRI_KERKESA_ORE complaints an hour from one address.

In memory, per backend process (one process here; no outside service). A sliding window: the hits of the
last N seconds; empty windows are swept so the memory stays bounded.
"""

import math
import threading
import time
from collections import defaultdict, deque

from fastapi import status

from app.core import config
from app.core.errors import ApiError

SWEEP_AT = 5000  # keys; above this the windows with no recent hit are dropped


class Window:
    def __init__(self, limit, seconds):
        self.limit, self.seconds = limit, seconds
        self.hits = defaultdict(deque)
        self.lock = threading.Lock()

    def _prune(self, key, now):
        hits = self.hits.get(key)
        while hits and hits[0] <= now - self.seconds:
            hits.popleft()
        if hits is not None and not hits:
            del self.hits[key]
        return hits or ()

    def retry_after(self, key, now=None):
        """0 when one more is allowed, else the seconds until it is."""
        now = time.monotonic() if now is None else now
        with self.lock:
            hits = self._prune(key, now)
            if len(hits) < self.limit:
                return 0
            return max(1, math.ceil(hits[0] + self.seconds - now))

    def add(self, key, now=None):
        now = time.monotonic() if now is None else now
        with self.lock:
            self.hits[key].append(now)
            if len(self.hits) > SWEEP_AT:
                for stale in [k for k, h in self.hits.items() if not h or h[-1] <= now - self.seconds]:
                    del self.hits[stale]

    def reset(self, key):
        with self.lock:
            self.hits.pop(key, None)

    def clear(self):
        with self.lock:
            self.hits.clear()


login_account = Window(config.KUFIRI_KYCJE, 15 * 60)
login_address = Window(config.KUFIRI_KYCJE_IP, 15 * 60)
complaints = Window(config.KUFIRI_KERKESA_ORE, 60 * 60)

TOO_MANY_LOGINS = "Shumë përpjekje të gabuara për hyrje. Provoni përsëri pas {minutes} minutash."
TOO_MANY_COMPLAINTS = "Keni dërguar shumë ankesa brenda një ore. Provoni përsëri pas {minutes} minutash."


def address(request):
    return request.client.host if request.client else "?"


def _refuse(code, message, seconds):
    minutes = max(1, math.ceil(seconds / 60))
    raise ApiError(status.HTTP_429_TOO_MANY_REQUESTS, code, message.format(minutes=minutes),
                   headers={"Retry-After": str(seconds)}, extra={"pas_sekondash": seconds})


def check_login(request, email):
    ip = address(request)
    wait = max(login_account.retry_after(f"{ip}|{email.lower()}"), login_address.retry_after(ip))
    if wait:
        _refuse("too_many_logins", TOO_MANY_LOGINS, wait)


def login_failed(request, email):
    ip = address(request)
    login_account.add(f"{ip}|{email.lower()}")
    login_address.add(ip)


def login_succeeded(request, email):
    login_account.reset(f"{address(request)}|{email.lower()}")


def check_complaint(request):
    wait = complaints.retry_after(address(request))
    if wait:
        _refuse("too_many_complaints", TOO_MANY_COMPLAINTS, wait)


def complaint_sent(request):
    complaints.add(address(request))


def clear_all():
    """Tests: start from no hits."""
    for window in (login_account, login_address, complaints):
        window.clear()
