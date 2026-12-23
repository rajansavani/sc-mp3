"""Tests for core/reconnect.py: the waits before a dropped download's new tries, on a fake clock."""

import threading
import time

import pytest

from scmp3.core.errors import Cancelled, ErrorKind, ScmpError
from scmp3.core.reconnect import GIVE_UP_AFTER, WAITS, Reconnects


class FakeClock:
    """A clock that moves only when a test says so."""

    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


class FakeCancel(threading.Event):
    """A cancel event nobody sets, whose waits pass at once on the fake clock."""

    def __init__(self, clock: FakeClock) -> None:
        super().__init__()
        self.clock = clock

    def wait(self, timeout: float | None = None) -> bool:
        assert timeout is not None
        self.clock.now += timeout
        return self.is_set()


def fake_reconnects() -> tuple[Reconnects, FakeClock]:
    clock = FakeClock()
    return Reconnects(FakeCancel(clock), clock=clock), clock


def test_tries_that_fail_at_once_all_run_within_the_time_limit() -> None:
    reconnects, clock = fake_reconnects()
    for n in range(reconnects.tries):
        reconnects.wait(n=n)
    # So yt-dlp gives up with its own error, which tells a server's failure from a lost network.
    assert clock.now - 1000 == sum(WAITS) < GIVE_UP_AFTER


def test_tries_that_each_time_out_stop_once_the_network_counts_as_down() -> None:
    reconnects, clock = fake_reconnects()
    # A connection that went silent takes 10 seconds to time out, and so does each new one.
    clock.now += 10
    with pytest.raises(ScmpError) as raised:
        for n in range(reconnects.tries):
            reconnects.wait(n=n)
            clock.now += 10
    assert raised.value.kind is ErrorKind.offline
    assert clock.now - 1000 < 40


def test_new_audio_starts_the_time_limit_over() -> None:
    reconnects, clock = fake_reconnects()
    clock.now += 29
    reconnects.received(5000)
    clock.now += 29
    reconnects.wait(n=0)


def test_audio_that_arrives_a_second_time_isnt_new() -> None:
    reconnects, clock = fake_reconnects()
    reconnects.received(5000)
    clock.now += GIVE_UP_AFTER
    for total in (1000, 5000, None):
        reconnects.received(total)
    with pytest.raises(ScmpError):
        reconnects.wait(n=0)


def test_a_cancel_ends_the_wait_at_once() -> None:
    cancel = threading.Event()
    reconnects = Reconnects(cancel, waits=(60.0,), give_up_after=100)
    threading.Timer(0.1, cancel.set).start()
    start = time.monotonic()
    with pytest.raises(Cancelled):
        reconnects.wait(n=0)
    assert time.monotonic() - start < 30


def test_without_a_cancel_event_it_still_waits() -> None:
    start = time.monotonic()
    Reconnects(waits=(0.05,)).wait(n=0)
    assert time.monotonic() - start >= 0.04
