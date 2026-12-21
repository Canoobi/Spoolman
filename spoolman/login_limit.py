"""Limit how often a wrong password may be tried."""

from __future__ import annotations

import ipaddress
import math
import time
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable

INTERNAL_NETWORKS = [
    ipaddress.ip_network(network)
    for network in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "127.0.0.0/8", "::1/128", "fc00::/7", "fe80::/10")
]


def _is_internal(address: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    return any(address.version == network.version and address in network for network in INTERNAL_NETWORKS)


def client_key(forwarded_for: str | None, peer: str | None) -> str:
    """Name the visitor behind the reverse proxies.

    Every proxy appends the address it was called from, so the list is read from the
    right and internal addresses are skipped. Whatever a visitor puts into the header
    stays on the left of their real address and is never reached.
    """
    hops = [hop.strip() for hop in (forwarded_for or "").split(",") if hop.strip()]
    if peer is not None:
        hops.append(peer)

    key = "unknown"
    for hop in reversed(hops):
        try:
            address = ipaddress.ip_address(hop)
        except ValueError:
            break
        if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped is not None:
            address = address.ipv4_mapped
        if _is_internal(address):
            key = str(address)
            continue
        if isinstance(address, ipaddress.IPv6Address):
            # A single household usually owns a whole /64 of addresses.
            return str(ipaddress.ip_network((address, 64), strict=False))
        return str(address)
    return key


class LoginLimiter:
    """Count wrong passwords per visitor. Kept in memory, a restart forgets them."""

    def __init__(self, attempts: int, window: float, clock: Callable[[], float] = time.monotonic) -> None:
        """Allow `attempts` wrong passwords within `window` seconds."""
        self._attempts = attempts
        self._window = window
        self._clock = clock
        self._failures: dict[str, list[float]] = {}

    @property
    def tracked(self) -> int:
        """Number of visitors with a recent wrong password."""
        return len(self._failures)

    def retry_after(self, key: str) -> int | None:
        """Return the seconds this visitor has to wait, or None if they may try now."""
        self._forget_old()
        failures = self._failures.get(key, [])
        if len(failures) < self._attempts:
            return None
        return max(1, math.ceil(failures[0] + self._window - self._clock()))

    def record_failure(self, key: str) -> None:
        """Remember a wrong password."""
        self._forget_old()
        self._failures.setdefault(key, []).append(self._clock())

    def record_success(self, key: str) -> None:
        """Forget the typos before a right password."""
        self._failures.pop(key, None)

    def _forget_old(self) -> None:
        oldest = self._clock() - self._window
        recent = {key: [at for at in failures if at > oldest] for key, failures in self._failures.items()}
        self._failures = {key: failures for key, failures in recent.items() if failures}
