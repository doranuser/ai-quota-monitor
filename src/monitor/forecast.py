"""
Quota run-out forecast (idea borrowed from SentriPet, 2026-12-06).

Keeps (time, remaining %) samples per quota window in memory and extrapolates the
recent burn rate: the last 1 hour for short windows (5h), the last 6 hours for long
ones (weekly / monthly). No forecast when the rate is not positive, when there is too
little history, or when the window resets before it would run out. A rise in the
remaining % means the window was reset: its samples and warning state are cleared.
"""

from collections import deque
from dataclasses import dataclass, field
from typing import Deque, Dict, Optional, Tuple

SHORT_LOOKBACK_S = 3600
LONG_LOOKBACK_S = 6 * 3600
MIN_SPAN_S = 300            # need at least 5 minutes of history
MIN_DROP_PCT = 0.5          # ignore noise smaller than this
SAMPLE_EVERY_S = 60         # stats arrive every second; keep one sample per minute
RESET_RISE_PCT = 0.5        # a rise above this means the window was reset
WARN_LEAD_S = 45 * 60       # warn once when the forecast says < 45 minutes left


@dataclass
class _Series:
    long_window: bool
    samples: Deque[Tuple[float, float]] = field(default_factory=deque)
    warned: bool = False


class QuotaForecaster:
    def __init__(self) -> None:
        self._series: Dict[str, _Series] = {}

    def record(self, key: str, remaining_pct: float, now: float, long_window: bool = False) -> None:
        s = self._series.get(key)
        if s is None:
            s = self._series[key] = _Series(long_window=long_window)
        if s.samples:
            last_t, last_p = s.samples[-1]
            if remaining_pct > last_p + RESET_RISE_PCT:   # window reset
                s.samples.clear()
                s.warned = False
            elif now - last_t < SAMPLE_EVERY_S and abs(remaining_pct - last_p) < MIN_DROP_PCT:
                return
        s.samples.append((now, remaining_pct))
        lookback = LONG_LOOKBACK_S if s.long_window else SHORT_LOOKBACK_S
        while s.samples and now - s.samples[0][0] > lookback:
            s.samples.popleft()

    def seconds_until_empty(self, key: str, now: float, reset_in_s: Optional[float] = None) -> Optional[float]:
        s = self._series.get(key)
        if s is None or len(s.samples) < 2:
            return None
        lookback = LONG_LOOKBACK_S if s.long_window else SHORT_LOOKBACK_S
        window = [(t, p) for t, p in s.samples if now - t <= lookback]
        if len(window) < 2:
            return None
        (t0, p0), (t1, p1) = window[0], window[-1]
        span, drop = t1 - t0, p0 - p1
        if span < MIN_SPAN_S or drop < MIN_DROP_PCT or p1 <= 0:
            return None
        eta = p1 / (drop / span) - (now - t1)
        eta = max(0.0, eta)
        if reset_in_s is not None and reset_in_s > 0 and eta >= reset_in_s:
            return None   # resets before running out
        return eta

    def due_warning(self, key: str, now: float, reset_in_s: Optional[float] = None) -> Optional[float]:
        """Return the ETA once per window cycle when it drops below WARN_LEAD_S."""
        eta = self.seconds_until_empty(key, now, reset_in_s)
        s = self._series.get(key)
        if eta is None or s is None or s.warned or eta > WARN_LEAD_S:
            return None
        s.warned = True
        return eta
