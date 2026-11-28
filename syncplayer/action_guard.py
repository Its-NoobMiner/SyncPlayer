"""Limit repeated requests that create connections or change shared room state."""
import time
from collections import deque

GATED_REQUESTS = frozenset(('request:join', 'request:directory', 'request:media',
                            'request:permissions', 'request:admission'))

class ActionGuard:
    def __init__(self, notify=lambda:None, clock=time.monotonic):
        self.notify = notify
        self.clock = clock
        self.entries = {}

    def allow(self, key, bypass=False):
        if bypass or key not in GATED_REQUESTS:
            return True
        now = self.clock()
        entry = self.entries.setdefault(key, dict(requests=deque(), notice=float('-inf')))
        requests = entry['requests']
        while requests and now - requests[0] >= 10:
            requests.popleft()
        if len(requests) >= 16:
            if now - entry['notice'] >= 8:
                entry['notice'] = now
                self.notify()
            return False
        requests.append(now)
        return True
