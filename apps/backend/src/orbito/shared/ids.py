"""RFC 9562 UUIDv7 generator using Python standard library only."""

from __future__ import annotations

import os
import threading
import time
import uuid

_lock = threading.Lock()
_last_ms = 0
_last_rand_a = 0


def generate_uuid7() -> str:
    """Generate a monotonically ordered RFC 9562 UUIDv7 string (36 chars).

    Layout (128 bits):
    - 48 bits: Unix timestamp in milliseconds
    -  4 bits: version (0b0111 = 7)
    - 12 bits: sub-millisecond monotonic counter / random bits (`rand_a`)
    -  2 bits: variant (0b10)
    - 62 bits: cryptographically random bits (`rand_b`)
    """
    global _last_ms, _last_rand_a

    with _lock:
        now_ms = time.time_ns() // 1_000_000
        if now_ms <= _last_ms:
            now_ms = _last_ms
            _last_rand_a = (_last_rand_a + 1) & 0x0FFF
            if _last_rand_a == 0:
                now_ms += 1
                _last_ms = now_ms
        else:
            _last_ms = now_ms
            _last_rand_a = int.from_bytes(os.urandom(2), "big") & 0x0FFF
        rand_a = _last_rand_a

    rand_b = int.from_bytes(os.urandom(8), "big") & ((1 << 62) - 1)

    value = (now_ms & 0xFFFFFFFFFFFF) << 80
    value |= 0x7 << 76
    value |= rand_a << 64
    value |= 0b10 << 62
    value |= rand_b
    return str(uuid.UUID(int=value))
