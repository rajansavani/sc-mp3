"""How long a download waits before each new try after its connection dropped, and when it stops."""

import logging
import threading
import time
from collections.abc import Callable, Sequence

from scmp3.core.errors import Cancelled, ErrorKind, ScmpError

# Seconds to wait before each new try. They add up to less than GIVE_UP_AFTER, so tries that fail
# at once all run, and yt-dlp's own error then says why the last one failed.
WAITS = (0.5, 1.0, 1.0, 2.0, 2.0, 3.0, 3.0, 4.0, 4.0, 5.0)
# Seconds without new audio after which the network counts as down, for tries that each time out.
GIVE_UP_AFTER = 30.0

log = logging.getLogger(__name__)


class Reconnects:
    """One download's waits between tries. yt-dlp calls `wait` before it connects again."""

    def __init__(
        self,
        cancel: threading.Event | None = None,
        *,
        waits: Sequence[float] = WAITS,
        give_up_after: float = GIVE_UP_AFTER,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._cancel = cancel
        self._waits = waits
        self._give_up_after = give_up_after
        self._clock = clock
        self._most_bytes = 0
        self._new_audio_at = clock()

    @property
    def tries(self) -> int:
        """How many new tries a file or a fragment gets."""
        return len(self._waits)

    def received(self, total_bytes: int | None) -> None:
        """Note how much of the audio has arrived. Bytes that arrive a second time aren't new."""
        if total_bytes is not None and total_bytes > self._most_bytes:
            self._most_bytes = total_bytes
            self._new_audio_at = self._clock()

    def wait(self, n: int) -> None:
        """Wait before a new try, after `n` earlier ones. yt-dlp passes `n` by name.

        Raises Cancelled as soon as `cancel` is set, and ScmpError(offline) when no new audio has
        come for so long that the network counts as down.
        """
        seconds = self._waits[n]
        idle = self._clock() - self._new_audio_at
        if idle + seconds > self._give_up_after:
            raise ScmpError(ErrorKind.offline, f"no new audio came for {idle:.0f} seconds")
        log.info("The download broke off, so it goes on in %g seconds", seconds)
        if self._cancel is None:
            # Ctrl+C ends a sleep at once. On Windows it doesn't end an event's wait.
            time.sleep(seconds)
        elif self._cancel.wait(seconds):
            raise Cancelled
