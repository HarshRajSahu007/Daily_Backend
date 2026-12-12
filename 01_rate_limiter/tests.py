import math

import threading

import pytest
from policies import TokenBucket, Decision, SlidingWindow


def test_token_burst_then_blocks():
    b = TokenBucket(capacity=3, refill_rate=1)
    assert [b.try_acquire(0).allowed for _ in range(4)] == [True, True, True, False]




def test_token_bucket_refills_over_time():
    b = TokenBucket(capacity=2, refill_rate=1)
    b.try_acquire(0); b.try_acquire(0)
    d = b.try_acquire(0)
    assert not d.allowed and d.retry_after == pytest.approx(1.0)
    assert b.try_acquire(1.0).allowed          

def test_token_bucket_never_exceeds_capacity():
    b = TokenBucket(capacity=2, refill_rate=1)
    b.try_acquire(0)
    d = b.try_acquire(1000)
    assert d.remaining == pytest.approx(1)


def test_cost_bigger_than_capacity_is_never_allowed():
    d = TokenBucket(capacity=5, refill_rate=1).try_acquire(0, cost=6)
    assert not d.allowed and d.retry_after == math.inf

# ------------------------ Sliding Window ----------------------------

def test_sliding_window_limit_and_retry_after():
    w = SlidingWindow(limit=2, window=10)
    assert w.try_acquire(0).allowed
    assert w.try_acquire(4).allowed
    d = w.try_acquire(5)
    assert not d.allowed and d.retry_after == pytest.approx(5)   # first entry expires at t=10
    assert w.try_acquire(10).allowed


def test_sliding_window_has_no_boundary_burst():
    # A fixed window would allow 2 at t=9.9 and 2 more at t=10.0. Sliding does not.
    w = SlidingWindow(limit=2, window=10)
    assert w.try_acquire(9.9).allowed and w.try_acquire(9.9).allowed
    assert not w.try_acquire(10.0).allowed

# --------------------------------------- Rate Limiter ---------------------------------------

from limiter import RateLimiter, RateLimitExceeded, LLMGateway
from clock import FakeClock


def test_keys_are_independent():
    clock = FakeClock()
    rl = RateLimiter(lambda: TokenBucket(1, 1), clock)
    assert rl.allow("alice").allowed
    assert not rl.allow("alice").allowed
    assert rl.allow("bob").allowed


@pytest.mark.parametrize("key,cost", [("", 1), ("  ", 1), (None, 1), ("a", 0), ("a", -1)])
def test_bad_input_rejected(key, cost):
    rl = RateLimiter(lambda: TokenBucket(1, 1), FakeClock())
    with pytest.raises(ValueError):
        rl.allow(key, cost)


@pytest.mark.parametrize("factory", [lambda: TokenBucket(10, 1),
                                     lambda: SlidingWindow(10, 60)])
def test_concurrent_requests_never_overshoot(factory):
    """100 threads, frozen time, limit 10 -> exactly 10 must pass."""
    rl = RateLimiter(factory, FakeClock())
    results, start = [], threading.Barrier(100)

    def worker():
        start.wait()                     # all threads fire at the same moment
        results.append(rl.allow("same-user").allowed)

    threads = [threading.Thread(target=worker) for _ in range(100)]
    for t in threads: t.start()
    for t in threads: t.join()
    assert sum(results) == 10
    assert rl.key_count() == 1           # policy created only once


def test_gateway_raises_429_style_error():
    clock = FakeClock()
    gw = LLMGateway(RateLimiter(lambda: TokenBucket(1, 0.5), clock), model=str.upper)
    assert gw.complete("k", "hi") == "HI"
    with pytest.raises(RateLimitExceeded) as e:
        gw.complete("k", "hi")
    assert e.value.retry_after == pytest.approx(2.0)
    clock.advance(2)
    assert gw.complete("k", "ok") == "OK"