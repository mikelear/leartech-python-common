"""Transport = the pluggable layer. Redis now; Maestro behind the SAME interface.
The Bus never touches Redis directly, so swapping transports changes no call sites."""

from __future__ import annotations

import threading
from collections.abc import Callable
from typing import Any, Protocol

Handler = Callable[[bytes], None]


class Transport(Protocol):
    def publish(self, topic: str, data: bytes) -> None: ...
    def subscribe(self, topic: str, handler: Handler) -> None: ...
    def close(self) -> None: ...


class InMemoryTransport:
    """Zero-dep synchronous transport for tests + the abstraction demo."""

    def __init__(self) -> None:
        self._subs: dict[str, list[Handler]] = {}

    def publish(self, topic: str, data: bytes) -> None:
        for h in list(self._subs.get(topic, [])):
            h(data)

    def subscribe(self, topic: str, handler: Handler) -> None:
        self._subs.setdefault(topic, []).append(handler)

    def close(self) -> None: ...


_SENTINEL_SCHEME = "redis+sentinel://"


def is_sentinel_url(url: str) -> bool:
    return url.startswith(_SENTINEL_SCHEME)


def parse_sentinel_url(url: str) -> tuple[list[tuple[str, int]], str]:
    """``redis+sentinel://h1:26379,h2:26379/masterName`` → ([(h1,26379),(h2,26379)], 'masterName').

    Port defaults to 26379; masterName defaults to ``mymaster``. Pure/testable — no I/O.
    """
    rest = url[len(_SENTINEL_SCHEME) :]
    hostpart, _, master = rest.partition("/")
    sentinels = []
    for hp in filter(None, hostpart.split(",")):
        host, _, port = hp.partition(":")
        sentinels.append((host, int(port) if port else 26379))
    return sentinels, (master or "mymaster")


def _redis_from_url(url: str) -> Any:
    """Build a redis client from a URL.

    Plain:    ``redis://host:6379/0``            → direct connection.
    Sentinel: ``redis+sentinel://h1:26379,h2:26379/masterName`` → resolves the
              current master via Sentinel (survives failover — matches how Maestro
              connects to the shared platform-redis).

    Return type is ``object`` because redis-py's Sentinel + Redis classes aren't
    fully typed upstream; callers use it via the RedisTransport wrapper which
    exposes a typed surface.
    """
    import redis

    if not is_sentinel_url(url):
        return redis.Redis.from_url(url)

    from redis.sentinel import Sentinel

    sentinels, master = parse_sentinel_url(url)
    return Sentinel(sentinels, socket_timeout=5).master_for(  # type: ignore[no-untyped-call]
        master, socket_timeout=5
    )


class RedisTransport:
    """Real Redis pub/sub (redis-py). Identical interface to InMemoryTransport.

    Accepts a plain ``redis://`` URL or a ``redis+sentinel://`` URL (Sentinel-backed,
    for the HA platform-redis); see :func:`_redis_from_url`.
    """

    def __init__(self, url: str = "redis://localhost:6379/0") -> None:
        self._r = _redis_from_url(url)
        self._closed = False

    def publish(self, topic: str, data: bytes) -> None:
        self._r.publish(topic, data)

    def subscribe(self, topic: str, handler: Handler) -> None:
        ps = self._r.pubsub(ignore_subscribe_messages=True)
        ps.subscribe(topic)

        def loop() -> None:
            for msg in ps.listen():
                if self._closed:
                    break
                if msg.get("type") == "message":
                    handler(msg["data"])

        threading.Thread(target=loop, daemon=True).start()

    def close(self) -> None:
        self._closed = True
        self._r.close()
